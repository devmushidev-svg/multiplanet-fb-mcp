"""Recibe lo que pasa en WhatsApp y mantiene viva la conexión: fotos y documentos por bajar, historial pendiente y avisos apagados.

La dirección /whatsapp/aviso es pública porque la llama WAIA Connect. Solo acepta avisos firmados y recientes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable

from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from .chats import Chats
from .datos import Conflicto
from .waia import Falla, Waia, firma_valida

CAMINO = "/whatsapp/aviso"
MAX_AVISO = 6 * 1024 * 1024  # un lote del historial trae hasta 500 mensajes
REVISAR_CADA = 15 * 60
_log = logging.getLogger("fbmcp.chats")


class Escucha:
    def __init__(self, chats: Chats, enlace: str, crear: Callable[[str], Waia] = Waia):
        self.c, self.url, self.crear = chats, enlace + CAMINO, crear
        self._hay_archivos, self._recibiendo = asyncio.Event(), asyncio.Semaphore(4)

    def _waia(self) -> Waia | None:
        llave = self.c.ajuste("llave")
        return self.crear(llave) if llave else None

    # -- conectar --------------------------------------------------------------------------

    async def conectar(self, llave: str) -> None:
        """El dueño pega la llave y nada más: aquí se crea el aviso, se guarda su secreto y se prueba."""
        llave = "".join(llave.split())
        if not llave.startswith("wc_") or not 16 <= len(llave) <= 300 or not llave.isascii():
            raise Conflicto("Esa no parece la llave. Empieza con wc_live_ y se copia completa.")
        if not self.url.startswith("https://"):
            raise Conflicto("Esto se conecta desde el servidor de verdad, no desde una prueba en la compu: WhatsApp necesita una "
                            "dirección pública a dónde avisar.")
        w = self.crear(llave)
        try:
            lineas = await w.lineas()
            id, secreto = await w.preparar_aviso(self.url)
            self.c.ajustar(llave=llave, secreto=secreto, aviso_id=id, falla=None, cuenta=None)
            for x in lineas:
                self.c.poner_linea(x["id"], x["telefono"], x["nombre"], x["estado"])
            llego = await w.probar_aviso(id)
        except Falla as e:
            raise Conflicto(str(e)) from None
        if not llego:
            self.c.ajustar(falla="La llave sirve, pero el mensaje de prueba no llegó al servidor. Lo reviso solo cada 15 minutos.")

    async def desconectar(self) -> None:
        """Deja de recibir. Lo que ya se guardó, queda."""
        w, id = self._waia(), self.c.ajuste("aviso_id")
        self.c.ajustar(llave=None, secreto=None, aviso_id=None, falla=None, cuenta=None)
        if w and id:
            try:
                await w.quitar_aviso(id)
            except Falla:
                _log.warning("chats: no pude quitar el aviso en WAIA; sin el secreto aquí ya no se acepta nada")

    # -- recibir ---------------------------------------------------------------------------

    async def recibir(self, request: Request) -> Response:
        secreto = self.c.ajuste("secreto")
        if not secreto:
            return PlainTextResponse("No existe.", 404)
        largo = request.headers.get("content-length", "0")
        if not largo.isascii() or not largo.isdecimal() or int(largo) > MAX_AVISO:
            return PlainTextResponse("Pesa demasiado.", 413)
        async with self._recibiendo:
            cuerpo = bytearray()
            async for parte in request.stream():
                cuerpo += parte
                if len(cuerpo) > MAX_AVISO:
                    return PlainTextResponse("Pesa demasiado.", 413)
            cuerpo = bytes(cuerpo)
            if not firma_valida(secreto, cuerpo, request.headers.get("x-connect-timestamp", ""),
                                request.headers.get("x-connect-signature-256", ""), time.time()):
                return PlainTextResponse("Firma inválida.", 401)
            try:
                sobre = json.loads(cuerpo)
            except ValueError:
                return PlainTextResponse("No se entiende.", 400)
            if isinstance(sobre, dict):
                # Solo se contesta «recibido» con todo ya guardado: si algo falla aquí, WAIA lo vuelve a mandar.
                await asyncio.to_thread(self.c.recibir, sobre)
        self._hay_archivos.set()
        return PlainTextResponse("ok")

    # -- en segundo plano ------------------------------------------------------------------

    async def bajar_archivos(self) -> int:
        """Los archivos vencen a los pocos días: se bajan apenas llegan."""
        w, n = self._waia(), 0
        while w and (x := await asyncio.to_thread(self.c.por_bajar)):
            try:
                await asyncio.to_thread(self.c.guardar_archivo, x, await w.archivo(x["archivo_id"]))
                n += 1
            except Falla as e:
                await asyncio.to_thread(self.c.no_bajo, x["id"], e.codigo in (404, 410, 413))
                if e.codigo == 401:
                    break
        return n

    async def revisar(self) -> None:
        """Lo que el aviso no trae solo: el estado de cada línea, un aviso apagado y el historial que no llegó."""
        w, id = self._waia(), self.c.ajuste("aviso_id")
        if not w:
            return
        try:
            for x in await w.lineas():
                self.c.poner_linea(x["id"], x["telefono"], x["nombre"], "sin recibir" if x["recibe"] == "lost" else x["estado"])
            if id and not await w.aviso_activo(id):
                await w.activar_aviso(id)
            self.c.ajustar(falla=None)
        except Falla as e:
            self.c.ajustar(falla=str(e))
            return
        for linea in self.c.lineas():
            try:
                for _ in range(60):
                    lotes = (await w.historial(linea["id"])).get("data") or []
                    if not lotes:
                        break
                    await asyncio.to_thread(self.c.recibir_lote, linea["id"], lotes[0])
                    await w.confirmar_historial(linea["id"], str(lotes[0]["batchId"]))
            except Falla as e:  # lo normal en una línea sin historial
                _log.info("chats: sin historial que pedir (%s)", e.codigo)

    async def correr(self) -> None:
        proxima = 0.0
        while True:
            try:
                if time.monotonic() >= proxima:
                    proxima = time.monotonic() + REVISAR_CADA
                    await self.revisar()
                self._hay_archivos.clear()
                await self.bajar_archivos()
            except Exception:
                _log.exception("chats: falló una vuelta")
            try:
                await asyncio.wait_for(self._hay_archivos.wait(), 60)
            except asyncio.TimeoutError:
                pass
