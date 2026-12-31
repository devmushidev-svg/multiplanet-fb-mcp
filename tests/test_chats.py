"""La entrada de WhatsApp, con chats inventados y un WAIA falso: nada sale a internet."""

import asyncio
import hashlib
import hmac
import io
import json
import os
import re
import time
import zipfile
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from PIL import Image
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from panel import agenda, demo, documentos
from panel.ia import IA
from panel.chats import Chats, es_despedida, tapar
from panel.datos import Conflicto, NoExiste
from panel.escucha import CAMINO, Escucha
from panel.paso import CAMINO as DE_PASO, Paso
from panel.vistas_chats import saludo
from panel.waia import Falla, Waia
from test_agentes import caminos, llamar  # noqa: F401
from test_paginas_pedidos import equipo, ped  # noqa: F401

import server

AHORA = datetime(2030, 5, 10, 18, 0, tzinfo=timezone.utc)
TZ = ZoneInfo("America/Tegucigalpa")
SECRETO, CLIENTE, TIENDA = "secreto-inventado", "50400000001", "50400000099"


@pytest.fixture
def chats(tmp_path):
    return Chats(tmp_path, ZoneInfo("America/Tegucigalpa"), lambda: AHORA)


def jpg() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (1800, 900), "orange").save(b, "JPEG")
    return b.getvalue()


def sobre(id, tipo, datos):
    return {"id": id, "type": tipo, "createdAt": "2030-05-10T17:00:00.000Z",
            "connection": {"id": "conn_1", "phoneNumber": f"+{TIENDA}"}, "data": datos}


def llega(id, minutos=10, de=CLIENTE, **m):
    m = m or {"type": "text", "text": {"body": "Hola, ¿hacen toppers?"}}
    hora = str(int((AHORA - timedelta(minutes=minutos)).timestamp()))
    return sobre(f"evt_{id}", "message.received", {"message": {"id": id, "from": de, "timestamp": hora, **m},
                                                   "contacts": [{"wa_id": de, "profile": {"name": "Cliente Inventado"}}]})


def contesta(id, texto="Sí, con gusto", minutos=5):
    hora = str(int((AHORA - timedelta(minutes=minutos)).timestamp()))
    return sobre(f"evt_{id}", "message.echo", {"origin": "device", "message": {
        "id": id, "from": TIENDA, "to": CLIENTE, "timestamp": hora, "type": "text", "text": {"body": texto}}})


def test_guarda_una_sola_vez_y_sabe_quien_espera(chats):
    for _ in range(2):
        chats.recibir(llega("m1"))
    chats.recibir({**llega("m1"), "id": "evt_otro"})  # el mismo mensaje en otro aviso
    [c] = chats.sin_responder()
    assert c["titulo"] == "Cliente Inventado" and chats.numeros()["mensajes"] == 1
    chats.recibir(contesta("m2"))
    assert chats.sin_responder() == []
    chats.recibir(llega("m3", 1, type="text", text={"body": "Ok gracias 🙏"}))
    assert chats.sin_responder() == []


def test_lo_raro_no_traba(chats):
    for datos in ({}, {"message": None}, {"message": {"id": "x"}}, {"message": {"id": "y", "from": CLIENTE, "type": "image", "image": None}}):
        chats.recibir(sobre(f"evt_{len(str(datos))}", "message.received", datos))
    chats.recibir({"id": "evt_p", "type": "webhook.test", "connection": None, "data": {"test": True}})
    chats.recibir(llega("bien"))
    assert chats.numeros()["mensajes"] == 2


def test_si_el_cliente_borra_aqui_tambien(chats):
    chats.recibir(sobre("evt_b", "message.revoked", {"originalMessageId": "m1"}))  # llega antes que el mensaje
    chats.recibir(llega("m1"))
    assert chats.numeros()["mensajes"] == 0
    chats.recibir(llega("m2", type="image", image={"id": "media2", "caption": "este"}))
    chats.guardar_foto(chats.por_bajar()["id"], jpg())
    chats.recibir(sobre("evt_b2", "message.revoked", {"originalMessageId": "m2"}))
    [m] = chats.chat(1)["mensajes"]
    assert (m["borrado"], m["texto"], m["foto"]) == (1, "", None)


def test_historial_y_la_foto_que_llega_despues(chats):
    hora = str(int((AHORA - timedelta(days=2)).timestamp()))
    chats.recibir(sobre("evt_h", "history.batch", {"batchId": "b1", "progress": 40, "messages": [
        {"contact": CLIENTE, "direction": "in", "message": {"id": "h1", "from": CLIENTE, "timestamp": hora, "type": "media_placeholder"}},
        {"contact": CLIENTE, "direction": "out", "message": {"id": "h2", "from": TIENDA, "timestamp": hora, "type": "text",
                                                               "text": {"body": "Listo"}}}, "basura"]}))
    assert [m["mio"] for m in chats.chat(1)["mensajes"]] == [0, 1] and chats.por_bajar() is None
    chats.recibir(sobre("evt_h2", "history.batch", {"batchId": "b2", "progress": 60, "messages": [
        {"contact": CLIENTE, "direction": "in", "message": {"id": "h1", "from": CLIENTE, "timestamp": hora, "type": "image",
                                                              "image": {"id": "media1"}}}]}))
    assert chats.por_bajar()["archivo_id"] == "media1" and chats.lineas()[0]["progreso"] == 60


def test_al_agente_no_le_llegan_datos_personales(chats):
    chats.recibir(llega("m1", type="text", text={"body": "Mi identidad es 0801-1990-12345"}))
    [lote] = [chats.armar_lectura()]
    enviado = json.dumps(chats.lectura(lote), ensure_ascii=False)
    assert "[número tapado]" in enviado
    assert not any(x in enviado for x in (CLIENTE, "12345", "Cliente Inventado"))
    assert tapar("L 1,500.00 para el 2030") == "L 1,500.00 para el 2030"
    assert not es_despedida("si") and not es_despedida("ok y cuánto vale?")


def test_la_lectura_es_todo_o_nada(chats):
    chats.ajustar(propone="1")
    chats.recibir(llega("m1"))
    lote = chats.armar_lectura()
    n = chats.chat(1)["mensajes"][0]["id"]
    x = {"chat": 1, "tema": "topper", "pidio": "Un topper", "estado": "falta_responder",
         "pedido": {"tipo": "topper", "detalle": "Topper", "dia": "2030-05-01", "mensajes": [n]}}
    with pytest.raises(Conflicto):
        chats.guardar_lectura(7, lote, [x], [])  # un día que ya pasó
    assert chats.cuantos_por_leer() == 1 and chats.temas() == []
    x["pedido"]["dia"] = "2030-05-12"
    assert "1 pedidos propuestos" in chats.guardar_lectura(7, lote, [x], [])
    assert chats.guardar_lectura(7, lote, [x], []) == "Ya estaba entregada."
    assert len(chats.propuestas()) == 1 and chats.cuantos_por_leer() == 0 and len(chats.sin_responder()) == 1


def test_la_direccion_solo_acepta_lo_firmado(chats):
    e = Escucha(chats, "https://panel.example")
    web = TestClient(Starlette(routes=[Route(CAMINO, e.recibir, methods=["POST"])]))

    def mandar(secreto=SECRETO, hace=0, cambiar=b""):
        cuerpo, t = json.dumps(llega("m1")).encode(), str(int(time.time()) - hace)
        firma = hmac.new(secreto.encode(), t.encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
        return web.post(CAMINO, content=cuerpo + cambiar, headers={"X-Connect-Timestamp": t,
                                                                  "X-Connect-Signature-256": f"sha256={firma}"}).status_code
    assert mandar() == 404  # sin conectar, la dirección no existe
    chats.ajustar(secreto=SECRETO)
    assert [mandar("otro"), mandar(hace=400), mandar(cambiar=b" "), web.post(CAMINO, content=b"{}").status_code] == [401] * 4
    assert chats.numeros()["mensajes"] == 0
    assert mandar() == 200 and chats.numeros()["mensajes"] == 1


def test_con_una_llave_se_arma_todo_y_nunca_manda_mensajes(chats):
    pedidos = []

    def waia(r: httpx.Request) -> httpx.Response:
        camino = r.url.path.removeprefix("/v1")
        pedidos.append((r.method, camino))
        if r.headers["authorization"] != "Bearer wc_prueba_inventada":
            return httpx.Response(401, json={"error": {"code": "API_KEY_INVALID"}})
        if camino.startswith("/media/"):
            return httpx.Response(200, content=jpg())
        return httpx.Response(200, json={
            ("GET", "/connections"): {"connections": [
                {"id": "conn_1", "label": None, "displayPhone": "+504 0000-0009", "metaStatus": "connected", "receiving": "ok"},
                {"id": "conn_2", "label": "Claro", "metaStatus": "disconnected", "disconnectReason": "banned"}]},
            ("GET", "/webhooks"): {"webhooks": []},
            ("POST", "/webhooks"): {"id": "wh_1", "secret": SECRETO},
            ("GET", "/webhooks/wh_1"): {"id": "wh_1", "active": False}}.get((r.method, camino), {"ok": True, "data": []}))

    e = Escucha(chats, "https://panel.example", lambda llave: Waia(llave, httpx.MockTransport(waia)))

    async def todo():
        with pytest.raises(Conflicto):
            await e.conectar("wc_llave_equivocada_1")
        assert not chats.conectado()
        await e.conectar(" wc_prueba_inventada\n")
        chats.recibir(llega("m1", type="image", image={"id": "media1"}))
        await e.revisar()
        assert await e.bajar_archivos() == 1
        await e.desconectar()
    asyncio.run(todo())
    una, otra = sorted(chats.lineas(), key=lambda x: x["id"])
    assert (una["telefono"], una["estado"], otra["nombre"], otra["estado"]) == ("50400000009", "connected", "Claro", "banned")
    assert chats.chat(1)["mensajes"][0]["foto"]
    assert ("PATCH", "/webhooks/wh_1") in pedidos and ("DELETE", "/webhooks/wh_1") in pedidos  # reactivó y quitó
    assert not any("message" in camino for _, camino in pedidos)
    assert not chats.conectado() and chats.ajuste("llave") == ""


# -- con el panel completo ------------------------------------------------------------------


@pytest.fixture
def vivos(app):
    c = server.PANEL.chats
    c.borrar_todo()
    c.ajustar(**{k: None for k in ("llave", "secreto", "aviso_id", "falla", "cuenta")})
    with server.PANEL.almacen.tx() as cx:
        cx.execute("DELETE FROM tareas WHERE tipo='atender'")
    c.reloj, antes = lambda: datetime.now(timezone.utc), c.reloj
    yield c
    c.reloj = antes


def recien(id, hace=5, de=CLIENTE, **m):
    s = llega(id, de=de, **m)
    s["data"]["message"]["timestamp"] = str(int(time.time()) - hace * 60)
    return s


def test_el_equipo_atiende_los_chats(equipo, vivos):  # noqa: F811
    vivos.recibir(recien("m1"))
    for ruta in ("/panel/chats", "/panel/chats/1", "/panel/chats/1/nuevos", "/panel/pedidos/nuevo?chat=1"):
        assert equipo.get(ruta).status_code == 200 and ("toppers" in equipo.get(ruta).text or "nuevo" in ruta), ruta
    html = equipo.get("/panel/chats").text
    assert 'href="/panel/trabajo"' in html and "/panel/chats/conexion" not in html and 'class="crear"' not in html and 'href="/panel/calcular"' not in html
    # la llave, lo aprendido y bajar todo el historial siguen siendo del dueño
    assert all(equipo.get(f"/panel/chats/{x}").status_code == 303 for x in ("aprendido", "conexion", "historial.zip"))
    assert equipo.enviar("/panel/chats/conexion", que="borrar", seguro="1").status_code == 403
    vivos.ajustar(llave="wc_live_inventada")
    assert 'id="contestar"' in equipo.get("/panel/chats/1").text
    assert equipo.enviar("/panel/chats/1/contestar", texto="", llave=CLAVE).status_code == 409 and equipo.post("/panel/chats/1/contestar").status_code == 403


def test_las_pantallas_no_dejan_pasar_codigo(web, vivos):
    malo = "<script>alert(1)</script>"
    s = recien("m1", type="text", text={"body": malo})
    s["data"]["contacts"][0]["profile"]["name"] = malo
    vivos.recibir(s)
    vivos.recibir(recien("m2", type="document", document={"filename": malo}))
    id = vivos.recientes()[0]["id"]
    for ruta in ("/panel/chats", f"/panel/chats/{id}", "/panel", "/panel/chats/aprendido", "/panel/chats/conexion", f"/panel/pedidos/nuevo?chat={id}"):
        r = web.get(ruta)
        assert r.status_code == 200 and malo not in r.text, ruta


def test_la_llave_no_se_vuelve_a_mostrar(web, vivos):
    assert web.enviar("/panel/chats/conexion", que="conectar", llave="cualquier cosa").status_code == 409
    vivos.ajustar(llave="wc_llave_secreta_inventada", secreto=SECRETO, falla=None)
    for ruta in ("/panel/chats/conexion", "/panel/chats", "/panel/actividad"):
        r = web.get(ruta).text
        assert "wc_llave_secreta" not in r and SECRETO not in r


def test_del_chat_al_pedido_con_el_agente(web, vivos, caminos):  # noqa: F811
    camino = caminos["atencion"]
    vivos.ajustar(propone="1")
    assert "No hay tareas" in llamar(web, camino, "tomar_tarea")[1][0]["text"]
    vivos.recibir(recien("m1", 30, type="text", text={"body": "Quiero un topper para mañana"}))
    vivos.recibir(recien("m2", 29, type="image", image={"id": "media2", "caption": "como este"}))
    vivos.guardar_foto(vivos.por_bajar()["id"], jpg())
    vivos.recibir(recien("m3", 3, de="50400000002", type="text", text={"body": "Hacen toppers?"}))
    bien, partes = llamar(web, camino, "tomar_tarea")
    t = json.loads(partes[0]["text"])
    assert bien and len(t["chats"]) == 2 and [p["type"] for p in partes].count("image") == 1
    assert CLIENTE not in partes[0]["text"] and "Cliente Inventado" not in partes[0]["text"]
    uno = next(c for c in t["chats"] if len(c["mensajes"]) == 2)
    otro = next(c for c in t["chats"] if c is not uno)
    manana = (datetime.now(TZ) + timedelta(days=1)).date().isoformat()
    leidos = [{"chat": uno["chat"], "pidio": "Un topper", "tema": "topper", "estado": "falta_responder",
               "pedido": {"tipo": "topper", "detalle": "Topper como el de la foto", "dia": manana,
                          "mensajes": [m["n"] for m in uno["mensajes"]]}},
              {"chat": otro["chat"], "pidio": "Preguntó por toppers", "tema": "topper", "estado": "atendido"}]
    idea = {"clase": "respuesta", "titulo": "Tener lista la respuesta de toppers", "detalle": "Lo preguntan seguido.",
            "chats": [uno["chat"]], "respuesta": "Sí hacemos, desde [precio]."}
    assert not llamar(web, camino, "entregar_lectura", tarea_id=t["tarea_id"], chats=leidos, ideas=[idea])[0]  # un solo caso no alcanza
    idea["chats"].append(otro["chat"])
    for _ in range(2):
        assert llamar(web, camino, "entregar_lectura", tarea_id=t["tarea_id"], chats=leidos, ideas=[idea])[0]
    assert "No hay tareas" in llamar(web, camino, "tomar_tarea")[1][0]["text"]
    [p], [i] = vivos.propuestas(), vivos.ideas()
    assert [c["id"] for c in vivos.sin_responder()] == [uno["chat"]]

    antes = len(server.PANEL.pedidos.abiertos())
    r = web.get(f"/panel/pedidos/nuevo?propuesta={p['id']}").text
    llave, sha = re.search(r'name="llave" value="([\w-]+)"', r)[1], re.search(r'name="foto_chat" value="(\w+)"', r)[1]
    assert "Topper como el de la foto" in r and "Cliente Inventado" in r
    for _ in range(2):  # dos toques no lo anotan dos veces
        r = web.enviar("/panel/pedidos/nuevo", propuesta=p["id"], chat=uno["chat"], llave=llave, tipo="topper", cliente="Cliente Inventado",
                       detalle="Topper", cuando="manana", foto_chat=sha, follow_redirects=False)
        assert r.status_code == 303, r.text
    nuevo = server.PANEL.pedidos.pedido(int(re.search(r"/pedidos/(\d+)", r.headers["location"])[1]))
    assert len(server.PANEL.pedidos.abiertos()) == antes + 1 and len(nuevo["fotos"]) == 1 and vivos.propuestas() == []

    web.enviar("/panel/chats/aprendido", idea=i["id"], estado="descartada")
    assert vivos.ideas_para_agente()["ideas_descartadas_no_repetir"] == [idea["titulo"]]
    assert vivos.para_redactor()["piden_por_whatsapp"] == ["Topper: 2 clientes"]


def test_si_el_agente_no_entrega_los_chats_siguen_sin_leer(web, vivos, caminos):  # noqa: F811
    vivos.recibir(recien("m1"))
    t = json.loads(llamar(web, caminos["atencion"], "tomar_tarea")[1][0]["text"])
    llamar(web, caminos["atencion"], "fallar_tarea", tarea_id=t["tarea_id"], motivo="Prueba de falla")
    assert vivos.cuantos_por_leer() == 1
    assert json.loads(llamar(web, caminos["atencion"], "tomar_tarea")[1][0]["text"])["tarea_id"] != t["tarea_id"]


def test_todas_las_pantallas_con_los_ejemplos(web, vivos):
    assert demo.cargar_chats(vivos) and not demo.cargar_chats(vivos)
    for ruta in ("/panel", "/panel/pedidos", "/panel/chats", "/panel/chats?q=topper", "/panel/chats?q=%25", "/panel/chats/aprendido",
                 "/panel/chats/conexion", *(f"/panel/chats/{c['id']}" for c in vivos.recientes())):
        assert web.get(ruta).status_code == 200, ruta
    assert web.get("/panel/chats/99999").status_code == 404 and web.get("/panel/chats/foto/..%2Fx").status_code == 404
    assert web.enviar("/panel/chats/conexion", que="borrar", seguro="1").status_code in (200, 303)
    assert vivos.numeros()["mensajes"] == 0 and not list(vivos.fotos.glob("*.jpg"))


def test_la_direccion_publica_del_servidor(anonimo, vivos):
    """Llega sin sesión ni origen propio, como lo manda WAIA: lo único que abre es la firma."""
    cuerpo, t = json.dumps(recien("m1")).encode(), str(int(time.time()))
    firma = "sha256=" + hmac.new(SECRETO.encode(), t.encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
    cabeceras = {"X-Connect-Timestamp": t, "X-Connect-Signature-256": firma, "Content-Type": "application/json"}
    assert anonimo.post(CAMINO, content=cuerpo, headers=cabeceras).status_code == 404
    vivos.ajustar(secreto=SECRETO)
    assert anonimo.post(CAMINO, content=cuerpo, headers=cabeceras | {"X-Connect-Signature-256": "sha256=" + "0" * 64}).status_code == 401
    assert anonimo.post(CAMINO, content=cuerpo, headers=cabeceras).status_code == 200
    assert [c["titulo"] for c in vivos.sin_responder()] == ["Cliente Inventado"] and anonimo.get(CAMINO).status_code == 405


# -- documentos -----------------------------------------------------------------------------


def pdf(texto: str) -> bytes:
    dentro = f"BT /F1 12 Tf 50 700 Td ({texto}) Tj ET".encode()
    partes = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
              b"<</Type/Page/Parent 2 0 R/MediaBox[0 0 612 792]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
              b"<</Length %d>>stream\n%s\nendstream" % (len(dentro), dentro), b"<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
    r, donde = b"%PDF-1.4\n", []
    for i, x in enumerate(partes, 1):
        donde.append(len(r))
        r += b"%d 0 obj%s endobj\n" % (i, x)
    tabla = b"".join(b"%010d 00000 n \n" % x for x in donde)
    return r + b"xref\n0 6\n0000000000 65535 f \n" + tabla + b"trailer<</Size 6/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % len(r)


def escaneado() -> bytes:
    b = io.BytesIO()
    Image.new("RGB", (900, 1200), "white").save(b, "PDF")
    return b.getvalue()


def oficina(**partes) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        for nombre, x in partes.items():
            z.writestr(nombre.replace("__", "/") + ".xml", x)
    return b.getvalue()


def test_lee_los_documentos():
    assert documentos.leer(pdf("Constancia de trabajo para presentar en el banco")) == {
        "texto": "Constancia de trabajo para presentar en el banco", "paginas": 1, "foto": None}
    d = documentos.leer(escaneado())
    assert d["texto"] == "" and Image.open(io.BytesIO(d["foto"])).size == (900, 1200)
    word = oficina(word__document="<w:p><w:t>Se\u00f1ores &amp; amigos</w:t></w:p><w:p><w:t>Dos</w:t></w:p>", docProps__app="<Pages>3</Pages>")
    assert documentos.leer(word) == {"texto": "Señores & amigos\nDos", "paginas": 3, "foto": None}
    assert documentos.leer(oficina(xl__sharedStrings="<si><t>Cuaderno</t></si><si><t>Lápiz</t></si>"))["texto"] == "Cuaderno\nLápiz"
    for malo in (b"", b"PK basura", b"%PDF-1.4 roto", b"\xd0\xcf\x11\xe0" + b"\0" * 900, oficina(otra="x")):
        d = documentos.leer(malo)
        assert d is None or (d["texto"], d["foto"]) == ("", None)
    assert len(documentos.leer(oficina(word__document="<w:p>" + "a" * 60_000_000 + "</w:p>"))["texto"]) == documentos.MAX_LETRAS


def test_el_documento_llega_al_agente_y_se_borra_con_el_mensaje(chats):
    def manda(id, nombre, datos):
        chats.recibir(llega(id, type="document", document={"id": f"media-{id}", "filename": nombre}))
        chats.guardar_archivo(chats.por_bajar(), datos)
    manda("m1", "carta.pdf", pdf("Carta para el 0801-1990-12345 de la escuela, con copia al director"))
    manda("m2", "escaneado.pdf", escaneado())
    manda("m3", "foto.jpg", jpg())
    manda("m4", "roto.docx", b"nada\0")
    chats.recibir(llega("m5", type="document", document={"id": "x", "filename": "programa.exe"}))
    assert chats.por_bajar() is None  # lo que no se puede leer ni se baja
    ms = chats.chat(1)["mensajes"]
    assert [(m["archivo"], bool(m["contenido"]), bool(m["foto"])) for m in ms] == [
        ("lista", True, False), ("lista", False, True), ("lista", False, True), ("perdida", False, False), ("", False, False)]
    r = chats.lectura(chats.armar_lectura())
    assert "Carta para el [número tapado]" in r["chats"][0]["mensajes"][0]["dice_el_documento"] and len(r["fotos"]) == 2
    assert chats.numeros()["documentos"] == 1
    chats.recibir(sobre("evt_b", "message.revoked", {"originalMessageId": "m1"}))
    assert chats.chat(1)["mensajes"][0]["contenido"] == ""


# -- primero aprender -----------------------------------------------------------------------


def test_se_ven_todas_las_fotos_aunque_no_quepan_en_una_tanda(chats):
    for i in range(20):
        chats.recibir(llega(f"m{i}", 100 - i, type="image", image={"id": f"media{i}"}))
        if i < 19:
            chats.guardar_foto(chats.por_bajar()["id"], jpg())
    vistas = []
    while lote := chats.armar_lectura():
        vistas += [f["mensaje"] for f in chats.lectura(lote)["fotos"]]
        chats.guardar_lectura(len(vistas), lote, [{"chat": 1, "tema": "nada", "pidio": "Mandó fotos", "estado": "atendido"}], [])
    assert len(vistas) == len(set(vistas)) == 19 and chats.cuantos_por_leer() == 1  # la que falta bajar se espera


def test_primero_lee_todo_el_historial(chats):
    hora = str(int((AHORA - timedelta(days=60)).timestamp()))
    chats.recibir(sobre("evt_h", "history.batch", {"batchId": "b1", "progress": 40, "messages": [
        {"contact": CLIENTE, "direction": "in", "message": {"id": "h1", "from": CLIENTE, "timestamp": hora, "type": "text", "text": {"body": "Hola"}}}]}))
    assert chats.armar_lectura() == []  # se espera a que llegue completo
    chats.recibir(sobre("evt_c", "history.completed", {}))
    with pytest.raises(Conflicto):
        chats.empezar_a_proponer()
    chats.recibir(llega("m1"))
    lote = chats.armar_lectura()
    leido = {"chat": 1, "tema": "topper", "pidio": "Un topper", "estado": "atendido"}
    n = chats.chat(1)["mensajes"][-1]["id"]
    idea = {"clase": "venta", "titulo": "Una idea", "detalle": "Una idea cualquiera", "chats": [1]}
    for chat, ideas in (({**leido, "pedido": {"tipo": "topper", "detalle": "Topper", "mensajes": [n]}}, []), (leido, [idea])):
        with pytest.raises(Conflicto, match="aprendiendo"):
            chats.guardar_lectura(1, lote, [chat], ideas)
    assert chats.ideas_para_agente()["modo"] == "aprender" and chats.para_redactor() == {}
    ve = {"area": "pedidos", "texto": "Preguntan la fecha antes de aceptar.", "chats": [1]}
    chats.guardar_lectura(1, lote, [leido], [], [ve, {**ve, "texto": "Cobran todo al entregar."}])
    assert len(chats.sin_responder()) == 1  # mientras aprende tampoco decide que algo ya está atendido
    una, otra = chats.costumbres()
    chats.decidir_costumbre(una["id"], "confirmada", "Preguntan la fecha y la hora.")
    chats.decidir_costumbre(otra["id"], "quitada")
    chats.empezar_a_proponer()
    d = chats.ideas_para_agente()
    assert d["modo"] == "proponer" and d["la_familia_dijo_que_no_es_asi"] == ["Cobran todo al entregar."]
    assert [(x["texto"], x["confirmada_por_la_familia"]) for x in d["asi_trabajan"]] == [("Preguntan la fecha y la hora.", True)]
    [r] = chats.lectura(chats.armar_lectura())["chats"]
    assert [m["n"] for m in r["mensajes"]] == [n]  # lo reciente se repasa; lo viejo no
    chats.borrar_todo()
    assert not chats.propone() and chats.costumbres() == []


def test_aprender_desde_el_panel_y_el_registro(web, vivos, caminos):  # noqa: F811
    vivos.recibir(recien("m1", type="text", text={"body": "Mi número es 0801-1990-12345"}))
    assert "Primero está aprendiendo" in web.get("/panel/chats/aprendido").text
    assert web.enviar("/panel/chats/aprendido", que="proponer").status_code == 409
    camino = caminos["atencion"]
    t = json.loads(llamar(web, camino, "tomar_tarea")[1][0]["text"])
    assert t["modo"] == "aprender" and "ideas_que_ya_hay" not in t
    id = t["chats"][0]["chat"]
    assert llamar(web, camino, "entregar_lectura", tarea_id=t["tarea_id"],
                  chats=[{"chat": id, "pidio": "Una constancia", "tema": "documento", "estado": "falta_responder"}],
                  costumbres=[{"area": "documentos", "texto": "Piden la identidad para una constancia.", "chats": [id]}])[0]
    [x] = vivos.costumbres()
    r = web.get("/panel/chats/aprendido").text
    assert "Ya leyó todo el historial" in r and "Piden la identidad" in r
    web.enviar("/panel/chats/aprendido", que="costumbre", costumbre=x["id"], estado="confirmada", texto="Piden la identidad y una foto.")
    r = web.get("/panel/chats/historial.zip")
    with zipfile.ZipFile(io.BytesIO(r.content)) as z:
        todo = "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".txt"))
    assert "Piden la identidad y una foto." in todo and "[número tapado]" in todo
    assert not any(y in todo for y in (CLIENTE, "Cliente Inventado", "12345"))
    assert not list(vivos.fotos.parent.glob("historial-*"))
    web.enviar("/panel/chats/aprendido", que="proponer")
    assert vivos.propone() and "Primero está aprendiendo" not in web.get("/panel/chats/aprendido").text
    web.enviar("/panel/chats/aprendido", que="aprender")
    assert not vivos.propone()


# -- los nombres de la agenda ---------------------------------------------------------------

VCF = ("BEGIN:VCARD\r\nVERSION:2.1\r\nN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:=50=C3=A9=\r\nrez;Ana;;;\r\n"
       "FN;CHARSET=UTF-8;ENCODING=QUOTED-PRINTABLE:Ana P=C3=A9=\r\nrez\r\nTEL;CELL:0000-0001\r\nEND:VCARD\r\n"
       "BEGIN:VCARD\r\nVERSION:3.0\r\nN:Luna;Eva;;;\r\nitem1.TEL;type=CELL:+504 0000 0002\r\nTEL:123\r\nEND:VCARD\r\n")
CSV = ("First Name,Middle Name,Last Name,Phone 1 - Label,Phone 1 - Value,Phone 2 - Value\n"
       "Ana,,Pérez,Mobile,+504 0000-0001 ::: 00000003,\n,,,Mobile,00000004,\nEva,,Luna,,,0050400000002\n")


def test_lee_los_contactos_del_celular_y_de_google():
    assert agenda.leer(io.BytesIO(VCF.encode())) == {"50400000001": "Ana Pérez", "50400000002": "Eva Luna"}
    assert agenda.leer(io.BytesIO(b"\xef\xbb\xbf" + CSV.encode())) == {
        "50400000001": "Ana Pérez", "50400000003": "Ana Pérez", "50400000002": "Eva Luna"}
    for malo in (b"", b"hola", b"\x00\xff\x00PK", b"BEGIN:VCARD\nFN:Sin numero\nEND:VCARD"):
        with pytest.raises(Conflicto):
            agenda.leer(io.BytesIO(malo))


def test_los_chats_salen_con_el_nombre_de_la_agenda(web, vivos):
    vivos.recibir(recien("m1", de="50400000001"))
    vivos.ajustar(llave="wc_llave_secreta_inventada", secreto=SECRETO)
    assert "Que salgan los nombres" in web.get("/panel/chats/conexion").text
    r = web.post("/panel/chats/conexion", data={"csrf": web.token, "que": "agenda"}, files={"archivo": ("contactos.vcf", VCF.encode())})
    assert r.status_code == 200 and "1 chats ya salen" in r.text
    vivos.recibir(recien("m2", de="50400000001"))  # su nombre de WhatsApp no le gana al de la agenda
    vivos.recibir(recien("m3", de="50400000002"))  # y a los que llegan después también se les pone
    assert {c["titulo"] for c in vivos.recientes()} == {"Ana Pérez", "Eva Luna"}
    vivos.borrar_todo()
    vivos.recibir(recien("m4", de="50400000001"))
    assert vivos.recientes()[0]["titulo"] != "Ana Pérez"


def test_chats_en_tres_columnas(web, vivos):
    vivos.recibir(recien("t1", type="text", text={"body": "Primero"}, de="50400000001"))
    vivos.recibir(recien("t2", type="text", text={"body": "<b>Segundo</b>"}, de="50400000002"))
    lista = web.get("/panel/chats").text  # la lista abre de una vez el que más espera
    assert "Sin contestar<b>2</b>" in lista and "Abrir en WhatsApp" in lista and "Lo que pidió" in lista
    assert len(re.findall(r'class="fila-chat[^"]*" aria-current="true"', lista)) == 1 and "<b>Segundo</b>" not in lista
    buscado = web.get("/panel/chats?q=Primero").text
    assert "Elegí un chat" in buscado and buscado.count("fila-chat") == 1
    assert "2 clientes esperan respuesta" in web.get("/panel").text


def test_las_fotos_seguidas_salen_juntas_y_se_escogen(web, vivos):
    def foto(id, hace, **mas):
        vivos.recibir(recien(id, hace=hace, de="50400000001", type="image", image={"id": f"media{id}", **mas}))
        with vivos.tx() as cx:
            cx.execute("UPDATE mensajes SET foto=?, archivo='lista' WHERE wamid=?", (hashlib.sha256(id.encode()).hexdigest(), id))
    foto("f1", 60)
    for i, hace in enumerate((30, 29, 28)):
        foto(f"g{i}", hace)
    foto("h1", 27, caption="Esta con texto va sola")
    id = vivos.recientes()[0]["id"]
    html = web.get(f"/panel/chats/{id}").text
    assert html.count('class="album suyo"') == 1 and "Escoger las 3" in html and "Documento" in html
    una, ajena = hashlib.sha256(b"g1").hexdigest(), "0" * 64
    html = web.get(f"/panel/pedidos/nuevo?chat={id}&foto={una}&foto={ajena}").text  # solo las escogidas, y que sean de ese chat
    assert html.count('name="foto_chat"') == 1 and una in html and ajena not in html


def test_lee_la_conversacion_reciente_y_no_vuelve_a_preguntar(web, vivos, monkeypatch):
    for i, (hace, texto) in enumerate(((60 * 30, "Pedido viejo de ayer"), (20, "me imprime esto"), (15, "10 por 15"), (14, "mi cuenta es 1234567890123"))):
        vivos.recibir(recien(f"c{i}", hace=hace, de="50400000001", type="text", text={"body": texto}))
    id = vivos.recientes()[0]["id"]
    t = vivos.trabajo(vivos.chat(id))
    assert t["lineas"] == ["Cliente: me imprime esto", "Cliente: 10 por 15", "Cliente: mi cuenta es [número tapado]"] and t["del_cliente"]
    veces = []

    async def pedido(self, dicho, *_):
        veces.append(dicho)
        return {"accion": "imprimir", "detalle": "Foto <b>de</b> 10 x 15", "tipo": "impresion", "datos": {}, "respuestas": ["Con gusto 😊"]}
    monkeypatch.setattr(IA, "pedido", pedido)
    for _ in range(2):
        r = web.enviar(f"/panel/chats/{id}/leer")
        assert r.json()["pedido"]["accion"] == "imprimir"
    assert len(veces) == 1  # nada nuevo: contesta lo guardado
    html = web.get(f"/panel/chats/{id}").text
    assert 'data-ir="hoja"' in html and "data-lee=" in html and "<b>de</b>" not in html
    vivos.recibir(recien("c9", hace=1, de="50400000001", type="text", text={"body": "mejor 6"}))
    web.enviar(f"/panel/chats/{id}/leer")
    assert len(veces) == 2 and "mejor 6" in veces[1]
    assert web.post(f"/panel/chats/{id}/leer").status_code == 403


def test_el_dueno_abre_el_pdf_y_lo_demas_solo_se_baja(web, vivos):
    ids = {}
    for id, nombre, datos in (("d1", "guía.pdf", b"%PDF-1.4 falso"), ("d2", "malo.html", b"<script>alert(1)</script>")):
        vivos.recibir(recien(id, de="50400000001", type="document", document={"id": f"media{id}", "filename": nombre}))
        with vivos._conexion() as cx:
            ids[id] = dict(cx.execute("SELECT id, tipo FROM mensajes WHERE wamid=?", (id,)).fetchone())
        vivos.guardar_archivo(ids[id], datos)
    pdf, otro = (web.get(f"/panel/chats/documento/{ids[k]['id']}") for k in ("d1", "d2"))
    assert pdf.headers["content-type"] == "application/pdf" and pdf.headers["content-disposition"].startswith("inline") and pdf.content == b"%PDF-1.4 falso"
    assert otro.headers["content-type"] == "application/octet-stream" and otro.headers["content-disposition"].startswith("attachment")
    chat = vivos.recientes()[0]["id"]
    html = web.get(f"/panel/chats/{chat}").text
    assert f'data-mini="{ids["d1"]["id"]}"' in html and "guía.pdf" in html
    with vivos.tx() as cx:
        vivos._borrar(cx, "d1")
    assert web.get(f"/panel/chats/documento/{ids['d1']['id']}").status_code == 404  # si el cliente lo borró, aquí tampoco se abre
    vivos.borrar_todo()
    assert not list(vivos.papeles.iterdir())


class DeMentira(Waia):
    """Un WAIA que anota lo que le piden mandar y contesta lo que se le diga."""
    mandados, respuesta = [], (200, {"id": "msg_1", "wamid": "wamid.1", "status": "sent"})

    def __init__(self, llave):
        def contesta_(r):
            if r.url.path.endswith("/messages"):
                self.mandados.append((json.loads(r.content), r.headers["idempotency-key"]))
                if isinstance(self.respuesta, Exception):
                    raise self.respuesta
                return httpx.Response(self.respuesta[0], json=self.respuesta[1])
            return httpx.Response(200, json={})
        super().__init__(llave, httpx.MockTransport(contesta_))


@pytest.fixture
def sale(chats, tmp_path):
    chats.ajustar(llave="wc_live_inventada", secreto=SECRETO)
    DeMentira.mandados, DeMentira.respuesta = [], (200, {"id": "msg_1", "wamid": "wamid.1", "status": "sent"})
    return Escucha(chats, "https://ejemplo.test", DeMentira, Paso(tmp_path, "https://ejemplo.test"))


CLAVE = "clave-de-prueba-0001"


def test_contesta_una_sola_vez_y_sigue_el_avance(chats, sale):
    chats.recibir(llega("m1"))
    for _ in range(2):  # dos toques seguidos
        asyncio.run(sale.contestar(1, " Sí, con gusto ", CLAVE))
    assert DeMentira.mandados == [({"connectionId": "conn_1", "to": CLIENTE, "type": "text", "text": {"body": "Sí, con gusto"}}, CLAVE)]
    chats.recibir(contesta("wamid.1", "Sí, con gusto"))  # si WhatsApp también manda la copia, no se repite
    c = chats.chat(1)
    assert [m["texto"] for m in c["mensajes"] if m["mio"]] == ["Sí, con gusto"] and chats.sin_responder() == []
    for i, estado in enumerate(("read", "delivered")):  # pueden llegar en desorden
        chats.recibir(sobre(f"evt_s{i}", "message.status", {"messageId": "wamid.1", "connectMessageId": "msg_1", "status": estado}))
    assert list(chats.chat(1)["avances"].values()) == ["leido"]
    chats.recibir(sobre("evt_s9", "message.status", {"messageId": "wamid.otro", "status": "read", "origin": "device"}))


def test_si_no_sale_el_cliente_sigue_esperando(chats, sale):
    chats.recibir(llega("m1"))
    DeMentira.respuesta = (422, {"error": {"code": "META_REJECTED", "details": {"metaCode": 131042}}})
    with pytest.raises(Falla, match="pago"):
        asyncio.run(sale.contestar(1, "Hola", CLAVE))
    c = chats.chat(1)
    assert len(c["mensajes"]) == 1 and "pago" in c["fallidas"][0]["motivo"] and len(chats.sin_responder()) == 1
    DeMentira.respuesta = (202, {"id": "msg_2", "status": "queued"})  # lo aceptan y a última hora no pasa
    asyncio.run(sale.contestar(1, "Hola otra vez", CLAVE + "b"))
    assert chats.sin_responder() == []
    chats.recibir(sobre("evt_f", "message.status", {"messageId": "msg_2", "status": "failed", "stage": "send", "failureCode": "WINDOW_24H_EXPIRED"}))
    assert len(chats.sin_responder()) == 1 and "24 horas" in chats.chat(1)["fallidas"][1]["motivo"]


def test_si_se_corta_se_repite_con_la_misma_clave(chats, sale):
    chats.recibir(llega("m1"))
    DeMentira.respuesta = httpx.ReadTimeout("se cortó")
    with pytest.raises(Falla) as e:
        asyncio.run(sale.contestar(1, "Hola", CLAVE))
    assert e.value.codigo == 0 and chats.chat(1)["fallidas"][0]["estado"] == "mandando" and len(chats.sin_responder()) == 1
    DeMentira.respuesta = (202, {"id": "msg_3", "status": "queued"})
    asyncio.run(sale.contestar(1, "Hola", CLAVE))
    chats.recibir(contesta("wamid.3", "Hola", 0))  # llega la copia, y se junta con lo que ya estaba
    assert {k for _, k in DeMentira.mandados} == {CLAVE} and len(chats.chat(1)["mensajes"]) == 2 and not chats.chat(1)["fallidas"]


def test_despues_de_24_horas_no_se_intenta(chats, sale):
    chats.recibir(llega("m1", 60 * 25))
    for texto in ("Hola", ""):
        with pytest.raises(Conflicto):
            asyncio.run(sale.contestar(1, texto, CLAVE))
    assert DeMentira.mandados == [] and chats.hasta_cuando(chats.chat(1)) is None


def test_manda_fotos_y_pdf_con_una_direccion_que_vence(chats, sale):
    chats.recibir(llega("m1"))
    asyncio.run(sale.contestar(1, "La muestra", CLAVE, jpg(), "x.jpg"))
    DeMentira.respuesta = (200, {"id": "msg_9", "wamid": "wamid.9", "status": "sent"})
    asyncio.run(sale.contestar(1, "", CLAVE + "b", b"%PDF-1.4 falso", "coti/<zación>.pdf"))
    foto, pdf = (m[0] for m in DeMentira.mandados)
    assert foto["image"]["caption"] == "La muestra" and pdf["document"]["filename"] == "cotización.pdf" and "caption" not in pdf["document"]
    assert [bool(m["foto"]) for m in chats.chat(1)["mensajes"]] == [False, True, False]
    web_ = TestClient(Starlette(routes=[Route(DE_PASO, sale.paso.dar)]))
    camino = foto["image"]["link"].removeprefix("https://ejemplo.test")
    r = web_.get(camino)
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg" and len(r.content) < 5 * 1024 * 1024
    assert web_.get("/whatsapp/paso/..%2f..%2fchats.db").status_code == 404 and web_.get("/whatsapp/paso/" + "a" * 43 + ".jpg").status_code == 404
    for a in sale.paso.carpeta.iterdir():
        os.utime(a, (1, 1))
    assert web_.get(camino).status_code == 404
    with pytest.raises(Conflicto):
        asyncio.run(sale.contestar(1, "x", CLAVE + "c", b"MZ no es una foto", "virus.exe"))
    with pytest.raises(Conflicto):
        asyncio.run(sale.contestar(1, "x", CLAVE + "d", b"PK un zip cualquiera", "cosas.zip"))
    DeMentira.respuesta = (200, {"id": "msg_10", "wamid": "wamid.10", "status": "sent"})
    asyncio.run(sale.contestar(1, "", CLAVE + "e", documentos.a_word("Hola"), "carta.docx"))
    word = DeMentira.mandados[-1][0]["document"]
    r = web_.get(word["link"].removeprefix("https://ejemplo.test"))
    assert word["filename"] == "carta.docx" and r.status_code == 200 and "wordprocessingml" in r.headers["content-type"]


def test_la_caja_y_la_pagina_al_dia(web, vivos):
    vivos.recibir(recien("m1", type="text", text={"body": "Hola <b>"}))
    id = vivos.recientes()[0]["id"]
    vivos.ajustar(llave=None)
    assert 'id="contestar"' not in web.get(f"/panel/chats/{id}").text
    assert web.enviar(f"/panel/chats/{id}/contestar", texto="Hola", llave=CLAVE).status_code == 409
    vivos.ajustar(llave="wc_live_inventada")
    html = web.get(f"/panel/chats/{id}").text
    assert 'id="contestar"' in html and "Multiplanet 😊 ¿En qué podemos ayudarle?" in html and "Pedir los datos para imprimir" in html
    assert [saludo(x).split(",")[0] for x in (8, 11, 12, 17, 18, 2)] == ["Buenos días", "Buenos días", "Buenas tardes", "Buenas tardes", "Buenas noches", "Buenas noches"]
    d = web.get(f"/panel/chats/{id}/nuevos").json()
    assert "Hola &lt;b&gt;" in d["html"] and "html" not in web.get(f"/panel/chats/{id}/nuevos?h={d['huella']}").json()
    assert web.post(f"/panel/chats/{id}/contestar").status_code == 403


def test_un_chat_completo_vuelve_solo_si_el_cliente_escribe(web, vivos):
    vivos.recibir(recien("m1"))
    id = vivos.recientes()[0]["id"]
    assert vivos.recientes()[0]["nuevos"] == 1 and "Marcar chat como completo" in web.get(f"/panel/chats/{id}").text
    assert web.enviar(f"/panel/chats/{id}", que="completar").status_code == 303
    assert vivos.recientes() == [] and vivos.sin_responder() == [] and [c["id"] for c in vivos.recientes(completos=True)] == [id]
    assert "Cliente Inventado" in web.get("/panel/chats?ver=completos").text and "Todo al día" in web.get("/panel/chats").text
    assert [c["id"] for c in vivos.recientes("inventado")] == [id] and "Volver a abrir" in web.get(f"/panel/chats/{id}").text  # buscándolo siempre sale
    s = contesta("m2", "Gracias a usted", 0)
    s["data"]["message"]["timestamp"] = str(int(time.time()) - 30)
    vivos.recibir(s)
    assert vivos.recientes() == []  # lo que escribe la tienda no lo reabre
    vivos.recibir(recien("m3", hace=0, type="text", text={"body": "Otra cosa"}))
    [c] = vivos.recientes()
    assert c["nuevos"] == 1 and vivos.recientes(completos=True) == []
    d = web.get(f"/panel/chats/lista?elegido={id}").json()
    assert "Otra cosa" in d["html"] and "html" not in web.get(f"/panel/chats/lista?elegido={id}&h={d['huella']}").json()
    web.enviar(f"/panel/chats/{id}", que="completar")
    web.enviar(f"/panel/chats/{id}", que="abrir")
    assert len(vivos.recientes()) == 1


def test_un_documento_viejo_se_vuelve_a_pedir(chats, sale, monkeypatch):
    chats.recibir(llega("m1", type="document", document={"id": "media7", "filename": "guía.pdf"}))
    pedidos_ = []

    async def archivo(self, id):
        pedidos_.append(id)
        if len(pedidos_) == 1:
            return b"%PDF-1.4 falso"
        raise Falla("ya no", 404)
    monkeypatch.setattr(Waia, "archivo", archivo)
    for _ in range(2):  # la segunda vez ya está aquí
        ruta, nombre = asyncio.run(sale.papel(1))
        assert ruta.read_bytes().startswith(b"%PDF-") and nombre == "guía.pdf"
    assert pedidos_ == ["media7"]
    ruta.unlink()
    with pytest.raises(NoExiste):
        asyncio.run(sale.papel(1))
    assert chats.papel_pendiente(1) == ""  # en WhatsApp ya no está: no se insiste


def test_visor_de_documentos(web, vivos):
    vivos.recibir(recien("d1", type="document", document={"id": "x", "filename": "<b>.pdf"}))
    html = web.get("/panel/documento?doc=1&doc=99&doc=abc&al-lado=1")
    assert html.status_code == 200 and html.text.count("data-doc=") == 1 and "&lt;b&gt;.pdf" in html.text and "frame-ancestors 'self'" in html.headers["content-security-policy"]


def test_solo_los_documentos_se_abren_a_la_par(web, vivos):
    """Tocar un chat de la lista tiene que abrir el chat: nada más que un documento lleva la marca de abrirse al lado."""
    vivos.recibir(recien("d1", type="document", document={"id": "x", "filename": "guía.pdf"}))
    html = web.get("/panel/chats").text
    marcas = re.findall(r"<(\w+)[^>]*\sdata-ver=[^>]*>", html)
    assert marcas and set(marcas) == {"a"} and all('class="doc"' in x for x in re.findall(r"<a[^>]*\sdata-ver=[^>]*>", html))
    assert 'data-lista=""' in html


def test_una_foto_sin_explicacion_dice_que_quiere(web, vivos, monkeypatch):
    vivos.recibir(recien("f1", type="image", image={"id": "media1"}))
    vivos.guardar_foto(vivos.por_bajar()["id"], jpg())
    id, mirada, dichos = vivos.recientes()[0]["id"], [], []

    async def que_es(self, foto):
        mirada.append(len(foto))
        return "curriculum"

    async def pedido(self, dicho, *_):
        dichos.append(dicho)
        return {"accion": "transcribir", "detalle": "Hacer el currículum", "tipo": "documento", "datos": {}, "respuestas": []}
    monkeypatch.setattr(IA, "que_es", que_es)
    monkeypatch.setattr(IA, "pedido", pedido)
    for _ in range(2):
        r = web.enviar(f"/panel/chats/{id}/leer").json()
        assert r["pedido"]["accion"] == "transcribir" and list(r["que"].values()) == ["curriculum"] and next(iter(r["que"])).startswith("/panel/chats/foto/")
    assert len(mirada) == 1 and mirada[0] < 100_000 and dichos == ["Cliente: [mandó la hoja de currículum llena a mano]"]  # se mira una vez, y la copia chica



def test_la_lista_guarda_el_filtro_y_deja_ver_mas_chats(chats):
    from panel.vistas_chats import VistasChats
    for i in range(130):
        chats.recibir(llega(f"m{i}", i + 1, f"5040000{i:04}"))
    v = VistasChats.__new__(VistasChats)
    v.c, v.m = chats, type("M", (), {"dia": lambda self, d: "hoy"})()
    filas = lambda **k: str(v.filas(**k))  # noqa: E731
    assert filas().count('class="fila-chat') == 60 and "Ver más chats" in filas()
    assert filas(n=180).count('class="fila-chat') == 130 and "Ver más chats" not in filas(n=180)
    assert "/panel/chats/1?ver=sin" in filas(ver="sin") and "?q=Cliente" in filas(q="Cliente") and '/panel/chats/1"' in filas()
