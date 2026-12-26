"""La cola de los agentes: orden, reintentos, fallos y que nada se salte a la persona."""

import sqlite3
from datetime import timedelta

import pytest
from conftest import foto

from panel import datos
from panel.cola import ESPERA, RESERVA, Cola, limpiar_url
from panel.datos import Almacen, Conflicto

FUENTES = [{"nombre": "YouTube", "estado": "ok"}, {"nombre": "Trends", "estado": "bloqueada"}]
UN_SEGUNDO = timedelta(seconds=1)


def hallazgo(url="https://www.ejemplo.com/video?utm_source=x", **k):
    return {"titulo": "Globos con foto", "url": url, "cita": "un texto copiado", "idea": "hacerlo con lo nuestro",
            "pagina": "tocoa", "publicado_en": "2030-05-01"} | k


@pytest.fixture
def cola(almacen):
    return Cola(almacen)


def investigar(cola, *hallazgos):
    cola.crear_hoy("Mario")
    t = cola.tomar("investigador")
    cola.entregar_investigacion("investigador", t["tarea_id"], FUENTES, list(hallazgos))


def escribir(cola, texto="Globos para tu fiesta 🎈", productos=()):
    t = cola.tomar("redactor")
    cola.entregar_texto("redactor", t["tarea_id"], texto, "Una mesa con globos", list(productos))
    return cola.tareas()[-1]["borrador_id"]


def ilustrar(cola, color="red"):
    t = cola.tomar("imagenes")
    cola.entregar_imagen("imagenes", t["tarea_id"], [cola.a.guardar_foto(foto(color))])


def criticar(cola, veredicto="pasa", fallas=(), arreglar=None):
    t = cola.tomar("critico")
    cola.entregar_critica("critico", t["tarea_id"], veredicto, list(fallas), arreglar)


def test_recorrido_completo(cola, almacen):
    investigar(cola, hallazgo())
    t = cola.tomar("redactor")
    assert t["pagina"] == "tocoa" and t["hallazgos_de_la_web"][0]["url"] == "https://ejemplo.com/video"
    id = escribir(cola)
    assert almacen.borrador(id)["estado"] == "borrador"
    assert cola.tomar("imagenes")["encargo_imagen"] == "Una mesa con globos"
    ilustrar(cola)
    assert almacen.borrador(id)["estado"] == "borrador"  # nadie lo ve listo antes de la revisión
    criticar(cola)
    b = almacen.borrador(id)
    assert (b["estado"], b["version"], len(b["fotos"])) == ("pendiente", 2, 1)
    assert almacen.tomar_siguiente() is None  # falta la persona: no hay nada en la cola de publicar
    assert cola.tomar("redactor")["pagina"] == "floristeria" and cola.tomar("critico") is None


def test_correcciones_tienen_tope(cola, almacen):
    investigar(cola)
    id = escribir(cola)
    ilustrar(cola)
    criticar(cola, "corregir", ["Dice 'glovos'"], "texto")
    t = cola.tomar("redactor")
    assert t["fallas_por_corregir"] == ["Dice 'glovos'"] and t["texto"] and t["correccion_numero"] == 1
    cola.entregar_texto("redactor", t["tarea_id"], "Globos bien escritos", "igual que antes", [])
    assert len(almacen.borrador(id)["fotos"]) == 1  # corregir el texto no pierde la foto
    criticar(cola, "corregir", ["La mano tiene seis dedos"], "imagen")
    assert cola.tomar("imagenes")["encargo_imagen"] == "Una mesa con globos"
    ilustrar(cola, "blue")
    criticar(cola, "corregir", ["Sigue raro"], "imagen")
    assert almacen.borrador(id)["estado"] == "pendiente"
    assert cola.critica(id)["fallas"] == ["Sigue raro"]
    assert cola.tomar("imagenes") is None


def test_precio_malo_no_se_guarda(cola, almacen):
    pid = almacen.guardar_producto("Ramo", 111_50)
    investigar(cola)
    t = cola.tomar("redactor")
    assert t["productos"][0]["precio"] == "L 111.50"
    with pytest.raises(Conflicto, match="no coincide"):
        cola.entregar_texto("redactor", t["tarea_id"], "Ramo a L 99.00", "Un ramo", [pid])
    assert almacen.listar() == [] and cola.tomar("redactor")["tarea_id"] == t["tarea_id"]
    cola.entregar_texto("redactor", t["tarea_id"], "Ramo a L 111.50", "Un ramo", [pid])
    assert len(almacen.listar()) == 1


def test_entregar_dos_veces_no_duplica(cola, almacen):
    investigar(cola)
    t = cola.tomar("redactor")["tarea_id"]
    for _ in range(2):
        salida = cola.entregar_texto("redactor", t, "Hola a todos", "Una foto bonita", [])
    assert "Ya estaba" in salida and len(almacen.listar()) == 1
    assert len([x for x in cola.tareas() if x["tipo"] == "imagen"]) == 1


def test_cada_rol_solo_entrega_lo_suyo(cola):
    investigar(cola)
    t = cola.tomar("redactor")["tarea_id"]
    with pytest.raises(Conflicto, match="No tenés"):
        cola.entregar_critica("critico", t, "pasa", [], None)
    otra = [x for x in cola.tareas() if x["estado"] == "lista"][0]["id"]
    with pytest.raises(Conflicto, match="primero hay que tomarla"):
        cola.entregar_texto("redactor", otra, "Hola a todos", "Una foto bonita", [])


def test_si_no_entrega_se_ofrece_otra_vez_y_luego_falla(cola, almacen, reloj):
    investigar(cola)
    escribir(cola)
    for intento in (1, 2):
        assert cola.tomar("imagenes")
        reloj.t += RESERVA + UN_SEGUNDO
        cola.vuelta()
        assert [x["estado"] for x in cola.tareas() if x["tipo"] == "imagen"] == [("lista", "fallida")[intento - 1]]
    criticar(cola)  # sin imagen, pero el texto se revisa y le llega a la persona
    assert almacen.listar(("pendiente",))


def test_si_nadie_aparece_la_cadena_sigue(cola, almacen, reloj):
    cola.crear_hoy("Mario")
    reloj.t += ESPERA + UN_SEGUNDO
    cola.vuelta()
    assert {x["pagina"] for x in cola.tareas() if x["tipo"] == "escribir"} == {"tocoa", "floristeria"}
    id = escribir(cola)
    for _ in range(2):  # ni imagen ni crítico
        reloj.t += ESPERA + UN_SEGUNDO
        cola.vuelta()
    assert almacen.borrador(id)["estado"] == "pendiente" and cola.critica(id)["estado"] == "fallida"
    muerta = next(x for x in cola.tareas() if x["tipo"] == "escribir" and x["estado"] == "fallida")
    cola.reintentar(muerta["id"], "Mario")
    assert cola.tomar("redactor")["pagina"] == "floristeria"


def test_lo_de_ayer_no_se_acumula(cola, almacen, reloj):
    investigar(cola)
    id = escribir(cola)
    reloj.avanzar(days=1)
    cola.vuelta()
    assert almacen.borrador(id)["estado"] == "pendiente"
    assert not any(cola.tomar(r) for r in ("investigador", "redactor", "imagenes", "critico"))


def test_la_persona_manda(cola, almacen):
    investigar(cola)
    id = escribir(cola)
    t = cola.tomar("imagenes")["tarea_id"]
    almacen.corregir(id, 1, "Mario", "Mi versión", "tocoa", [], [], None)
    with pytest.raises(Conflicto, match="Una persona"):
        cola.entregar_imagen("imagenes", t, [almacen.guardar_foto(foto())])
    assert cola.tomar("imagenes") is None and almacen.borrador(id)["texto"] == "Mi versión"


def test_investigacion_honesta(cola, almacen):
    cola.crear_hoy("Mario")
    t = cola.tomar("investigador")["tarea_id"]
    entregar = lambda fuentes, *h: cola.entregar_investigacion("investigador", t, fuentes, list(h))  # noqa: E731
    with pytest.raises(Conflicto, match="ninguna fuente"):
        entregar([{"nombre": "X", "estado": "bloqueada"}])
    for malo in ({"url": "javascript:alert(1)"}, {"url": "ejemplo"}, {"publicado_en": "2031-01-01"},
                 {"publicado_en": "ayer"}):
        with pytest.raises(Conflicto):
            entregar(FUENTES, hallazgo(**malo))
    assert cola.hallazgos() == []
    repetido = hallazgo("http://ejemplo.com/video/#t=3")
    assert "1 nuevos, 1 repetidos" in entregar(FUENTES, hallazgo(), repetido)


def test_url_iguales():
    assert limpiar_url("http://www.Ejemplo.com/a/?fbclid=1&v=2#x") == limpiar_url("https://ejemplo.com/a?v=2")


def test_el_dia_se_crea_solo_si_esta_encendido(cola, reloj):
    cola.vuelta()
    assert cola.tareas() == []
    cola.encender(True, "Mario")
    reloj.avanzar(hours=10)  # 10 de la noche: ya no
    cola.vuelta()
    assert cola.tareas() == []
    reloj.avanzar(hours=7)  # 5 de la mañana
    cola.vuelta()
    cola.vuelta()
    assert [x["tipo"] for x in cola.tareas()] == ["investigar"] and not cola.crear_hoy("Mario")


def test_base_vieja_se_actualiza_sin_perder_nada(tmp_path, reloj, monkeypatch):
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("America/Tegucigalpa")
    monkeypatch.setattr(datos, "MIGRACIONES", datos.MIGRACIONES[:1])
    id = Almacen(tmp_path, tz, True, reloj).crear_borrador("De antes", "tocoa", "Claude")
    monkeypatch.undo()
    nuevo = Almacen(tmp_path, tz, True, reloj)
    assert nuevo.borrador(id)["texto"] == "De antes" and Cola(nuevo).crear_hoy("Mario")
    with sqlite3.connect(nuevo.ruta) as cx:
        assert cx.execute("PRAGMA user_version").fetchone()[0] == len(datos.MIGRACIONES)
