"""El video del día, las reglas, el analista y el minuto para arrepentirse."""

from datetime import date, timedelta

import pytest
from conftest import foto
from test_agentes import direccion
from test_cola import Cola, criticar, ilustrar, investigar

import server
from panel.datos import MAX_VIDEO, PAGINAS, Conflicto

MP4 = b"\x00\x00\x00\x18ftypisom" + b"video inventado" * 20
FRASES = ["¿Fiesta esta semana?", "Armamos los globos con tus colores"]


@pytest.fixture
def cola(almacen):
    c = Cola(almacen)
    c.nueva_direccion("video", "Mario")
    return c


def toca(cola):
    return list(PAGINAS)[date.fromisoformat(cola.hoy()).toordinal() % 2]


def dia_con_video(cola, frases=FRASES, imagen=True):
    """Hace las dos publicaciones del día y devuelve la que lleva video."""
    investigar(cola)
    ids = {}
    for _ in PAGINAS:
        t = cola.tomar("redactor")
        cola.entregar_texto("redactor", t["tarea_id"], f"Globos para {t['pagina']}", "Una mesa con globos", [], frases)
        ids[t["pagina"]] = cola.tareas()[-1]["borrador_id"]
        if imagen:
            ilustrar(cola)
        else:
            cola.fallar("imagenes", cola.tomar("imagenes")["tarea_id"], "no se pudo")
        criticar(cola)
    return ids[toca(cola)]


def mp4(almacen, datos=MP4):
    ruta = almacen.videos / "prueba.parte"
    ruta.write_bytes(datos)
    return almacen.guardar_video(ruta)


def test_un_video_al_dia_y_queda_por_aprobar(cola, almacen):
    id = dia_con_video(cola)
    t = cola.tomar("video")
    assert (t["pagina"], t["frases"], len(t["fotos"])) == (toca(cola), FRASES, 1)
    assert almacen.borrador(id)["estado"] == "pendiente"  # la publicación con foto no espera al video
    sha = mp4(almacen)
    cola.entregar_video("video", t["tarea_id"], sha)
    assert "Ya estaba" in cola.entregar_video("video", t["tarea_id"], sha)
    con_video = [b for b in almacen.listar(("pendiente",)) if b["video"]]
    assert len(con_video) == 1 and con_video[0]["video"] == {"sha": sha, "frases": FRASES}
    assert con_video[0]["texto"] == almacen.borrador(id)["texto"] and cola.tomar("video") is None
    assert almacen.tomar_siguiente() is None  # nada sale sin la persona


@pytest.mark.parametrize("caso", ["sin frases", "sin foto", "sin direccion"])
def test_dias_sin_video(cola, almacen, caso):
    if caso == "sin direccion":
        cola.quitar_direccion("video", "Mario")
    dia_con_video(cola, [] if caso == "sin frases" else FRASES, caso != "sin foto")
    assert cola.tomar("video") is None and len(almacen.listar(("pendiente",))) == 2


@pytest.mark.parametrize("que", ["rechazar", "corregir"])
def test_si_la_persona_cambia_la_publicacion_el_video_sobra(cola, almacen, que):
    id = dia_con_video(cola)
    t = cola.tomar("video")["tarea_id"]
    b = almacen.borrador(id)
    if que == "rechazar":
        almacen.rechazar(id, b["version"], "Mario")
    else:
        almacen.corregir(id, b["version"], "Mario", "Otro texto", b["pagina"], b["fotos"], [], None)
    assert "Ya no hacía falta" in cola.entregar_video("video", t, mp4(almacen))
    assert not [x for x in almacen.listar() if x["video"]]


def test_las_frases_tambien_pasan_por_los_precios(cola):
    investigar(cola)
    t = cola.tomar("redactor")["tarea_id"]
    for frases in (["Globos a L 5.00"], ["x" * 61], ["a", "b", "c", "d", "e"]):
        with pytest.raises(Conflicto):
            cola.entregar_texto("redactor", t, "Globos", "Una mesa con globos", [], frases)


def test_corregir_conserva_o_quita_el_video(cola, almacen):
    dia_con_video(cola)
    cola.entregar_video("video", cola.tomar("video")["tarea_id"], mp4(almacen))
    b = next(x for x in almacen.listar() if x["video"])
    almacen.corregir(b["id"], 1, "Mario", "Texto nuevo", b["pagina"], b["fotos"], [], None, con_video=True)
    assert almacen.borrador(b["id"])["video"]["frases"] == FRASES
    almacen.corregir(b["id"], 2, "Mario", "Texto nuevo", b["pagina"], b["fotos"], [], None, con_video=False)
    assert almacen.borrador(b["id"])["video"] is None


def test_un_archivo_cualquiera_no_es_video(almacen):
    with pytest.raises(Conflicto):
        mp4(almacen, b"<html>hola</html>")


# -- reglas y analista -----------------------------------------------------------------------

def test_las_reglas_le_llegan_al_redactor(cola, almacen):
    almacen.agregar_regla("No usar la palabra increíble", None, "Mario")
    almacen.agregar_regla("Solo flores de verdad", "floristeria", "Mario")
    investigar(cola)
    assert "Solo flores" not in str(cola.tomar("redactor")["aprendizajes"])  # empieza por tocoa
    assert "increíble" in str(cola.tomar("redactor")["aprendizajes"])
    almacen.quitar_aprendizaje(almacen.aprendizajes()[0]["id"], "Mario")
    assert len(almacen.aprendizajes()) == 1


def test_el_analista_trabaja_los_lunes_y_con_pruebas(cola, almacen, reloj):
    cola.nueva_direccion("analista", "Mario")
    cola.encender(True, "Mario")
    ids = []
    for i in range(8):
        ids.append(almacen.crear_borrador(f"Texto {i}", "tocoa", "Agente redactor", [], [], None, True))
        almacen.rechazar(ids[-1], 1, "Mario", "Texto: muy largo")
    reloj.avanzar(hours=-3)  # viernes 9 a. m.
    cola.vuelta()
    assert cola.tomar("analista") is None
    reloj.avanzar(days=3)
    cola.vuelta()
    t = cola.tomar("analista")
    assert len(t["decisiones"]) == 8 and t["decisiones"][0]["motivo"] == "Texto: muy largo"
    almacen.agregar_regla("La regla de Mario", None, "Mario")
    bueno = {"texto": "Los textos cortos gustan más", "pagina": None, "evidencia": ids[:3]}
    for malo in (bueno | {"evidencia": ids[:1]}, bueno | {"evidencia": [ids[0], 999]}):
        with pytest.raises(Conflicto):
            cola.entregar_aprendizajes("analista", t["tarea_id"], [malo])
    cola.entregar_aprendizajes("analista", t["tarea_id"], [bueno])
    assert [x["texto"] for x in almacen.aprendizajes()] == ["La regla de Mario", "Los textos cortos gustan más"]


# -- arrepentirse ----------------------------------------------------------------------------

def test_hay_un_minuto_para_deshacer(almacen, reloj):
    almacen.arrepentirse = timedelta(minutes=1)
    id = almacen.crear_borrador("Hola", "tocoa", "Claude", [], [], None, True)
    almacen.aprobar(id, 1, "Mario")
    assert almacen.tomar_siguiente() is None
    almacen.deshacer(id, 1, "Mario")
    reloj.avanzar(minutes=5)
    assert almacen.tomar_siguiente() is None and almacen.borrador(id)["estado"] == "pendiente"
    with pytest.raises(Conflicto):
        almacen.aprobar(id, 1, "Mario")  # esa versión ya no vale: hay que volver a verla
    almacen.aprobar(id, 2, "Mario")
    reloj.avanzar(minutes=2)
    assert almacen.tomar_siguiente()["borrador_id"] == id
    with pytest.raises(Conflicto):
        almacen.deshacer(id, 2, "Mario")


# -- la puerta del programa de video ---------------------------------------------------------

@pytest.fixture
def con_tarea(web):
    p = server.PANEL
    with p.almacen.tx() as cx:
        cx.execute("DELETE FROM tareas")
        cx.execute("DELETE FROM hallazgos")
    camino = direccion(web, "video")
    return camino, dia_con_video(p.cola)


def test_el_programa_de_video_por_http(web, anonimo, con_tarea):
    camino, origen = con_tarea
    t = anonimo.post(f"{camino}/tomar").json()
    assert "texto" not in t and t["frases"] == FRASES
    assert anonimo.get(f"{camino}/{t['fotos'][0]}").content[:2] == b"\xff\xd8"
    n = t["tarea_id"]
    assert anonimo.put(f"{camino}/video/{n}", content=b"no es un video").status_code == 409
    assert anonimo.put(f"{camino}/video/{n}", content=b"\0" * (MAX_VIDEO + 1)).status_code == 413
    r = anonimo.put(f"{camino}/video/{n}", content=MP4)
    assert r.status_code == 200 and "decide una persona" in r.text
    assert anonimo.post(f"{camino}/tomar").status_code == 204
    assert not list(server.PANEL.almacen.videos.glob(".*"))  # no quedan pedazos
    b = next(x for x in server.PANEL.almacen.listar(("pendiente",)) if x["video"])
    pagina = web.get(f"/panel/borradores/{b['id']}").text
    assert f"/panel/video/{b['video']['sha']}" in pagina and f"video de la publicación {origen}" in pagina
    trozo = web.get(f"/panel/video/{b['video']['sha']}", headers={"Range": "bytes=0-9"})
    assert (trozo.status_code, len(trozo.content)) == (206, 10)  # el iPhone lo pide por partes


def test_la_puerta_de_video_no_abre_otra_cosa(web, anonimo, con_tarea):
    camino, _ = con_tarea
    assert anonimo.get(f"{camino}/foto/1/0").status_code == 409  # todavía no la tomó
    n = anonimo.post(f"{camino}/tomar").json()["tarea_id"]
    for ruta in (f"foto/{n}/9", f"foto/{n + 500}/0"):
        assert anonimo.get(f"{camino}/{ruta}").status_code == 409
    assert anonimo.post(f"{camino}/aprobar/{n}").status_code == 404
    assert anonimo.post(f"/agente/{'a' * 43}/tomar").status_code == 404
    critico = direccion(web, "critico")
    assert anonimo.post(f"{critico}/tomar").status_code in (404, 406)
    assert anonimo.post(f"{camino}/fallar/{n}", content="se cayó <b>").status_code == 200
    html = web.get("/panel/agentes").text
    assert "se cayó &lt;b&gt;" in html


def test_se_publica_el_video_en_simulado(web, con_tarea):
    from test_servidor import esperar
    camino, _ = con_tarea
    n = web.post(f"{camino}/tomar").json()["tarea_id"]
    web.put(f"{camino}/video/{n}", content=MP4)
    b = next(x for x in server.PANEL.almacen.listar(("pendiente",)) if x["video"])
    assert web.enviar(f"/panel/borradores/{b['id']}/aprobar", version=1).headers["location"].endswith("ok=aprobado")
    assert esperar(b["id"], "publicado", "fallido", "desconocido") == "publicado"
