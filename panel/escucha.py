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
from . import zernio
from .waia import EVENTOS, Falla, Waia, firma_valida
from .zernio import Zernio

CAMINO = "/whatsapp/aviso"
MAX_AVISO = 6 * 1024 * 1024  # un lote del historial trae hasta 500 mensajes
REVISAR_CADA = 15 * 60
_log = logging.getLogger("fbmcp.chats")


class Escucha:
    def __init__(self, chats: Chats, enlace: str, crear: Callable[[str], Waia] = Waia, paso: Paso | None = None,
                 crear_z: Callable[[str], Zernio] = Zernio):
        self.paso, self.crear_z, self._z_lista = paso, crear_z, ("", None)
        self.c, self.url, self.crear = chats, enlace + CAMINO, crear
        self._hay_archivos, self._recibiendo = asyncio.Event(), asyncio.Semaphore(4)
        self._proxima, self._viejos = 0.0, None  # lo viejo se trae aparte: la primera vez tarda varios minutos y no debe frenar las fotos

    def _waia(self) -> Waia | None:
        llave = self.c.ajuste("llave")
        return self.crear(llave) if llave else None

    def _zernio(self) -> Zernio | None:
        """Siempre la misma mientras no cambie la llave: así lleva la cuenta de cuántos pedidos van por minuto."""
        llave = self.c.ajuste("z_llave")
        if self._z_lista[0] != llave:
            self._z_lista = (llave, self.crear_z(llave) if llave else None)
        return self._z_lista[1]

    def _de(self, id: str) -> Waia | Zernio | None:
        """La conexión de ese número, o de ese archivo."""
        return self._zernio() if zernio.es_de_aqui(id) else self._waia()

    # -- conectar --------------------------------------------------------------------------

    async def conectar(self, llave: str) -> None:
        """El dueño pega la llave y nada más: aquí se crea el aviso, se guarda su secreto y se prueba. La de WAIA empieza con wc_; otra es de Zernio."""
        llave = "".join(llave.split())
        if not 16 <= len(llave) <= 300 or not llave.isascii():
            raise Conflicto("Esa no parece la llave. Copiala completa.")
        if not self.url.startswith("https://"):
            raise Conflicto("Esto se conecta desde el servidor de verdad, no desde una prueba en la compu: WhatsApp necesita una "
                            "dirección pública a dónde avisar.")
        if not llave.startswith("wc_"):
            return await self._conectar_zernio(llave)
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

    async def _conectar_zernio(self, llave: str) -> None:
        z = self.crear_z(llave)
        try:
            lineas = await z.lineas()
            id, secreto = await z.preparar_aviso(self.url)
            self.c.ajustar(z_llave=llave, z_secreto=secreto, z_aviso_id=id, z_eventos=",".join(zernio.EVENTOS), z_falla=None)
            for x in lineas:
                self.c.poner_linea(x["id"], x["telefono"], x["nombre"], x["estado"])
            llego = await z.probar_aviso(id)
        except Falla as e:
            raise Conflicto(str(e)) from None
        self._revisar_ya()
        if not llego:
            self.c.ajustar(z_falla="La llave de Zernio sirve, pero el mensaje de prueba no llegó al servidor. Lo reviso solo cada 15 minutos.")

    async def desconectar_zernio(self) -> None:
        z, id = self._zernio(), self.c.ajuste("z_aviso_id")
        self.c.ajustar(z_llave=None, z_secreto=None, z_aviso_id=None, z_falla=None)
        if z and id:
            try:
                await z.quitar_aviso(id)
            except Falla:
                _log.warning("chats: no pude quitar el aviso en Zernio; sin el secreto aquí ya no se acepta nada")

    async def desconectar(self) -> None:
        """Deja de recibir lo de WAIA. Lo que ya se guardó, queda."""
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
        texto, c = texto.strip(), await asyncio.to_thread(self.c.chat, chat)
        w = self._de(c["linea"])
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
        de_zernio = "webhook-signature" in request.headers
        secreto = self.c.ajuste("z_secreto" if de_zernio else "secreto")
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
            h = request.headers
            if not (zernio.firma_valida(secreto, h.get("webhook-id", ""), h.get("webhook-timestamp", ""), h["webhook-signature"], cuerpo, time.time())
                    if de_zernio else firma_valida(secreto, cuerpo, h.get("x-connect-timestamp", ""), h.get("x-connect-signature-256", ""), time.time())):
                return PlainTextResponse("Firma inválida.", 401)
            try:
                sobre = json.loads(cuerpo)
            except ValueError:
                return PlainTextResponse("No se entiende.", 400)
            if isinstance(sobre, dict) and de_zernio:
                if sobre.get("dataTruncated"):  # era tan largo que no lo mandaron: se va a buscar
                    self._revisar_ya()
                    sobre = None
                else:
                    sobre = zernio.traducir(sobre)
            if isinstance(sobre, dict):
                # Solo se contesta «recibido» con todo ya guardado: si algo falla aquí, WAIA lo vuelve a mandar.
                await asyncio.to_thread(self.c.recibir, sobre)
        self._hay_archivos.set()
        return PlainTextResponse("ok")

    # -- en segundo plano ------------------------------------------------------------------

    async def bajar_archivos(self) -> int:
        """Los archivos vencen a los pocos días: se bajan apenas llegan."""
        n = 0
        while x := await asyncio.to_thread(self.c.por_bajar):
            try:
                if not (w := self._de(x["archivo_id"])):
                    raise Falla("Esa conexión ya no está.", 401)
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
            id = await asyncio.to_thread(self.c.papel_pendiente, mensaje)
            if not id or not (w := self._de(id)):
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
        await self._revisar_zernio()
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
            if zernio.es_de_aqui(linea["id"]):
                continue
            try:
                for _ in range(60):
                    lotes = (await w.historial(linea["id"])).get("data") or []
                    if not lotes:
                        break
                    await asyncio.to_thread(self.c.recibir_lote, linea["id"], lotes[0])
                    await w.confirmar_historial(linea["id"], str(lotes[0]["batchId"]))
            except Falla as e:  # lo normal en una línea sin historial
                _log.info("chats: sin historial que pedir (%s)", e.codigo)

    async def _revisar_zernio(self) -> None:
        z, id = self._zernio(), self.c.ajuste("z_aviso_id")
        if not z:
            return
        try:
            for x in await z.lineas():
                self.c.poner_linea(x["id"], x["telefono"], x["nombre"], x["estado"])
            if id and self.c.ajuste("z_eventos") != ",".join(zernio.EVENTOS):
                await z.escuchar(id)
                self.c.ajustar(z_eventos=",".join(zernio.EVENTOS))
            elif id and not await z.aviso_activo(id):
                await z.activar_aviso(id)
            self.c.ajustar(z_falla=None)
        except Falla as e:
            self.c.ajustar(z_falla=str(e))

    async def traer_viejos(self) -> None:
        """Zernio no avisa del historial: guarda los chats viejos y aquí se le piden. De paso trae lo que un aviso perdido dejó afuera."""
        z = self._zernio()
        for linea in self.c.lineas() if z else []:
            if not zernio.es_de_aqui(linea["id"]):
                continue
            clave, nuevos, siguiente = f"z_desde:{linea['id']}", 0, ""
            try:
                permiso = await z.historial(linea["id"])
                async for chats, hora in z.cambiados(linea["id"], self.c.ajuste(clave) or "2020-01-01T00:00:00Z"):
                    siguiente = hora or siguiente
                    for chat in chats:
                        async for lote in z.mensajes(linea["id"], chat):
                            n = await asyncio.to_thread(self.c.recibir_lote, linea["id"], {"messages": lote})
                            nuevos += n
                            self._hay_archivos.set()
                            if not n and linea["historial"] == "completo":
                                break  # de aquí para atrás ya está todo
            except Falla as e:
                _log.warning("chats: no pude traer lo viejo de Zernio (%s)", e.codigo)
                continue
            if siguiente:
                self.c.ajustar(**{clave: siguiente})
            if linea["historial"] != "completo":
                self.c.poner_historial(linea["id"], "sin permiso" if permiso in ("declined", "already_synced", "refused") else
                                       "llegando" if permiso == "requested" or permiso and nuevos else "completo")

    def _revisar_ya(self) -> None:
        self._proxima = 0.0
        self._hay_archivos.set()

    async def _sin_caerse(self) -> None:
        try:
            await self.traer_viejos()
        except Exception:
            _log.exception("chats: falló traer lo viejo")

    async def correr(self) -> None:
        try:
            await self._vueltas()
        finally:
            if self._viejos:
                self._viejos.cancel()

    async def _vueltas(self) -> None:
        while True:
            try:
                if time.monotonic() >= self._proxima:
                    self._proxima = time.monotonic() + REVISAR_CADA
                    await self.revisar()
                    if not self._viejos or self._viejos.done():
                        self._viejos = asyncio.create_task(self._sin_caerse())
                self._hay_archivos.clear()
                await self.bajar_archivos()
            except Exception:
                _log.exception("chats: falló una vuelta")
            try:
                await asyncio.wait_for(self._hay_archivos.wait(), 60)
            except asyncio.TimeoutError:
                pass
