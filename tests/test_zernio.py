"""El segundo número, por Zernio, con chats inventados y un Zernio falso: nada sale a internet."""

import asyncio
import base64
import hashlib
import hmac
import json
import time

import httpx
import pytest
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.testclient import TestClient

from panel.datos import Conflicto
from panel.escucha import CAMINO, Escucha
from panel.paso import Paso
from panel.waia import Waia
from panel.zernio import Zernio, mensaje, traducir
from test_chats import AHORA, CLIENTE, chats, jpg, llega  # noqa: F401

CUENTA, LINEA, CLAVE = "66b2e19d8c3f5a7e9d0b1c2d", "zer_66b2e19d8c3f5a7e9d0b1c2d", "clave-de-prueba-0001"


def aviso(id, tipo="message.received", hora="2030-05-10T17:50:00.000Z", dicho="Hola, ¿hacen toppers?", datos=None, **objeto):
    mio = tipo == "message.sent"
    o = {"id": id, "conversationId": "conv_1", "accountId": CUENTA, "platform": "whatsapp", "direction": "outgoing" if mio else "incoming", "message": dicho,
         "sentAt": hora, "sentVia": None, **objeto}
    return {"id": f"evt_{id}_{tipo}", "type": tipo, "apiVersion": 2, "createdAt": hora, "data": {
        "zernioMessageId": "z1", "conversation": {"id": "conv_1", "platformConversationId": CLIENTE, "participantId": CLIENTE, "contactId": None},
        "sender": {"id": "tienda" if mio else CLIENTE, "name": "Multi" if mio else "Cliente Inventado", **({} if mio else {"phoneNumber": f"+{CLIENTE}"})},
        "account": {"id": CUENTA, "platform": "whatsapp", "username": "+50400000088", "displayName": "Tienda"}, "object": o, **(datos or {})}}


class ZernioFalso:
    """Contesta como dice la documentación de Zernio y anota lo que se le pide."""

    def __init__(self):
        self.pedidos, self.avisos, self.mandados, self.activo, self.respuesta = [], [], [], True, None
        self.permiso, self.chats = "imported", [{"id": "conv_1", "accountId": CUENTA, "participantId": CLIENTE, "participantName": "Cliente Inventado"}]
        self.viejos = [{"id": f"wamid.v{i}", "direction": "outgoing" if i % 2 else "incoming", "message": f"mensaje {i}", "sentAt": f"2030-04-{i % 28 + 1:02}T10:00:00Z"} for i in range(150)]

    def __call__(self, r: httpx.Request) -> httpx.Response:
        camino, q = r.url.path.removeprefix("/v2"), dict(r.url.params)
        self.pedidos.append((r.method, camino, q))
        if r.headers["authorization"] != "Bearer sk_llave_inventada_1":
            return httpx.Response(401, json={"error": {"code": "invalid_credentials", "type": "x", "message": "no"}})
        if r.method == "POST" and camino == "/webhooks":
            d = json.loads(r.content)
            self.avisos = [{"id": "wh_z", "url": d["url"], "secreto": d["secret"], "eventos": d["events"]}]
            return httpx.Response(201, json={"id": "wh_z", "isActive": True, "secret": d["secret"]})
        if camino == "/messages":
            self.mandados.append((json.loads(r.content), r.headers["idempotency-key"]))
            return self.respuesta or httpx.Response(200, json={"conversationId": "conv_1", "messageId": "wamid.nuevo"})
        if camino.endswith("/messages"):
            desde = int(q.get("cursor", 0))
            hoja = sorted(self.viejos, key=lambda m: m["sentAt"], reverse=True)[desde:desde + 100]
            mas = desde + 100 < len(self.viejos)
            return httpx.Response(200, json={"data": hoja, "pagination": {"hasMore": mas, "nextCursor": str(desde + 100) if mas else None}})
        if "/media/" in camino:
            return httpx.Response(200, content=jpg())
        if camino == "/webhooks/wh_z/tests":
            return httpx.Response(200, json={"webhookId": "wh_z", "event": "webhook.test", "delivered": True, "errorMessage": None, "statusCode": None})
        return httpx.Response(200, json={
            "/accounts": {"data": [{"id": CUENTA, "platform": "whatsapp", "username": "+50400000088", "displayName": "Tienda", "status": "connected", "needsReconnection": False,
                                    "platformStatus": "active", "messagingRestriction": None}, {"id": "otra", "platform": "instagram"}]},
            f"/accounts/{CUENTA}/health": {"coexistenceHistorySync": self.permiso and {"status": self.permiso, "requestId": None, "refusedAt": None}},
            "/webhooks": {"data": self.avisos}, "/webhooks/wh_z": {"id": "wh_z", "isActive": self.activo},
            "/conversations": {"data": self.chats, "pagination": {"hasMore": False, "nextCursor": None}, "sync": {"nextUpdatedSince": "2030-05-10T17:59:00Z"}}}.get(camino, {}))


@pytest.fixture
def z(chats, tmp_path):  # noqa: F811
    falso = ZernioFalso()
    e = Escucha(chats, "https://panel.example", lambda ll: Waia(ll, httpx.MockTransport(lambda r: httpx.Response(200, json={"id": "msg_w", "wamid": "wamid.w", "status": "sent"}))),
                Paso(tmp_path, "https://panel.example"), lambda ll: Zernio(ll, httpx.MockTransport(falso), 0))
    asyncio.run(e.conectar(" sk_llave_inventada_1\n"))
    return e, falso


def test_se_conecta_sin_quitar_el_otro_numero(chats, z):  # noqa: F811
    e, falso = z
    [x] = chats.lineas()
    assert (x["id"], x["telefono"], x["nombre"], x["estado"]) == (LINEA, "50400000088", "Tienda", "connected")
    assert chats.conectado() and chats.ajuste("llave") == "" and falso.avisos[0]["url"] == f"https://panel.example{CAMINO}"
    chats.ajustar(llave="wc_live_inventada", secreto="s")
    with pytest.raises(Conflicto):
        asyncio.run(e.conectar("sk_llave_equivocada_1"))
    asyncio.run(e.desconectar_zernio())
    assert chats.ajuste("llave") and chats.conectado() and not chats.ajuste("z_llave") and ("DELETE", "/webhooks/wh_z", {}) in falso.pedidos


def test_solo_acepta_lo_que_firmo_zernio(chats, z):  # noqa: F811
    e, falso = z
    web = TestClient(Starlette(routes=[Route(CAMINO, e.recibir, methods=["POST"])]))

    def mandar(secreto=falso.avisos[0]["secreto"], hace=0, cambia=b"", s=aviso("wamid.1")):
        cuerpo, t = json.dumps(s).encode(), str(int(time.time()) - hace)
        firma = base64.b64encode(hmac.new(base64.b64decode(secreto[6:]), f"evt_1.{t}.".encode() + cuerpo, hashlib.sha256).digest()).decode()
        return web.post(CAMINO, content=cuerpo + cambia, headers={"webhook-id": "evt_1", "webhook-timestamp": t, "webhook-signature": f"v1,bm8= v1,{firma}"}).status_code
    otro = "whsec_" + base64.b64encode(b"x" * 32).decode()
    assert [mandar(otro), mandar(hace=400), mandar(cambia=b" "), web.post(CAMINO, content=b"{}", headers={"webhook-signature": ""}).status_code] == [401] * 4
    assert chats.numeros()["mensajes"] == 0
    assert mandar() == 200 and mandar() == 200 and chats.numeros()["mensajes"] == 1
    assert mandar(s={"id": "evt_t", "type": "webhook.test", "data": {}}) == 200
    corto = aviso("wamid.2")
    corto["data"]["object"] = {"id": "wamid.2", "type": "message", "conversationId": "conv_1", "accountId": CUENTA}
    assert mandar(s=corto | {"dataTruncated": True}) == 200 and chats.numeros()["mensajes"] == 1 and e._proxima == 0


def test_entra_todo_lo_que_pasa_en_un_chat(chats, z):  # noqa: F811
    e, _ = z
    for s in (aviso("wamid.1"), aviso("wamid.2", dicho="esta foto", attachments=[{"id": "991", "type": "image", "url": "https://zernio.com/api/v1/whatsapp/media/991"}]),
              aviso("wamid.3", dicho="tarea.pdf", attachments=[{"type": "file", "name": "tarea.pdf", "url": "https://zernio.com/api/v1/whatsapp/media/992?a=1"}]),
              aviso("wamid.4", "message.sent", "2030-05-10T17:55:00Z", "Sí, con gusto", {"metadata": {"source": "whatsapp_business_app"}}),
              aviso("wamid.1", "message.edited", dicho="Hola, ¿hacen toppers grandes?"), aviso("ig", platform="instagram")):
        if t := traducir(s):
            chats.recibir(t)
    c = chats.chat(1)
    assert (c["linea"], c["telefono"], c["titulo"]) == (LINEA, CLIENTE, "Cliente Inventado")
    assert [(m["mio"], m["tipo"], m["texto"], m["nombre_archivo"]) for m in c["mensajes"]] == [
        (0, "text", "Hola, ¿hacen toppers grandes?", ""), (0, "image", "esta foto", ""), (0, "document", "", "tarea.pdf"), (1, "text", "Sí, con gusto", "")]
    asyncio.run(e.bajar_archivos())
    assert chats.chat(1)["mensajes"][1]["foto"]
    chats.recibir(traducir(aviso("wamid.1", "message.deleted")))
    assert chats.chat(1)["mensajes"][0]["borrado"]
    for tipo, estado in (("disconnected", "disconnected"), ("connected", "connected"), ("restricted", "restricted")):
        chats.recibir(traducir({"id": tipo, "type": f"account.{tipo}", "data": {"object": {"id": CUENTA, "platform": "whatsapp", "username": "+50400000088"}}}))
        assert chats.lineas()[0]["estado"] == estado


def test_cada_chat_contesta_por_su_numero(chats, z):  # noqa: F811
    e, falso = z
    chats.ajustar(llave="wc_live_inventada", secreto="s")
    chats.recibir(llega("m1"))  # el mismo cliente, en el número de WAIA
    chats.recibir(traducir(aviso("wamid.1")))
    por_zernio = next(c["id"] for c in chats.recientes() if c["linea"] == LINEA)
    asyncio.run(e.contestar(por_zernio, "Con gusto", CLAVE))
    asyncio.run(e.contestar(por_zernio, "La cotización", CLAVE + "b", b"%PDF-1.4 falso", "coti.pdf"))
    assert falso.mandados[0] == ({"accountId": CUENTA, "to": f"+{CLIENTE}", "message": "Con gusto"}, CLAVE)
    d = falso.mandados[1][0]
    assert d["attachmentType"] == "file" and d["attachmentName"] == "coti.pdf" and d["message"] == "La cotización" and d["attachmentUrl"].startswith("https://")
    otro = next(c["id"] for c in chats.recientes() if c["linea"] != LINEA)
    asyncio.run(e.contestar(otro, "Hola", CLAVE + "c"))
    assert len(falso.mandados) == 2  # ese salió por WAIA


def test_si_no_sale_lo_dice(chats, z):  # noqa: F811
    e, falso = z
    chats.recibir(traducir(aviso("wamid.1")))
    falso.respuesta = httpx.Response(400, json={"error": {"code": "template_required", "type": "x", "message": "no"}})
    with pytest.raises(Exception, match="24 horas"):
        asyncio.run(e.contestar(1, "Hola", CLAVE))
    falso.respuesta = None
    asyncio.run(e.contestar(1, "Hola", CLAVE + "b"))
    chats.recibir(traducir(aviso("wamid.nuevo", "message.failed", deliveryError={"code": 131042, "message": "pago"})))
    assert not [m for m in chats.chat(1)["mensajes"] if m["mio"]]


def test_trae_los_chats_viejos_y_despues_solo_lo_nuevo(chats, z):  # noqa: F811
    e, falso = z
    falso.permiso = "requested"
    falso.viejos[3]["attachments"] = [{"type": "image"}]  # una foto que WhatsApp ya no guarda
    asyncio.run(e.traer_viejos())
    assert chats.numeros()["mensajes"] == 150 and chats.lineas()[0]["historial"] == "llegando" and chats.chat(1)["titulo"] == "Cliente Inventado"
    falso.permiso = "imported"
    asyncio.run(e.traer_viejos())
    assert chats.lineas()[0]["historial"] == "completo" and chats.numeros()["mensajes"] == 150
    falso.pedidos.clear()
    asyncio.run(e.traer_viejos())
    assert [q["updatedSince"] for _, camino, q in falso.pedidos if camino == "/conversations"] == ["2030-05-10T17:59:00Z"]
    assert sum(camino.endswith("/messages") for _, camino, _ in falso.pedidos) == 1  # no vuelve a bajar todo


def test_reactiva_el_aviso_y_dice_si_la_llave_murio(chats, z):  # noqa: F811
    e, falso = z
    falso.activo = False
    asyncio.run(e.revisar())
    assert ("PATCH", "/webhooks/wh_z", {}) in falso.pedidos and not chats.ajuste("z_falla")
    chats.ajustar(z_llave="sk_llave_vieja_00001")
    asyncio.run(e.revisar())
    assert "llave de Zernio" in chats.ajuste("z_falla")


def test_un_mensaje_raro_no_traba():
    assert traducir({"type": "message.received"}) is None and traducir({"type": "message.received", "data": {"object": {"accountId": CUENTA}}})
    assert mensaje(LINEA, {"id": "x", "direction": "incoming", "attachments": [{"type": "raro"}]}, CLIENTE)[0]["type"] == "unsupported"


def test_la_pantalla_de_conexion_muestra_los_dos_y_no_se_cae(chats, z):  # noqa: F811
    from panel.vistas_chats import VistasChats
    e, _ = z
    chats.ajustar(llave="wc_live_inventada", secreto="s", z_falla="Zernio no respondió.")
    chats.poner_linea("conn_1", "50400000099", "Tigo", "disconnected")
    marco = type("M", (), {"pagina": lambda self, *a, **k: (a, k)})()
    v = VistasChats.__new__(VistasChats)
    v.c, v.m = chats, marco
    partes, mas = v.conexion({"csrf": "x", "dueno": True, "usuario": "prueba"})
    texto = " ".join(map(str, partes)) + str(mas["aviso"])
    for x in ("Tigo", "Tienda", "volvé a conectarla en WAIA Connect", "Dejar de recibir por Zernio", "WAIA Connect y Zernio", "Zernio no respondió."):
        assert x in texto
    assert "sk_llave" not in texto


def test_un_numero_se_pasa_de_waia_a_zernio_con_sus_chats(chats, z):  # noqa: F811
    e, falso = z
    chats.recibir(llega("wamid.v9"))  # entró por WAIA, con el número 5040…99
    chats.recibir(llega("wamid.viejo", 20, "50400000002"))
    chats.poner_linea("conn_1", "50400000099", "Tigo", "connected")
    chats.poner_historial("conn_1", "completo")
    otra = "ab" * 12
    nuevo = aviso("wamid.n1", accountId=otra, datos={"account": {"id": otra, "platform": "whatsapp", "username": "+504 0000-0099"}})
    chats.recibir(traducir(nuevo))  # llega un mensaje antes de saber que se pasó: al mismo chat de siempre
    assert {x["id"] for x in chats.lineas()} == {LINEA, "conn_1"} and len(chats.chat(1)["mensajes"]) == 2
    chats.poner_linea(f"zer_{otra}", "50400000099", "Tienda", "disconnected")  # todavía no está conectado: no se mueve
    assert "conn_1" in {x["id"] for x in chats.lineas()}
    chats.poner_linea(f"zer_{otra}", "50400000099", "Tienda", "connected")
    for estado in ("disconnected", "connected"):  # WAIA sigue contando lo suyo un rato, y ya no la regresa
        chats.poner_linea("conn_1", "50400000099", "Tigo", estado)
    chats.recibir({"id": "evt_fin", "type": "connection.disconnected", "connection": {"id": "conn_1", "phoneNumber": "+50400000099"}, "data": {}})
    linea = next(x for x in chats.lineas() if x["telefono"] == "50400000099")
    assert (linea["id"], linea["estado"], linea["historial"], linea["chats"]) == (f"zer_{otra}", "connected", "completo", 2) and len(chats.lineas()) == 2
    chats.recibir(llega("wamid.tarde", 1))  # un aviso atrasado de WAIA
    assert chats.chat(1)["linea"] == f"zer_{otra}" and [m["texto"] for m in chats.chat(1)["mensajes"]].count("Hola, ¿hacen toppers?") == 3
    asyncio.run(e.traer_viejos())  # Zernio repite el historial: lo que ya estaba no se duplica
    assert chats.numeros()["mensajes"] == 153 and chats.chat(1)["id"] == 1
    asyncio.run(e.contestar(1, "Con gusto", CLAVE))
    assert falso.mandados[0][0]["accountId"] == otra
    chats.poner_linea(f"zer_{otra}", "50400000099", "Tienda", "disconnected")
    chats.poner_linea("conn_1", "50400000099", "Tigo", "connected")  # y si se regresa a WAIA, también
    assert chats.chat(1)["linea"] == "conn_1"


def test_si_ya_habia_un_chat_del_mismo_cliente_se_juntan(chats):  # noqa: F811
    chats.recibir(llega("wamid.a"))
    chats.recibir({**llega("wamid.b"), "id": "evt_b", "connection": {"id": LINEA}})  # sin decir qué número es
    assert len(chats.lineas()) == 2
    chats.poner_linea(LINEA, "50400000099", "Tienda", "connected")
    assert len(chats.lineas()) == 1 and [m["wamid"] for m in chats.chat(1)["mensajes"]] == ["wamid.a", "wamid.b"]
