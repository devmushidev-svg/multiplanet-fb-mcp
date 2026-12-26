"""Publica lo aprobado cuando llega su hora. Aquí no interviene ninguna IA."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from .datos import Almacen

_log = logging.getLogger("fbmcp.panel")


class Rechazada(Exception):
    """Facebook contestó que no: es seguro que no salió."""


class Publicador:
    """`publicar(publicacion)` devuelve el ID del post, o lanza Rechazada si seguro no salió.
    Cualquier otra cosa (tiempo agotado, corte, error raro) queda en «desconocido» y no se reintenta."""

    def __init__(self, almacen: Almacen, publicar: Callable[[dict], Awaitable[str]],
                 espera: float = 180, cada: float = 15, antes: Callable[[], None] | None = None):
        self.antes = antes  # el mantenimiento de la cola de tareas
        self.almacen, self.publicar, self.espera, self.cada = almacen, publicar, espera, cada
        self._aviso = asyncio.Event()
        self._bucle: asyncio.AbstractEventLoop | None = None

    def despertar(self) -> None:
        """Se puede llamar desde cualquier hilo."""
        if self._bucle and not self._bucle.is_closed():
            self._bucle.call_soon_threadsafe(self._aviso.set)

    async def una_vuelta(self) -> int:
        hechas = 0
        while pub := self.almacen.tomar_siguiente():
            hechas += 1
            try:
                async with asyncio.timeout(self.espera):
                    post_id = await self.publicar(pub)
                if not post_id:
                    raise RuntimeError("respuesta sin ID")
            except Rechazada as e:
                self.almacen.terminar(pub["id"], "fallido", error=str(e))
            except Exception as e:
                _log.warning("publicación %s sin confirmar: %s", pub["clave"], type(e).__name__)
                self.almacen.terminar(pub["id"], "desconocido", error="Facebook no confirmó a tiempo. "
                                      "Puede que haya salido: revisalo en la página antes de volver a intentar.")
            else:
                self.almacen.terminar(pub["id"], "publicado", post_id=post_id)
        return hechas

    async def correr(self) -> None:
        self._bucle = asyncio.get_running_loop()
        self.almacen.recuperar()
        while True:
            self._aviso.clear()
            try:
                if self.antes:
                    self.antes()
            except Exception:
                _log.exception("falló una vuelta de la cola de tareas")
            try:
                await self.una_vuelta()
            except Exception:
                _log.exception("falló una vuelta del publicador")
            try:
                async with asyncio.timeout(self.cada):
                    await self._aviso.wait()
            except TimeoutError:
                pass
