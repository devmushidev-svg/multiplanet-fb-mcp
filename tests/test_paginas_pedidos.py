"""Las páginas de pedidos por HTTP, y qué puede y qué no puede hacer alguien del equipo."""

import io
import re

import pytest
from conftest import csrf, entrar, foto
from pypdf import PdfWriter
from test_servidor import estado, nuevo

import server


@pytest.fixture
def ped(app):
    p = server.PANEL.pedidos
    with p.tx() as cx:
        for tabla in ("pagos", "pedido_fotos", "historia", "pedidos", "tarifas", "usuarios"):
            cx.execute(f"DELETE FROM {tabla}")
    return p


@pytest.fixture
def equipo(anonimo, ped):
    ped.guardar_usuario("Keyla", "clave-de-keyla")
    assert entrar(anonimo, "clave-de-keyla", "keyla").headers["location"].startswith("/panel/mostrador")
    token = csrf(anonimo.get("/panel/ajustes").text)
    anonimo.enviar = lambda ruta, **d: anonimo.post(ruta, data={"csrf": token, **d})
    return anonimo


TOPPER = {"tipo": "topper", "cliente": "Ana Inventada", "telefono": "9999-0000", "cuando": "manana", "hora": "15:00",
          "d_topper_nombre": "Sofía", "d_topper_edad": "5", "d_topper_tema": "Mariposas", "d_topper_colores": "lila",
          "d_topper_tamano": "20 cm", "d_topper_cantidad": "1", "d_flores_flores": "esto no va", "entrega": "retira",
          "precio": "L 1,111.50"}


def anotar(c, **cambios):
    llave = re.search(r'name="llave" value="([^"]+)"', c.get("/panel/pedidos/nuevo").text).group(1)
    r = c.enviar("/panel/pedidos/nuevo", llave=llave, **(TOPPER | cambios))
    assert r.status_code == 303, r.text
    return int(re.search(r"/pedidos/(\d+)", r.headers["location"]).group(1))


def test_un_pedido_de_principio_a_fin(equipo, ped):
    id = anotar(equipo)
    p = ped.pedido(id)
    assert p["precio_centavos"] == 1_111_50 and p["datos"]["nombre"] == "Sofía" and "flores" not in p["datos"]
    ficha, hacer = f"/panel/pedidos/{id}", f"/panel/pedidos/{id}/hacer"
    html = equipo.get(ficha).text
    assert "Mandarle el resumen" in html and "https://wa.me/50499990000?text=" in html

    def boton(que, **d):
        return equipo.enviar(hacer, que=que, version=ped.pedido(id)["version"], **d).headers["location"].rsplit("=")[-1]
    assert boton("confirmar") == "confirmado" and boton("avanzar") == "haciendo" and boton("avanzar") == "listo"
    assert "Cobrar L 1,111.50 y entregar" in equipo.get(ficha).text
    viejo = equipo.enviar(hacer, que="cobrar", version=1, saldo=1_111_50, metodo="Efectivo", llave="a" * 20)
    assert viejo.status_code == 409 and not ped.pedido(id)["pagos"]  # página vieja: no cobra nada
    assert boton("cobrar", saldo=1_111_50, metodo="Efectivo", llave="b" * 20) == "entregado"
    p = ped.pedido(id)
    assert (p["estado"], p["saldo"], p["pagos"][0]["usuario"]) == ("entregado", 0, "Keyla")


def test_error_al_anotar_no_pierde_lo_escrito(equipo):
    r = equipo.enviar("/panel/pedidos/nuevo", llave="x" * 20, **(TOPPER | {"telefono": "123"}))
    assert r.status_code == 409 and "Ana Inventada" in r.text and "Mariposas" in r.text and "x" * 20 in r.text


def test_todas_las_pantallas_de_pedidos(web, ped):
    id = anotar(web)
    malo = anotar(web, cliente="<script>alert(1)</script>", detalle="<img src=x>", cuando="hoy", hora="07:00")
    for ruta in ("/panel/pedidos", f"/panel/pedidos/{id}", f"/panel/pedidos/{malo}", f"/panel/pedidos/{malo}/editar",
                 "/panel/pedidos?q=ana", "/panel/pedidos?q=9999-0000", "/panel/pedidos?q=nadie", "/panel/pedidos/nuevo",
                 "/panel/pedidos/nuevo?tipo=raro&cliente=x", "/panel/pedidos/numeros", "/panel/calcular", "/panel/ajustes",
                 "/panel/equipo", "/panel"):
        r = web.get(ruta)
        assert r.status_code == 200, ruta
        assert "<script>alert" not in r.text and "<img src=x>" not in r.text and "{}" not in r.text, ruta
    assert web.get("/panel/pedidos/99999").status_code == 404


def test_fotos_de_pedidos(equipo, ped):
    id = anotar(equipo)
    token = csrf(equipo.get("/panel/ajustes").text)
    r = equipo.post(f"/panel/pedidos/{id}/hacer", data={"csrf": token, "que": "foto", "clase": "diseno"},
                    files={"fotos": ("a.png", foto(), "image/png")})
    assert r.status_code == 303
    sha = ped.pedido(id)["fotos"][0]["sha"]
    assert equipo.get(f"/panel/pedidos/foto/{sha}?m=1").headers["content-type"] == "image/jpeg"
    malo = equipo.post(f"/panel/pedidos/{id}/hacer", data={"csrf": token, "que": "foto"},
                       files={"fotos": ("a.png", b"no es foto", "image/png")})
    assert malo.status_code == 409


# -- calculadora -----------------------------------------------------------------------------

def pdf(paginas, clave=None):
    w = PdfWriter()
    for _ in range(paginas):
        w.add_blank_page(100, 100)
    if clave:
        w.encrypt(clave)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


def test_calculadora_con_pdf(web, ped):
    assert web.enviar("/panel/calcular", que="tarifa", nombre="Negro", desde="1", precio="2").status_code == 303
    web.enviar("/panel/calcular", que="tarifa", nombre="Negro", desde="20", precio="1.50")

    def calcular(datos):
        return web.post("/panel/calcular", data={"csrf": web.token, "nombre": "Negro", "copias": "3"},
                        files={"pdf": ("tarea.pdf", datos, "application/pdf")})
    r = calcular(pdf(7))
    assert "L 31.50" in r.text and "7 páginas × 3 copias = 21" in r.text  # 21 impresiones: ya vale el precio por mayor
    for malo, motivo in ((pdf(2, "x"), "contraseña"), (b"%PDF-1.4 roto", "No pude leer"), (b"PK word", "no es un PDF")):
        r = calcular(malo)
        assert r.status_code == 409 and motivo in r.text
    assert "L 6.00" in web.enviar("/panel/calcular", nombre="Negro", copias="1", paginas="3").text


# -- permisos --------------------------------------------------------------------------------

def test_el_equipo_no_llega_a_las_publicaciones(equipo):
    r = server.PANEL.almacen
    id = r.crear_borrador("Hola", "tocoa", "Claude", [], [], None, True)
    for ruta in ("/panel", "/panel/borradores", f"/panel/borradores/{id}", "/panel/revisar", "/panel/agentes", "/panel/productos",
                 "/panel/equipo", "/panel/pedidos/numeros", "/panel/actividad", "/panel/calendario", "/panel/resultados"):
        x = equipo.get(ruta)
        assert (x.status_code, x.headers["location"]) == (303, "/panel/mostrador"), ruta
    for ruta, datos in ((f"/panel/borradores/{id}/aprobar", {"version": 1}), (f"/panel/borradores/{id}/rechazar", {"version": 1}),
                        ("/panel/agentes", {"que": "encender"}), ("/panel/productos", {"nombre": "x", "precio": "1"}),
                        ("/panel/equipo", {"nombre": "Otro", "clave": "clave-larga-1"})):
        assert equipo.enviar(ruta, **datos).status_code == 403, ruta
    assert estado(id) == "pendiente"
    assert equipo.enviar("/panel/calcular", que="tarifa", nombre="Gratis", desde="1", precio="1").status_code == 409
    assert "Publicaciones" not in equipo.get("/panel/pedidos").text


def test_quitar_a_alguien_lo_saca_en_el_momento(equipo, ped):
    assert equipo.get("/panel/pedidos").status_code == 200
    ped.desactivar_usuario("Keyla")
    assert equipo.get("/panel/pedidos").status_code == 303
    assert entrar(equipo, "clave-de-keyla", "Keyla").status_code == 401


def test_nadie_puede_llamarse_como_el_dueno(web, ped):
    assert web.enviar("/panel/equipo", nombre="Mario", clave="otra-clave-1").status_code == 409


def test_el_critico_marco_algo_y_hay_que_mirarlo(web, monkeypatch):
    id = nuevo(web)
    monkeypatch.setattr(server.PANEL.cola, "critica", lambda b: {"version": 1, "estado": "hecha", "fallas": ["Dice glovos"]})
    html = web.get(f"/panel/borradores/{id}").text
    assert "Dice glovos" in html and 'name="visto"' in html
    assert web.enviar(f"/panel/borradores/{id}/aprobar", version=1).status_code == 409 and estado(id) == "pendiente"
    assert web.enviar(f"/panel/borradores/{id}/aprobar", version=1, visto="1").status_code == 303


def test_revisar_una_tras_otra(web):
    with server.PANEL.almacen.tx() as cx:
        cx.execute("UPDATE borradores SET estado='rechazado' WHERE estado='pendiente'")
    a, b = nuevo(web, "Primera"), nuevo(web, "Segunda", fecha="2090-01-01 09:00")
    assert web.get("/panel/revisar").headers["location"].startswith(f"/panel/borradores/{b}?revisar=1")  # sale antes
    r = web.enviar(f"/panel/borradores/{b}/aprobar", version=1, revisar="1")
    sigue = web.get(r.headers["location"]).headers["location"]
    html = web.get(sigue).text
    assert f"/panel/borradores/{a}?" in sigue and "Aprobada." in html and f"/panel/borradores/{b}/deshacer" in html
    r = web.enviar(f"/panel/borradores/{a}/rechazar", version=1, revisar="1", razon="Foto", motivo="borrosa")
    assert web.get(r.headers["location"]).headers["location"].startswith("/panel?")
    assert "Foto: borrosa" in web.get(f"/panel/borradores/{a}").text


def test_detras_de_un_proxy_que_cambia_el_host(web, ped):
    """GitHub Codespaces y otros mandan Host: localhost. Vale el dominio configurado, y ningún otro."""
    datos = {"csrf": web.token, "que": "tarifa", "nombre": "X", "desde": "1", "precio": "1"}
    for origen, codigo in (("https://panel.example", 303), ("https://malo.example", 403)):
        r = web.post("/panel/calcular", data=datos, headers={"Host": "localhost:8000", "Origin": origen})
        assert r.status_code == codigo
