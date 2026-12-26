"""Trae de Facebook cómo les fue a las publicaciones de las páginas. Solo lee: aquí nada publica ni borra."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable

from .datos import PAGINAS, Almacen, Conflicto

_log = logging.getLogger("fbmcp.panel")
CADA = 3 * 3600


class NoConectada(Exception):
    """Esa página todavía no está conectada en el servidor: se salta sin marcar error."""


class NoSePudo(Exception):
    """Facebook no dejó leer. El mensaje es para la persona."""


class Medidor:
    """`leer(pagina)` devuelve las publicaciones recientes con sus números, y qué dato faltó (o "").
    `bajar(url)` devuelve la foto, o None si no se pudo: sin foto los números sirven igual."""

    def __init__(self, almacen: Almacen, leer: Callable[[str], Awaitable[tuple[list[dict], str]]],
                 bajar: Callable[[str], Awaitable[bytes | None]], cada: float = CADA):
        self.almacen, self.leer, self.bajar, self.cada = almacen, leer, bajar, cada
        self._aviso = asyncio.Event()
        self.midiendo = False

    def despertar(self) -> None:
        """Medir ya. Se llama desde el mismo bucle del servidor."""
        self.midiendo = True
        self._aviso.set()

    async def una_vuelta(self) -> int:
        self.midiendo = True
        total, fallas = 0, []
        try:
            for pagina, nombre in PAGINAS.items():
                try:
                    posts, falta = await self.leer(pagina)
                    con_foto = self.almacen.posts_con_foto([p["id"] for p in posts])
                    for p in posts:
                        p["foto"] = None if p["id"] in con_foto else await self._foto(p.get("imagen"))
                    self.almacen.guardar_posts(pagina, posts)
                    total += len(posts)
                    if falta:
                        fallas.append(f"{nombre}: {falta}")
                except NoConectada:
                    continue
                except NoSePudo as e:
                    fallas.append(f"{nombre}: {e}")
                except Exception:
                    _log.exception("no pude medir %s", pagina)
                    fallas.append(f"{nombre}: algo falló al leer Facebook.")
            self.almacen.anotar_medicion(" ".join(fallas))
        finally:
            self.midiendo = False
        return total

    async def _foto(self, url: str | None) -> str | None:
        try:
            datos = await self.bajar(url) if url else None
            return await asyncio.to_thread(self.almacen.guardar_foto, datos) if datos else None
        except (Conflicto, OSError):
            return None

    async def correr(self) -> None:
        while True:
            self._aviso.clear()
            try:
                await self.una_vuelta()
            except Exception:
                _log.exception("falló una vuelta del medidor")
            try:
                async with asyncio.timeout(self.cada):
                    await self._aviso.wait()
            except TimeoutError:
                pass
