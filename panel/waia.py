"""La conexión oficial de WhatsApp Business, a través de WAIA Connect (una empresa autorizada por Meta).

El celular sigue funcionando igual: WAIA manda una copia de cada mensaje a /whatsapp/aviso y aquí solo se leen.
No hay ninguna función para mandar mensajes, a propósito.
"""

from __future__ import annotations

import hashlib
import hmac
import re

import httpx

BASE = "https://api.waiaconnect.com/v1"
EVENTOS = ["message.received", "message.echo", "message.edited", "message.revoked",
           "history.batch", "history.synced", "history.completed", "history.dropped",
           "connection.created", "connection.status_changed", "connection.disconnected",
           "account.trial_warning", "account.trial_expired"]
MAX_ARCHIVO = 12 * 1024 * 1024
VENTANA = 300  # segundos: un aviso firmado más viejo que esto no se acepta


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
        """Los números conectados. Los nombres de los campos se leen con tolerancia: su documentación no los fija todos."""
        r = []
        for c in (await self._pedir("GET", "/connections")).get("connections", []):
            if isinstance(c, dict) and c.get("id"):
                r.append({"id": str(c["id"]), "telefono": str(c.get("phoneNumber") or c.get("displayPhoneNumber") or c.get("phone") or ""),
                          "nombre": str(c.get("label") or c.get("verifiedName") or c.get("name") or ""),
                          "estado": str(c.get("status") or ""), "recibe": c.get("receiving")})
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
