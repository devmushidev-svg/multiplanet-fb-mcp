"""La otra conexión oficial de WhatsApp Business: Zernio. Sirve para tener un segundo número sin pagar otro plan.

Zernio habla distinto que WAIA Connect. Aquí se traduce todo a la misma forma, y el resto del panel no nota la diferencia.
Igual que con WAIA, solo sale un mensaje cuando una persona toca «Enviar».
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import hmac
import re
import secrets
import time
from datetime import datetime

import httpx

from .waia import MAX_ARCHIVO, VENTANA, Falla, motivo

BASE = "https://api.zernio.com/v2"
MARCA = "zer_"  # así empiezan aquí los números que entran por Zernio
EVENTOS = ["message.received", "message.sent", "message.delivered", "message.read", "message.failed", "message.edited", "message.deleted",
           "account.connected", "account.disconnected", "account.restricted", "account.recovered"]
RITMO = 1.5  # segundos entre pedidos de fondo: la cuenta gratis deja 60 por minuto, y contestar va primero
TIPOS = {"image": "image", "video": "video", "audio": "audio", "voice": "audio", "file": "document", "document": "document", "sticker": "sticker"}
MOTIVOS = {"template_required": "Pasaron más de 24 horas desde que escribió. Contestale desde WhatsApp.",
           "reconnect_required": "Ese número se desconectó de Zernio. Contestale desde WhatsApp.", "account_not_found": "Ese número ya no está en Zernio.",
           "payment_required": "Zernio pide un pago. Contestale desde WhatsApp.", "rate_limit_exceeded": "Van muchos mensajes seguidos. Esperá un minuto."}


def es_de_aqui(id: str) -> bool:
    return id.startswith(MARCA)


def secreto_nuevo() -> str:
    return "whsec_" + base64.b64encode(secrets.token_bytes(32)).decode()


def firma_valida(secreto: str, id: str, momento: str, firmas: str, cuerpo: bytes, ahora: float) -> bool:
    """Firma «Standard Webhooks»: cubre el número de aviso, la hora y el cuerpo tal como llegó."""
    if not secreto.startswith("whsec_") or not id or not re.fullmatch(r"\d{9,11}", momento) or abs(ahora - int(momento)) > VENTANA:
        return False
    try:
        llave = base64.b64decode(secreto[6:], validate=True)
    except (binascii.Error, ValueError):
        return False
    esperada = base64.b64encode(hmac.new(llave, f"{id}.{momento}.".encode() + cuerpo, hashlib.sha256).digest())
    return any(hmac.compare_digest(esperada, f[3:].encode()) for f in firmas.split() if f.startswith("v1,"))


def _telefono(x) -> str:
    """Solo los números, como los guarda el panel. Si no es un teléfono (hay quien lo esconde), queda tal cual."""
    t = str(x or "").strip()
    n = re.sub(r"[\s()+-]", "", t)
    return n if re.fullmatch(r"\d{8,15}", n) else t


def _segundos(x) -> str:
    try:
        return str(int(datetime.fromisoformat(str(x).replace("Z", "+00:00")).timestamp()))
    except ValueError:
        return ""


def mensaje(linea: str, m: dict, contacto: str) -> tuple[dict, bool]:
    """(el mensaje con la forma de Meta, si le falta el archivo)."""
    mio, texto = m.get("direction") == "outgoing", str(m.get("message") or "")
    r = {"id": str(m.get("id") or ""), "timestamp": _segundos(m.get("sentAt") or m.get("createdAt")), "to" if mio else "from": contacto}
    a = next((a for a in m.get("attachments") or [] if isinstance(a, dict)), None)
    datos = m.get("metadata") if isinstance(m.get("metadata"), dict) else {}
    if a and (tipo := TIPOS.get(str(a.get("type")))):
        media = str(a.get("id") or "") or (re.search(r"/whatsapp/media/([\w-]+)", str(a.get("url") or "")) or ["", ""])[1]
        media = f"{linea}.{media}" if re.fullmatch(r"[\w-]{1,120}", media) else ""
        nombre = str(a.get("name") or "")
        return r | {"type": tipo, tipo: {"id": media, "caption": "" if texto == nombre else texto, "filename": nombre}}, not media
    if isinstance(datos.get("location"), dict):
        return r | {"type": "location", "location": datos["location"]}, False
    if a or not texto:
        return r | {"type": "contacts" if a and "contact" in str(a.get("type")) else "unsupported"}, False
    return r | {"type": "text", "text": {"body": texto}}, False


def traducir(s: dict) -> dict | None:
    """Un aviso de Zernio, como si lo mandara WAIA. None si no es de un chat de WhatsApp."""
    tipo, d = str(s.get("type") or ""), s.get("data") if isinstance(s.get("data"), dict) else {}
    o = d.get("object") if isinstance(d.get("object"), dict) else {}
    if s.get("test") or tipo not in EVENTOS:
        return None
    cuenta = d.get("account") if isinstance(d.get("account"), dict) else {}
    if str(o.get("platform") or cuenta.get("platform") or "whatsapp") != "whatsapp":
        return None
    es_cuenta = tipo.startswith("account.")
    id = str((o.get("id") if es_cuenta else o.get("accountId") or cuenta.get("id")) or "")
    if not re.fullmatch(r"[\w-]{4,64}", id):
        return None
    linea = MARCA + id
    r = {"id": s.get("id"), "createdAt": s.get("createdAt"), "connection": {"id": linea, "phoneNumber": _telefono(cuenta.get("username") or o.get("username")) if cuenta or es_cuenta else ""}}
    if es_cuenta:
        return r | {"type": "connection.status_changed", "data": {"status": {"disconnected": "disconnected", "restricted": "restricted"}.get(tipo[8:], "connected")}}
    if tipo == "message.deleted":
        return r | {"type": "message.revoked", "data": {"originalMessageId": o.get("id")}}
    if tipo in ("message.delivered", "message.read", "message.failed"):
        error = o.get("deliveryError") if isinstance(o.get("deliveryError"), dict) else {}
        return r | {"type": "message.status", "data": {"messageId": o.get("id"), "status": tipo[8:], "failureCode": error.get("code"), "metaCode": error.get("code")}}
    c, quien = (d.get(k) if isinstance(d.get(k), dict) else {} for k in ("conversation", "sender"))
    mio = tipo == "message.sent" or o.get("direction") == "outgoing"
    contacto = _telefono(c.get("participantId") if mio else quien.get("phoneNumber") or o.get("senderPhoneNumber") or c.get("participantId") or quien.get("id"))
    m, falta = mensaje(linea, {**o, "direction": "outgoing" if mio else "incoming", "metadata": d.get("metadata") or o.get("metadata")}, contacto)
    if tipo == "message.edited":
        return r | {"type": tipo, "data": {"message": m, "originalMessageId": o.get("id"), "origin": "device" if mio else ""}}
    return r | {"type": "message.echo" if mio else "message.received",
                "data": {"message": m, "contacts": [{"profile": {"name": quien.get("name") or quien.get("whatsappUsername")}}]}, "sin_archivo": falta}


class Zernio:
    def __init__(self, llave: str, transporte: httpx.AsyncBaseTransport | None = None, ritmo: float = RITMO):
        self._llave, self._transporte, self._ritmo, self._turno, self._ultimo = llave, transporte, ritmo, asyncio.Lock(), 0.0

    def _cliente(self, espera: float = 20) -> httpx.AsyncClient:
        return httpx.AsyncClient(headers={"Authorization": f"Bearer {self._llave}"}, timeout=espera, transport=self._transporte)

    async def _calma(self) -> None:
        async with self._turno:
            await asyncio.sleep(max(0, self._ultimo + self._ritmo - time.monotonic()))
            self._ultimo = time.monotonic()

    async def _pedir(self, metodo: str, camino: str, fondo: bool = False, **mas) -> dict:
        for vez in (1, 2, 3):
            if fondo:
                await self._calma()
            try:
                async with self._cliente() as c:
                    r = await c.request(metodo, BASE + camino, **mas)
            except httpx.HTTPError:
                raise Falla("Zernio no respondió. Probá en unos minutos.") from None
            if r.status_code != 429 or not fondo or vez == 3:
                break
            espera = r.headers.get("retry-after", "")
            await asyncio.sleep(min(60, int(espera) if espera.isdecimal() else 15) if self._ritmo else 0)
        try:
            d = r.json() if r.content else {}
        except ValueError:
            d = {}
        d = d if isinstance(d, dict) else {}
        if r.status_code >= 400:
            codigo = (d.get("error") or {}).get("code") if isinstance(d.get("error"), dict) else None
            if r.status_code == 401 and codigo != "reconnect_required":
                raise Falla("Esa llave de Zernio no sirve. Copiala completa.", 401)
            raise Falla(MOTIVOS.get(str(codigo), f"Zernio dijo que no ({codigo or r.status_code})."), r.status_code)
        return d

    async def lineas(self) -> list[dict]:
        r = []
        for a in (await self._pedir("GET", "/accounts", params={"limit": 100})).get("data") or []:
            if isinstance(a, dict) and a.get("platform") == "whatsapp" and a.get("id"):
                mal = a.get("status") == "disconnected" or a.get("needsReconnection")
                r.append({"id": f"{MARCA}{a['id']}", "telefono": _telefono(a.get("username")), "nombre": str(a.get("displayName") or ""),
                          "estado": "disconnected" if mal else "restricted" if a.get("platformStatus") == "restricted" or a.get("messagingRestriction") else "connected", "recibe": None})
        return r

    # -- el aviso --------------------------------------------------------------------------

    async def preparar_aviso(self, url: str) -> tuple[str, str]:
        """Deja un aviso hacia nuestra dirección y devuelve (id, secreto). Si ya había uno nuestro, se cambia por uno nuevo."""
        for w in (await self._pedir("GET", "/webhooks", params={"limit": 100})).get("data") or []:
            if isinstance(w, dict) and w.get("url") == url:
                await self.quitar_aviso(str(w["id"]))
        secreto = secreto_nuevo()
        d = await self._pedir("POST", "/webhooks", headers={"Idempotency-Key": secrets.token_hex(16)},
                              json={"name": "Panel de la tienda", "url": url, "events": EVENTOS, "secret": secreto})
        id = str((d.get("data") if isinstance(d.get("data"), dict) else d).get("id") or "")
        if not id:
            raise Falla("Zernio no dejó armado el aviso. Probá otra vez.")
        return id, secreto

    async def aviso_activo(self, id: str) -> bool:
        d = await self._pedir("GET", f"/webhooks/{id}")
        return bool((d.get("data") if isinstance(d.get("data"), dict) else d).get("isActive", True))

    async def activar_aviso(self, id: str) -> None:
        await self._pedir("PATCH", f"/webhooks/{id}", json={"isActive": True})

    async def escuchar(self, id: str) -> None:
        await self._pedir("PATCH", f"/webhooks/{id}", json={"isActive": True, "events": EVENTOS})

    async def quitar_aviso(self, id: str) -> None:
        await self._pedir("DELETE", f"/webhooks/{id}")

    async def probar_aviso(self, id: str) -> bool:
        d = await self._pedir("POST", f"/webhooks/{id}/tests", json={})
        return (d.get("data") if isinstance(d.get("data"), dict) else d).get("delivered") is True

    # -- mandar ----------------------------------------------------------------------------

    async def enviar(self, linea: str, contacto: str, cuerpo: dict, clave: str) -> dict:
        """Lo mismo que en WAIA. Repetirlo con la misma `clave` no lo manda dos veces; código 0 en la Falla quiere decir que no se sabe si salió."""
        tipo = cuerpo["type"]
        d = {"accountId": linea.removeprefix(MARCA)} | ({"to": f"+{contacto}"} if re.fullmatch(r"\d{8,15}", contacto) else {"conversationId": contacto})
        if tipo == "text":
            d["message"] = cuerpo["text"]["body"]
        else:
            x = cuerpo[tipo]
            d |= {"attachmentUrl": x["link"], "attachmentType": "image" if tipo == "image" else "file"}
            d |= ({"message": x["caption"]} if x.get("caption") else {}) | ({"attachmentName": x["filename"]} if x.get("filename") else {})
        for vez in (1, 2):
            try:
                async with self._cliente(30) as c:
                    r = await c.post(BASE + "/messages", json=d, headers={"Idempotency-Key": clave})
                s = r.json()
                if r.status_code < 500 or vez == 2:
                    break
            except (httpx.HTTPError, ValueError):
                if vez == 2:
                    raise Falla("Zernio no contestó, así que no sé si salió. Tocá «Enviar» otra vez: si ya había salido, no se repite.") from None
        s = s if isinstance(s, dict) else {}
        if r.status_code >= 500:
            raise Falla("Zernio está fallando y no sé si salió. Tocá «Enviar» otra vez: si ya había salido, no se repite.")
        if r.status_code >= 400:
            e = s.get("error") if isinstance(s.get("error"), dict) else {}
            de_meta = re.search(r"\b1[34]\d{4}\b", str(e.get("message") or ""))  # el número de error de Meta, si lo dice
            raise Falla("La llave de Zernio ya no sirve." if r.status_code == 401 and e.get("code") == "invalid_credentials" else
                        MOTIVOS.get(str(e.get("code"))) or motivo(de_meta[0] if de_meta else e.get("code") or r.status_code), r.status_code)
        s = s.get("data") if isinstance(s.get("data"), dict) else s
        if s.get("partialFailure"):
            raise Falla("El archivo salió, pero el texto no. Mandá el texto aparte.", 422)
        wamid = str(s.get("messageId") or "")
        return {"id": wamid, "wamid": wamid, "salio": True}

    # -- lo que ya estaba ------------------------------------------------------------------

    async def historial(self, linea: str) -> str:
        """Cómo va el permiso del historial: requested, imported, declined, already_synced, refused, o vacío si nadie lo pidió."""
        d = await self._pedir("GET", f"/accounts/{linea.removeprefix(MARCA)}/health", fondo=True)
        x = (d.get("data") if isinstance(d.get("data"), dict) else d).get("coexistenceHistorySync")
        return str(x.get("status") or "") if isinstance(x, dict) else ""

    async def _hojas(self, camino: str, **params):
        while True:
            d = await self._pedir("GET", camino, fondo=True, params={"limit": 100, **params})
            yield d
            hoja = d.get("pagination") if isinstance(d.get("pagination"), dict) else {}
            if not hoja.get("hasMore") or not hoja.get("nextCursor"):
                return
            params["cursor"] = hoja["nextCursor"]

    async def cambiados(self, linea: str, desde: str):
        """(chats que cambiaron desde esa hora, la hora para la próxima vez)."""
        async for d in self._hojas("/conversations", accountId=linea.removeprefix(MARCA), platform="whatsapp", updatedSince=desde):
            yield [c for c in d.get("data") or [] if isinstance(c, dict) and c.get("id") and not c.get("isGroup")], str((d.get("sync") or {}).get("nextUpdatedSince") or "")

    async def mensajes(self, linea: str, chat: dict):
        """Los mensajes de un chat, del más nuevo al más viejo, en lotes listos para guardar."""
        contacto, nombre = _telefono(chat.get("participantId") or chat.get("platformConversationId")), str(chat.get("participantName") or "")
        async for d in self._hojas(f"/conversations/{chat['id']}/messages", accountId=linea.removeprefix(MARCA), sort="sent-desc", include="metadata"):
            lote = []
            for m in d.get("data") or []:
                if isinstance(m, dict) and m.get("id") and not m.get("isDeleted"):
                    x, falta = mensaje(linea, m, contacto)
                    lote.append({"contact": contacto, "name": nombre, "direction": "out" if m.get("direction") == "outgoing" else "in", "message": x,
                                 "connect": {"media": {"status": "unavailable"}} if falta else {}})
            yield lote

    async def archivo(self, id: str) -> bytes:
        linea, _, media = id.partition(".")
        await self._calma()
        try:
            async with self._cliente(60) as c, c.stream("GET", f"{BASE}/channels/whatsapp/{linea.removeprefix(MARCA)}/media/{media}") as r:
                if r.status_code != 200:
                    raise Falla(f"No dieron el archivo ({r.status_code}).", r.status_code)
                datos = bytearray()
                async for parte in r.aiter_bytes():
                    datos += parte
                    if len(datos) > MAX_ARCHIVO:
                        raise Falla("El archivo pesa demasiado.", 413)
                return bytes(datos)
        except httpx.HTTPError:
            raise Falla("Zernio no respondió.") from None
