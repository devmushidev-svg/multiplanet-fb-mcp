"""La conexión oficial de WhatsApp Business, a través de WAIA Connect (una empresa autorizada por Meta).

El celular sigue funcionando igual: WAIA manda una copia de cada mensaje a /whatsapp/aviso.
Se puede contestar, pero solo cuando una persona toca «Enviar» en el panel: ni los agentes ni la IA tienen cómo mandar nada.
"""

from __future__ import annotations

import hashlib
import hmac
import re

import httpx

BASE = "https://api.waiaconnect.com/v1"
EVENTOS = ["message.received", "message.echo", "message.edited", "message.revoked", "message.status",
           "history.batch", "history.synced", "history.completed", "history.dropped",
           "connection.created", "connection.status_changed", "connection.disconnected",
           "account.trial_warning", "account.trial_expired"]
MAX_ARCHIVO = 12 * 1024 * 1024
VENTANA = 300  # segundos: un aviso firmado más viejo que esto no se acepta


# por qué no salió, con palabras de aquí. La clave es el código de WAIA o el de Meta.
MOTIVOS = {"WINDOW_24H_EXPIRED": "Pasaron más de 24 horas desde que escribió. Contestale desde WhatsApp.", "TRIAL_EXPIRED": "Se venció la prueba de WAIA. Contestale desde WhatsApp.",
           "TRIAL_DAILY_LIMIT": "Se llegó al límite de hoy de la prueba de WAIA.", "QUOTA_EXCEEDED": "Se llegó al límite del plan de WAIA.", "RATE_LIMITED": "Van muchos mensajes seguidos. Esperá un minuto.",
           "CONNECTION_NOT_READY": "Esa línea está desconectada en WAIA.", "INVALID_RECIPIENT": "Ese número no sirve para mandarle mensajes.", "MEDIA_DOWNLOAD_FAILED": "WhatsApp no pudo bajar el archivo.",
           "MEDIA_FILE_REJECTED": "WhatsApp no aceptó ese archivo.", "131047": "Pasaron más de 24 horas desde que escribió. Contestale desde WhatsApp.", "131026": "Ese número no puede recibir mensajes.",
           "131042": "Meta no lo dejó salir por el pago de la cuenta de WhatsApp.", "141006": "Meta no lo dejó salir por el pago de la cuenta de WhatsApp."}


def motivo(*codigos) -> str:
    return next((MOTIVOS[str(c)] for c in codigos if str(c) in MOTIVOS), "WhatsApp no lo aceptó" + (f" ({codigos[0]})." if codigos and codigos[0] else "."))


class Falla(Exception):
    """WAIA no respondió o dijo que no. `codigo` es el HTTP (0 si no hubo respuesta)."""

    def __init__(self, mensaje: str, codigo: int = 0):
        super().__init__(mensaje)
        self.codigo = codigo


def firma_valida(secreto: str, cuerpo: bytes, momento: str, firma: str, ahora: float) -> bool:
    """La firma cubre la hora y el cuerpo tal como llegó: nadie más puede inventar un mensaje ni repetir uno viejo."""
    if not secreto or not re.fullmatch(r"\d{9,11}", momento) or abs(ahora - int(momento)) > VENTANA:
        return False
    esperada = "sha256=" + hmac.new(secreto.encode(), momento.encode() + b"." + cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada.encode(), firma.encode())


class Waia:
    def __init__(self, llave: str, transporte: httpx.AsyncBaseTransport | None = None):
        self._llave, self._transporte = llave, transporte

    def _cliente(self, espera: float = 20) -> httpx.AsyncClient:
        return httpx.AsyncClient(headers={"Authorization": f"Bearer {self._llave}"}, timeout=espera,
                                 transport=self._transporte)

    async def _pedir(self, metodo: str, camino: str, **mas) -> dict:
        try:
            async with self._cliente() as c:
                r = await c.request(metodo, BASE + camino, **mas)
        except httpx.HTTPError:
            raise Falla("WAIA Connect no respondió. Probá en unos minutos.") from None
        if r.status_code == 401:
            raise Falla("Esa llave no sirve. Copiala completa: empieza con wc_live_.", 401)
        try:
            datos = r.json()
        except ValueError:
            datos = {}
        if r.status_code >= 400:
            error = datos.get("error") if isinstance(datos, dict) else None
            codigo = error.get("code") if isinstance(error, dict) else None
            raise Falla(f"WAIA Connect dijo que no ({codigo or r.status_code}).", r.status_code)
        return datos if isinstance(datos, dict) else {}

    async def lineas(self) -> list[dict]:
        """Los números conectados, como los da GET /connections (displayPhone, metaStatus)."""
        r = []
        for c in (await self._pedir("GET", "/connections")).get("connections", []):
            if isinstance(c, dict) and c.get("id"):
                r.append({"id": str(c["id"]), "telefono": str(c.get("displayPhone") or c.get("phoneNumber") or ""),
                          "nombre": str(c.get("label") or ""),
                          "estado": "banned" if c.get("disconnectReason") == "banned" else str(c.get("metaStatus") or ""),
                          "recibe": c.get("receiving")})
        return r

    async def preparar_aviso(self, url: str) -> tuple[str, str]:
        """Deja un aviso hacia nuestra dirección y devuelve (id, secreto). Si ya había uno, lo reusa con secreto nuevo."""
        for w in (await self._pedir("GET", "/webhooks")).get("webhooks", []):
            if w.get("url") == url:
                await self._pedir("PATCH", f"/webhooks/{w['id']}", json={"active": True, "events": EVENTOS})
                d = await self._pedir("POST", f"/webhooks/{w['id']}/rotate-secret")
                return str(w["id"]), self._secreto(d)
        d = await self._pedir("POST", "/webhooks", json={"url": url, "events": EVENTOS})
        return str((d.get("webhook") or d).get("id") or ""), self._secreto(d)

    @staticmethod
    def _secreto(d: dict) -> str:
        s = d.get("secret") or (d.get("webhook") or {}).get("secret")
        if not s:
            raise Falla("WAIA Connect no dio el secreto para firmar los avisos.")
        return str(s)

    async def aviso_activo(self, id: str) -> bool:
        d = await self._pedir("GET", f"/webhooks/{id}")
        return bool((d.get("webhook") or d).get("active", True))

    async def activar_aviso(self, id: str) -> None:
        await self._pedir("PATCH", f"/webhooks/{id}", json={"active": True})

    async def quitar_aviso(self, id: str) -> None:
        await self._pedir("DELETE", f"/webhooks/{id}")

    async def probar_aviso(self, id: str) -> bool:
        return (await self._pedir("POST", f"/webhooks/{id}/test")).get("ok") is True

    async def escuchar(self, id: str) -> None:
        """Pide todos los tipos de aviso que hoy se usan: una conexión vieja puede no tener los nuevos."""
        await self._pedir("PATCH", f"/webhooks/{id}", json={"active": True, "events": EVENTOS})

    async def enviar(self, linea: str, contacto: str, cuerpo: dict, clave: str) -> dict:
        """Manda un mensaje y espera unos segundos a ver si salió: {id, wamid, salio}. Repetirlo con la misma `clave` no lo manda dos veces.
        Una Falla con código 0 quiere decir que no se sabe si salió."""
        a = {"to": contacto} if re.fullmatch(r"\d{8,15}", contacto) else {"recipient": contacto}
        for vez in (1, 2):
            try:
                async with self._cliente(30) as c:
                    r = await c.post(BASE + "/messages", json={"connectionId": linea, **a, **cuerpo}, headers={"Idempotency-Key": clave, "Prefer": "wait=12"})
                d = r.json()
                if r.status_code < 500 or vez == 2:
                    break
            except (httpx.HTTPError, ValueError):
                if vez == 2:
                    raise Falla("WAIA no contestó, así que no sé si salió. Tocá «Enviar» otra vez: si ya había salido, no se repite.") from None
        d = d if isinstance(d, dict) else {}
        if r.status_code >= 500:
            raise Falla("WAIA está fallando y no sé si salió. Tocá «Enviar» otra vez: si ya había salido, no se repite.")
        if r.status_code >= 400:
            e = d.get("error") if isinstance(d.get("error"), dict) else {}
            detalles = e.get("details") if isinstance(e.get("details"), dict) else {}
            raise Falla("La llave de WAIA ya no sirve." if r.status_code == 401 else motivo(e.get("code") or r.status_code, detalles.get("metaCode")), r.status_code)
        if d.get("status") in ("held", "failed"):
            raise Falla(motivo(d.get("lastErrorCode") or d.get("reason")), 422)
        return {"id": str(d.get("id") or ""), "wamid": str(d.get("wamid") or ""), "salio": d.get("status") == "sent"}

    async def historial(self, linea: str) -> dict:
        """El primer lote que no se pudo entregar por aviso, si queda alguno."""
        return await self._pedir("GET", f"/connections/{linea}/history", params={"limit": 1})

    async def confirmar_historial(self, linea: str, lote: str) -> None:
        await self._pedir("POST", f"/connections/{linea}/history/{lote}/ack")

    async def archivo(self, id: str) -> bytes:
        try:
            async with self._cliente(60) as c, c.stream("GET", f"{BASE}/media/{id}") as r:
                if r.status_code != 200:
                    raise Falla(f"No dieron el archivo ({r.status_code}).", r.status_code)
                datos = bytearray()
                async for parte in r.aiter_bytes():
                    datos += parte
                    if len(datos) > MAX_ARCHIVO:
                        raise Falla("El archivo pesa demasiado.", 413)
                return bytes(datos)
        except httpx.HTTPError:
            raise Falla("Se cortó la descarga.") from None
