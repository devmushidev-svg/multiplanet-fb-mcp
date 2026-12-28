"""Recibe lo que pasa en WhatsApp y mantiene viva la conexión: fotos y documentos por bajar, historial pendiente y avisos apagados.

La dirección /whatsapp/aviso es pública porque la llama WAIA Connect. Solo acepta avisos firmados y recientes.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from collections.abc import Callable

from starlette.requests import Request
from starlette.responses import PlainTextResponse, Response

from .chats import LADO_FOTO, Chats
from .datos import Conflicto, NoExiste, escribir_foto
from .paso import Paso
from .waia import EVENTOS, Falla, Waia, firma_valida

CAMINO = "/whatsapp/aviso"
MAX_AVISO = 6 * 1024 * 1024  # un lote del historial trae hasta 500 mensajes
REVISAR_CADA = 15 * 60
_log = logging.getLogger("fbmcp.chats")


class Escucha:
    def __init__(self, chats: Chats, enlace: str, crear: Callable[[str], Waia] = Waia, paso: Paso | None = None):
        self.paso = paso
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
            self.c.ajustar(llave=llave, secreto=secreto, aviso_id=id, eventos=",".join(EVENTOS), falla=None, cuenta=None)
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

    # -- contestar -------------------------------------------------------------------------

    async def contestar(self, chat: int, texto: str, clave: str, archivo: bytes = b"", nombre: str = "") -> None:
        """Le manda al cliente de ese chat lo que escribió una persona. Es la única puerta de salida, y no la usa ningún agente."""
        texto, w, c = texto.strip(), self._waia(), await asyncio.to_thread(self.c.chat, chat)
        if not re.fullmatch(r"[\w-]{16,64}", clave):
            raise Conflicto("Actualizá la página e intentá otra vez.")
        if not texto and not archivo:
            raise Conflicto("Escribí el mensaje.")
        if len(texto) > (1024 if archivo else 4096):
            raise Conflicto("Ese mensaje es muy largo.")
        if not w or not self.c.hasta_cuando(c):
            raise Conflicto("Pasaron más de 24 horas desde que escribió. Contestale desde WhatsApp.")
        fin, sha = nombre.lower().rpartition(".")[2], None
        papel = "pdf" if archivo.startswith(b"%PDF-") else fin if archivo.startswith(b"PK") and fin in ("docx", "xlsx", "pptx") else ""
        if archivo and not papel:
            sha = (await asyncio.to_thread(escribir_foto, archivo, self.c.fotos, LADO_FOTO))[0]
        if archivo and not (self.paso and self.paso.enlace.startswith("https://")):
            raise Conflicto("Los archivos solo se pueden mandar desde el panel de verdad.")
        salida = await asyncio.to_thread(self.c.apartar_salida, chat, clave, texto)
        if salida["estado"] in ("enviado", "entregado", "leido"):
            return
        if archivo:
            datos = archivo if papel else await asyncio.to_thread(self.c.ruta_foto(sha).read_bytes)
            nombre = (re.sub(r"[^\w. ()-]", "", nombre).strip() or f"documento.{papel}")[-100:]
            medio = {"link": await asyncio.to_thread(self.paso.poner, datos, papel or "jpg")} | ({"caption": texto} if texto else {}) | ({"filename": nombre} if papel else {})
            tipo = "document" if papel else "image"
            cuerpo = {"type": tipo, tipo: medio}
        else:
            tipo, cuerpo = "text", {"type": "text", "text": {"body": texto}}
        try:
            r = await w.enviar(c["linea"], c["contacto"], cuerpo, clave)
        except Falla as e:
            await asyncio.to_thread(self.c.no_salio, salida, str(e) if e.codigo else "Fijate en WhatsApp antes de repetirlo.", bool(e.codigo))
            raise
        await asyncio.to_thread(self.c.salio, salida, r["id"], r["wamid"], tipo, sha, archivo if papel else None, nombre if papel else "")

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

    async def papel(self, mensaje: int):
        """(archivo, nombre) de un documento. Si aquí ya no está, se le pide otra vez a WhatsApp, que lo guarda unos días."""
        try:
            return await asyncio.to_thread(self.c.papel, mensaje)
        except NoExiste:
            w, id = self._waia(), await asyncio.to_thread(self.c.papel_pendiente, mensaje)
            if not w or not id:
                raise
        try:
            await asyncio.to_thread(self.c._guardar_papel, mensaje, await w.archivo(id))
        except Falla as e:
            if e.codigo in (404, 410):
                await asyncio.to_thread(self.c.papel_perdido, mensaje)
        return await asyncio.to_thread(self.c.papel, mensaje)

    async def revisar(self) -> None:
        """Lo que el aviso no trae solo: el estado de cada línea, un aviso apagado y el historial que no llegó."""
        if self.paso:
            self.paso.limpiar()
        w, id = self._waia(), self.c.ajuste("aviso_id")
        if not w:
            return
        try:
            for x in await w.lineas():
                self.c.poner_linea(x["id"], x["telefono"], x["nombre"], "sin recibir" if x["recibe"] == "lost" else x["estado"])
            if id and self.c.ajuste("eventos") != ",".join(EVENTOS):
                await w.escuchar(id)
                self.c.ajustar(eventos=",".join(EVENTOS))
            elif id and not await w.aviso_activo(id):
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
