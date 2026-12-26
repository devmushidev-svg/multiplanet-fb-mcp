import asyncio
import sqlite3
import threading
from datetime import timedelta

import pytest
from conftest import foto

from panel import demo
from panel.datos import Almacen, Conflicto
from panel.publicador import Publicador, Rechazada


def crear(a, texto="Hola", **k):
    return a.crear_borrador(texto, k.pop("pagina", "tocoa"), "Claude", **k)


def estado(a, id):
    return a.borrador(id)["estado"]


def corregir(a, id, version, texto="Otro texto", **k):
    return a.corregir(id, version, "mario", texto, "tocoa", k.get("fotos", []), k.get("productos", []),
                      k.get("programado"))


def publicador(a, resultado="post_1", espera=5):
    llamadas = []

    async def publicar(pub):
        llamadas.append(pub["clave"])
        if isinstance(resultado, Exception):
            raise resultado
        if resultado == "lento":
            await asyncio.sleep(30)
        return resultado

    p = Publicador(a, publicar, espera=espera)
    p.llamadas = llamadas
    return p


def vuelta(p):
    return asyncio.run(p.una_vuelta())


def test_recorrido_normal(almacen):
    id = crear(almacen, listo=False)
    assert estado(almacen, id) == "borrador"
    with pytest.raises(Conflicto):
        almacen.aprobar(id, 1, "mario")
    assert corregir(almacen, id, 1) == 2 and estado(almacen, id) == "pendiente"
    assert almacen.aprobar(id, 2, "mario") == "aprobado" and estado(almacen, id) == "aprobado"
    p = publicador(almacen)
    assert vuelta(p) == 1 and estado(almacen, id) == "publicado"
    assert almacen.borrador(id)["publicacion"]["clave"] == f"{id}:2:tocoa"
    assert vuelta(p) == 0 and len(p.llamadas) == 1
    for accion in (lambda: corregir(almacen, id, 2), lambda: almacen.rechazar(id, 2, "mario")):
        with pytest.raises(Conflicto):
            accion()


def test_solo_se_aprueba_la_version_vista(almacen):
    id = crear(almacen)
    corregir(almacen, id, 1)
    with pytest.raises(Conflicto, match="cambió"):
        almacen.aprobar(id, 1, "mario")
    assert estado(almacen, id) == "pendiente"


def test_corregir_despues_de_aprobar_anula_la_aprobacion(almacen):
    id = crear(almacen)
    almacen.aprobar(id, 1, "mario")
    corregir(almacen, id, 1, "Cambio después de aprobar")
    p = publicador(almacen)
    assert estado(almacen, id) == "pendiente"
    assert vuelta(p) == 0 and p.llamadas == []
    almacen.aprobar(id, 2, "mario")
    vuelta(p)
    assert p.llamadas == [f"{id}:2:tocoa"]


def test_doble_toque_en_aprobar(almacen):
    id = crear(almacen)
    respuestas, barrera = [], threading.Barrier(6)

    def tocar():
        barrera.wait()
        respuestas.append(almacen.aprobar(id, 1, "mario"))

    hilos = [threading.Thread(target=tocar) for _ in range(6)]
    [h.start() for h in hilos], [h.join() for h in hilos]
    assert sorted(respuestas) == ["aprobado"] + ["ya"] * 5
    p = publicador(almacen)
    vuelta(p)
    assert almacen.aprobar(id, 1, "mario") == "ya"  # incluso después de publicado
    vuelta(p)
    assert len(p.llamadas) == 1


def test_dos_procesos_no_toman_la_misma(almacen):
    for _ in range(5):
        almacen.aprobar(crear(almacen), 1, "mario")
    tomadas, barrera = [], threading.Barrier(4)

    def tomar():
        barrera.wait()
        while pub := almacen.tomar_siguiente():
            tomadas.append(pub["clave"])

    hilos = [threading.Thread(target=tomar) for _ in range(4)]
    [h.start() for h in hilos], [h.join() for h in hilos]
    assert len(tomadas) == len(set(tomadas)) == 5


def test_clave_unica_en_la_base(almacen):
    id = crear(almacen)
    almacen.aprobar(id, 1, "mario")
    with pytest.raises(sqlite3.IntegrityError), almacen.tx() as cx:
        cx.execute("INSERT INTO publicaciones (clave, borrador_id, version, pagina, estado, sale, simulado, creado) "
                   "SELECT clave, borrador_id, version, pagina, estado, sale, simulado, creado FROM publicaciones")
    with pytest.raises(sqlite3.IntegrityError, match="no se modifican"), almacen.tx() as cx:
        cx.execute("UPDATE borrador_versiones SET texto='trampa'")


@pytest.mark.parametrize("falla", ["lento", RuntimeError("raro"), None])
def test_sin_respuesta_queda_desconocido_y_no_se_reintenta(almacen, reloj, falla):
    id = crear(almacen)
    almacen.aprobar(id, 1, "mario")
    p = publicador(almacen, falla, espera=0.05)
    vuelta(p)
    assert estado(almacen, id) == "desconocido"
    reloj.avanzar(days=3)
    almacen.recuperar()
    assert vuelta(p) == 0 and len(p.llamadas) == 1
    for accion in (lambda: almacen.reintentar(id, 1, "mario"), lambda: corregir(almacen, id, 1)):
        with pytest.raises(Conflicto):
            accion()
    almacen.aclarar(id, 1, "mario", salio=True)
    assert estado(almacen, id) == "publicado"


def test_fallido_solo_vuelve_con_otra_aprobacion(almacen):
    id = crear(almacen)
    almacen.aprobar(id, 1, "mario")
    vuelta(publicador(almacen, Rechazada("Facebook dijo que no")))
    b = almacen.borrador(id)
    assert b["estado"] == "fallido" and "dijo que no" in b["publicacion"]["error"]
    p = publicador(almacen)
    assert almacen.reintentar(id, 1, "mario") == 2 and estado(almacen, id) == "pendiente"
    assert vuelta(p) == 0
    almacen.aprobar(id, 2, "mario")
    assert vuelta(p) == 1 and estado(almacen, id) == "publicado"


def test_reinicio_a_medias_queda_desconocido(almacen, tmp_path, reloj):
    id = crear(almacen)
    almacen.aprobar(id, 1, "mario")
    almacen.tomar_siguiente()
    otro = Almacen(tmp_path, almacen.tz, True, reloj)  # el servidor arranca de nuevo
    assert otro.recuperar() == 1 and estado(otro, id) == "desconocido"
    assert otro.tomar_siguiente() is None


def test_precio_que_no_coincide_no_se_aprueba(almacen):
    ramo = almacen.guardar_producto("Ramo", 111_00)
    id = crear(almacen, "Ramo a L 100", productos=[ramo])
    with pytest.raises(Conflicto, match="no coincide"):
        almacen.aprobar(id, 1, "mario")
    corregir(almacen, id, 1, "Ramo a L 111", productos=[ramo])
    assert almacen.aprobar(id, 2, "mario") == "aprobado"


def test_si_el_precio_cambia_despues_de_aprobar_no_sale(almacen, reloj):
    ramo = almacen.guardar_producto("Ramo", 111_00)
    id = crear(almacen, "Ramo a L 111", productos=[ramo], programado=reloj() + timedelta(days=1))
    almacen.aprobar(id, 1, "mario")
    almacen.guardar_producto("Ramo", 120_00, id=ramo)
    reloj.avanzar(days=1)
    p = publicador(almacen)
    vuelta(p)
    b = almacen.borrador(id)
    assert p.llamadas == [] and b["estado"] == "pendiente" and b["version"] == 2 and not b["revision"].ok
    almacen.guardar_producto("Ramo", 111_00, id=ramo)  # vuelve el precio: hace falta otra aprobación
    assert vuelta(p) == 0
    almacen.aprobar(id, 2, "mario")
    assert vuelta(p) == 1


def test_oferta_se_revisa_para_el_dia_en_que_sale(almacen, reloj):
    oferta = almacen.guardar_producto("Oferta", 111_00, hasta="2030-05-11")
    a_tiempo = crear(almacen, "Oferta", productos=[oferta], programado=reloj() + timedelta(days=1))
    tarde = crear(almacen, "Oferta", productos=[oferta], programado=reloj() + timedelta(days=2))
    assert almacen.aprobar(a_tiempo, 1, "mario") == "aprobado"
    with pytest.raises(Conflicto, match="venció"):
        almacen.aprobar(tarde, 1, "mario")


def test_programado_sale_a_su_hora_y_muy_tarde_vuelve(almacen, reloj):
    uno = crear(almacen, programado=reloj() + timedelta(hours=1))
    dos = crear(almacen, programado=reloj() + timedelta(hours=2))
    almacen.aprobar(uno, 1, "mario"), almacen.aprobar(dos, 1, "mario")
    p = publicador(almacen)
    assert vuelta(p) == 0
    reloj.avanzar(hours=1)
    assert vuelta(p) == 1 and estado(almacen, uno) == "publicado"
    reloj.avanzar(hours=9)  # el servidor estuvo apagado
    assert vuelta(p) == 0 and estado(almacen, dos) == "pendiente"


def test_rechazar_cancela_lo_aprobado(almacen):
    id = crear(almacen)
    almacen.aprobar(id, 1, "mario")
    almacen.rechazar(id, 1, "mario", "ya no")
    p = publicador(almacen)
    assert vuelta(p) == 0 and estado(almacen, id) == "rechazado"
    with pytest.raises(Conflicto):
        almacen.aprobar(id, 1, "mario")


def test_foto_queda_fija_y_sin_datos_ocultos(almacen):
    from PIL import Image
    exif = Image.Exif()
    exif[0x010F] = "MarcaSecreta"
    sha = almacen.guardar_foto(foto("blue", "JPEG", exif=exif), "a.jpg")
    assert b"MarcaSecreta" not in almacen.ruta_foto(sha).read_bytes()
    with pytest.raises(Conflicto):
        almacen.guardar_foto(b"<svg onload=alert(1)>")
    with pytest.raises(Conflicto):
        almacen.ruta_foto("../../etc/passwd")


def test_foto_se_endereza_y_se_reduce(almacen):
    import io

    from PIL import Image
    exif = Image.Exif()
    exif[0x0112] = 6  # sacada con el celular de lado
    buf = io.BytesIO()
    Image.new("RGB", (4000, 3000), "blue").save(buf, "JPEG", exif=exif)
    with Image.open(almacen.ruta_foto(almacen.guardar_foto(buf.getvalue()))) as im:
        assert im.size == (1536, 2048) and not im.getexif()
    buf = io.BytesIO()
    Image.new("RGBA", (50, 50), (0, 0, 0, 0)).save(buf, "PNG")
    with Image.open(almacen.ruta_foto(almacen.guardar_foto(buf.getvalue()))) as im:
        assert min(im.getpixel((25, 25))) > 250  # transparente → blanco


def test_ejemplos_solo_en_simulado(tmp_path, almacen):
    real = Almacen(tmp_path / "real", almacen.tz, simulado=False)
    assert demo.cargar(real) is False and real.listar() == [] and real.productos() == []
    assert real.ruta.name != almacen.ruta.name
    assert demo.cargar(almacen) is True and demo.cargar(almacen) is False
    assert all(b["es_ejemplo"] and "[EJEMPLO]" in b["texto"] for b in almacen.listar())
    assert all(p["es_ejemplo"] and "[EJEMPLO]" in p["nombre"] for p in almacen.productos())
    assert set(almacen.conteos()) == {"borrador", "pendiente", "aprobado", "publicado", "fallido", "desconocido",
                                      "rechazado"}
