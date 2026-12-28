import io
import tempfile
from datetime import timedelta
from zoneinfo import ZoneInfo

import pytest
from conftest import foto
from panel import paginas
from panel import pedidos as mod
from panel.datos import Conflicto, NoExiste
from pypdf import PdfWriter

LLAVE = "llave-de-prueba-{}".format
TOPPER = {"tipo": "topper", "cliente": "Ana Inventada", "telefono": "9999-0000", "dia": "2030-05-11", "hora": "15:00",
          "entrega": "retira", "precio_centavos": 15000,
          "datos": {"nombre": "Sofía", "edad": "5", "tema": "Mariposas", "colores": "Rosado", "tamano": "8 pulgadas",
                    "cantidad": "1"}}


@pytest.fixture
def ped(tmp_path, reloj):
    return mod.Pedidos(tmp_path, ZoneInfo("America/Tegucigalpa"), reloj)


def crear(ped, n=1, **cambios):
    return ped.crear({**TOPPER, **cambios}, "mario", LLAVE(n))


def paso(ped, id, igual=False):
    return ped.avanzar(id, ped.pedido(id)["version"], "Luis", igual)


def test_un_doble_toque_no_crea_dos(ped):
    assert crear(ped) == crear(ped)
    assert len(ped.abiertos()) == 1


@pytest.mark.parametrize("crudo,limpio", [("9999-0000", "50499990000"), ("+504 9999 0000", "50499990000"),
                                          ("00504 99990000", "50499990000"), ("+1 (555) 010-9999", "15550109999"), ("", "")])
def test_telefonos(crudo, limpio):
    assert mod.telefono_limpio(crudo) == limpio


@pytest.mark.parametrize("malo", ["123", "99990", "12345678901234567890"])
def test_telefono_malo_avisa(malo):
    with pytest.raises(Conflicto):
        mod.telefono_limpio(malo)


@pytest.mark.parametrize("cambio", [{"cliente": " ", "telefono": ""}, {"tipo": "raro"}, {"dia": "mañana"}, {"dia": "", "hora": "10:00"},
                                    {"enlace": "javascript:alert(1)"}, {"entrega": "dron"}, {"precio_centavos": 0},
                                    {"datos": {"cantidad": "dos"}}, {"datos": {"cantidad": "0"}}])
def test_no_guarda_datos_malos(ped, cambio):
    with pytest.raises(Conflicto):
        crear(ped, **cambio)


def test_se_puede_anotar_incompleto_y_dice_que_preguntar(ped):
    id = ped.crear({"tipo": "topper", "cliente": "Ana Inventada", "enlace": "https://pin.example/abc"}, "mario", LLAVE(1))
    p = ped.pedido(id)
    cortos = [n for n, _ in p["falta"]]
    # el tema y los colores ya se ven en la foto del topper: no se preguntan
    assert cortos == ["Nombre que lleva", "Edad o número", "Tamaño del pastel", "Cantidad", "Para cuándo", "Cómo se entrega"]
    texto = mod.mensaje_falta(p)
    assert texto.startswith("Hola Ana, para tu topper me falta saber:\n1. ¿Qué nombre lleva?") and "6. " in texto
    # Solo el dueño sabe el precio: nunca se le pregunta al cliente.
    assert "precio" not in texto.lower()
    # en un regalo con foto sí hace falta saber si lo quiere igual
    otro = ped.pedido(ped.crear({"tipo": "detalle", "cliente": "Ana Inventada", "enlace": "https://pin.example/abc"}, "mario", LLAVE(2)))
    assert {"Colores", "Qué le gusta de la foto"} <= set(dict(otro["falta"]))


def test_no_empieza_a_medias_salvo_que_la_persona_decida(ped):
    id = crear(ped, datos={**TOPPER["datos"], "edad": ""})
    with pytest.raises(Conflicto, match="edad o número"):
        paso(ped, id)
    assert paso(ped, id, igual=True) == "haciendo"
    assert "Siguió aunque" in ped.historia(id)[0]["detalle"] and ped.pedido(id)["responsable"] == "Luis"


def test_la_confirmacion_se_pierde_si_cambia_algo(ped):
    id = crear(ped)
    with pytest.raises(Conflicto, match="todavía no confirmó"):
        paso(ped, id)
    ped.confirmar(id, ped.pedido(id)["version"], "mario")
    assert ped.pedido(id)["confirmado_ok"] and not ped.pedido(id)["reparo"]
    ped.cambiar(id, ped.pedido(id)["version"], {**TOPPER, "responsable": "Luis"}, "mario")
    assert ped.pedido(id)["confirmado_ok"]  # quién lo lleva no le importa al cliente
    ped.cambiar(id, ped.pedido(id)["version"], {**TOPPER, "datos": {**TOPPER["datos"], "edad": "6"}}, "mario")
    assert "Edad o número: 5 → 6" in ped.historia(id)[0]["detalle"]
    with pytest.raises(Conflicto, match="confirmó otra cosa"):
        paso(ped, id)


def test_no_confirma_incompleto(ped):
    id = crear(ped, precio_centavos=None)
    with pytest.raises(Conflicto):
        ped.confirmar(id, 1, "mario")


def test_dos_personas_a_la_vez(ped):
    id = crear(ped)
    ped.cambiar(id, 1, {**TOPPER, "cliente": "Ana María Inventada"}, "mario")
    with pytest.raises(Conflicto, match="Otra persona"):
        ped.cambiar(id, 1, TOPPER, "Luis")
    with pytest.raises(Conflicto, match="Otra persona"):
        ped.avanzar(id, 1, "Luis", igual=True)


def test_pagos_y_saldo(ped):
    id = crear(ped)
    ped.pagar(id, 5000, "Efectivo", "Luis", LLAVE("p1"))
    ped.pagar(id, 5000, "Efectivo", "Luis", LLAVE("p1"))  # doble toque
    p = ped.pedido(id)
    assert (p["pagado"], p["saldo"], len(p["pagos"])) == (5000, 10000, 1)
    with pytest.raises(Conflicto, match="Solo debe L 100"):
        ped.pagar(id, 10001, "Efectivo", "Luis", LLAVE("p2"))
    for _ in range(2):
        paso(ped, id, igual=True)
    with pytest.raises(Conflicto, match="Todavía debe L 100"):
        paso(ped, id)
    ped.anular_pago(id, p["pagos"][0]["id"], "mario")
    assert ped.pedido(id)["saldo"] == 15000
    with pytest.raises(Conflicto):
        ped.anular_pago(id, p["pagos"][0]["id"], "mario")
    ped.pagar(id, 15000, "Transferencia", "Luis", LLAVE("p3"))
    assert paso(ped, id) == "entregado" and ped.pedido(id)["cerrado"]
    with pytest.raises(Conflicto):
        paso(ped, id)


def test_devolver_y_cancelar(ped):
    id = crear(ped)
    with pytest.raises(Conflicto):
        ped.devolver(id, 1, "mario")
    ped.cancelar(id, 1, "mario", "ya no lo quiso")
    with pytest.raises(Conflicto):
        ped.cambiar(id, 2, TOPPER, "mario")
    assert not ped.abiertos() and ped.buscar("ana")[0]["estado"] == "cancelado"
    ped.devolver(id, 2, "mario")
    assert ped.pedido(id)["estado"] == "nuevo" and ped.pedido(id)["cerrado"] is None


def test_la_lista_se_agrupa_por_urgencia(ped, reloj):
    # Son las 12 del mediodía del 10 de mayo de 2030 en Honduras.
    casos = [("2030-05-09", "", "atrasado"), ("2030-05-10", "11:59", "atrasado"), ("2030-05-10", "", "hoy"),
             ("2030-05-10", "18:00", "hoy"), ("2030-05-11", "08:00", "manana"), ("2030-05-12", "", "despues"),
             ("", "", "sin_fecha")]
    for i, (dia, hora, _) in enumerate(casos):
        crear(ped, i, dia=dia, hora=hora)
    assert [p["cuando"] for p in ped.abiertos()] == ["atrasado", "atrasado", "hoy", "hoy", "manana", "despues", "sin_fecha"]
    reloj.t += timedelta(hours=12)  # ya es 11 de mayo
    assert [p["cuando"] for p in ped.abiertos()].count("atrasado") == 4


def test_buscar_no_se_confunde_con_comodines(ped):
    crear(ped)
    assert ped.buscar("sofía") and ped.buscar("9999 0000") and ped.buscar("mariposas")
    assert not ped.buscar("%_%zzz") and not ped.buscar("%x")


def test_mensajes(ped):
    p = ped.pedido(crear(ped))
    r = mod.mensaje_resumen(p)
    assert "Nombre que lleva: *Sofía*" in r and "Para: *sábado 11 de mayo, 3:00 p. m.*" in r and "Total: *L 150.00*" in r
    assert "Quedan pendientes L 150.00" in mod.mensaje_listo(p)
    enlace = mod.whatsapp(p["telefono"], "Hola & ¿qué tal? #1")
    assert enlace == "https://wa.me/50499990000?text=Hola%20%26%20%C2%BFqu%C3%A9%20tal%3F%20%231"
    assert mod.mensaje_falta(ped.pedido(crear(ped, 2, entrega=""))).endswith("un dato: ¿Pasás por él a la tienda o te lo llevamos?")


def test_todos_los_tipos_se_pueden_completar(ped):
    for i, (tipo, (_, _, campos)) in enumerate(mod.TIPOS.items()):
        datos = {c.clave: c.opciones[0] if c.opciones else "2" for c in campos}
        p = ped.pedido(crear(ped, i, tipo=tipo, datos=datos, detalle="algo"))
        assert not p["falta"], tipo
        ped.confirmar(p["id"], 1, "mario")
        assert paso(ped, p["id"]) == "haciendo"
        assert "  " not in mod.mensaje_listo(p) and mod.mensaje_resumen(p)


def test_fotos_y_limpieza(ped, reloj):
    a, b = crear(ped, 1), crear(ped, 2)
    datos = foto("blue")
    ped.agregar_foto(a, datos, "referencia", "mario")
    ped.agregar_foto(a, datos, "referencia", "mario")
    ped.agregar_foto(b, datos, "diseno", "mario")
    assert len(ped.pedido(a)["fotos"]) == 1
    sha = ped.pedido(a)["fotos"][0]["sha"]
    ped.cancelar(a, 1, "mario", "")
    reloj.t += timedelta(days=61)
    assert ped.limpiar() == 0 and ped.ruta_foto(sha).exists()  # el otro pedido la sigue usando
    ped.cancelar(b, 1, "mario", "")
    reloj.t += timedelta(days=61)
    assert ped.limpiar() == 1 and not ped.ruta_foto(sha).exists() and not ped.ruta_foto(sha, True).exists()
    with pytest.raises(NoExiste):
        ped.ruta_foto("../../etc/passwd")


def test_tarifas_por_cantidad(ped):
    ped.guardar_tarifa("Prueba negro", 1, 200)
    ped.guardar_tarifa("prueba negro", 100, 150)
    assert ped.cotizar("Prueba negro", 33, 3)["centavos"] == 99 * 200
    assert ped.cotizar("Prueba negro", 50, 2)["centavos"] == 100 * 150
    ped.guardar_tarifa("Desde diez", 10, 100)
    with pytest.raises(Conflicto, match="desde 10"):
        ped.cotizar("Desde diez", 3, 1)
    for mala in [("x", 0, 1), ("", 1, 1), ("x", 1, 0)]:
        with pytest.raises(Conflicto):
            ped.guardar_tarifa(*mala)


def test_numeros(ped, reloj):
    a, b = crear(ped, 1), crear(ped, 2)
    for _ in range(3):
        paso(ped, a, igual=True)
    reloj.t += timedelta(days=3)
    for _ in range(3):
        paso(ped, b, igual=True)
    n = ped.numeros()
    assert (n["anotados"], n["entregados"], n["tarde"], n["con_reparo"]) == (2, 2, 1, 2)


def test_equipo(ped):
    ped.guardar_usuario("Luis", "clave-larga-1")
    assert ped.usuario("luis")["nombre"] == "Luis" and ped.gente() == ["Luis"]
    ped.desactivar_usuario("Luis")
    assert ped.usuario("Luis") is None and not ped.gente()
    ped.guardar_usuario("luis", "clave-larga-2")
    assert ped.usuario("Luis")
    for malo in [("Luis", "corta"), ("<b>", "clave-larga-1"), ("L", "clave-larga-1")]:
        with pytest.raises(Conflicto):
            ped.guardar_usuario(*malo)


def pdf(n, clave=None):
    w = PdfWriter()
    for _ in range(n):
        w.add_blank_page(612, 792)
    if clave is not None:
        w.encrypt(clave, algorithm="RC4-128")
    f = tempfile.TemporaryFile()
    w.write(f)
    return f


def test_contar_paginas():
    assert paginas.contar(pdf(37)) == 37


@pytest.mark.parametrize("malo,motivo", [(b"hola", "no es un PDF"), (b"%PDF-1.7\nbasura", "No pude leer")])
def test_pdf_malo(malo, motivo):
    f = tempfile.TemporaryFile()
    f.write(malo)
    with pytest.raises(Conflicto, match=motivo):
        paginas.contar(f)


def test_pdf_con_clave():
    with pytest.raises(Conflicto, match="contraseña"):
        paginas.contar(pdf(2, "secreta"))


def test_lo_terminado_ya_no_pregunta(ped):
    id = ped.crear({"tipo": "topper", "cliente": "Ana"}, "Mario", "llave-de-prueba-larga")
    assert ped.pedido(id)["falta"]
    for _ in range(2):
        ped.avanzar(id, ped.pedido(id)["version"], "Mario", igual=True)
    p = ped.pedido(id)
    assert p["estado"] == "listo" and not p["falta"]
    ped.cambiar(id, p["version"], {"tipo": "topper", "cliente": "Ana", "entrega": "envio"}, "Mario")
    assert [n for n, _ in ped.pedido(id)["falta"]] == ["Dirección"]
