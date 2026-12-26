"""Panel de publicaciones: propuestas de los agentes, aprobación de una persona y publicación.

    datos.py         SQLite, estados y reglas (la fuente de verdad)
    precios.py       compara los precios del texto con la tabla de productos
    acceso.py        contraseña, sesiones y límite de intentos
    web.py/vistas.py pantallas; lo único que puede aprobar
    herramientas.py  herramientas MCP; ninguna aprueba
    publicador.py    publica lo aprobado cuando toca
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import demo, herramientas, web
from .acceso import Acceso, hash_valido
from .datos import Almacen
from .publicador import Publicador, Rechazada

__all__ = ["Panel", "Rechazada", "activar"]
_log = logging.getLogger("fbmcp.panel")


@dataclass
class Panel:
    almacen: Almacen
    acceso: Acceso
    publicador: Publicador


def activar(mcp, *, usuario: str, clave_hash: str, carpeta: Path, tz: ZoneInfo, simulado: bool,
            publicar: Callable[[dict], Awaitable[str]], ruta_bandeja: Callable[[str], Path],
            parse_fecha: Callable[[str], datetime], enlace: str = "", cookie_segura: bool = True,
            con_demo: bool = True) -> Panel | None:
    """Enciende el panel sobre un servidor FastMCP. Si algo no está bien configurado devuelve None
    y no toca nada: el resto del servidor sigue igual."""
    if not simulado:
        _log.warning("Panel apagado: esta versión solo funciona en modo simulado (FB_DRY_RUN=1).")
        return None
    if not usuario.strip() or not hash_valido(clave_hash):
        _log.warning("Panel apagado: hacen falta PANEL_USUARIO y un PANEL_CLAVE_HASH válido "
                     "(generalo con: python -m panel.clave).")
        return None
    almacen = Almacen(carpeta, tz, simulado)
    if con_demo:
        demo.cargar(almacen)
    panel = Panel(almacen, Acceso(almacen, usuario.strip(), clave_hash), Publicador(almacen, publicar))
    web.registrar(mcp, almacen, panel.acceso, panel.publicador, parse_fecha, cookie_segura)
    herramientas.registrar(mcp, almacen, ruta_bandeja, parse_fecha, enlace)
    mcp._mcp_server.instructions = (mcp._mcp_server.instructions or "") + herramientas.INSTRUCCIONES
    _con_publicador(mcp, panel.publicador)
    return panel


def _con_publicador(mcp, publicador: Publicador) -> None:
    """El publicador corre mientras el servidor web está encendido. (El `lifespan` de FastMCP no
    sirve para esto: en modo stateless se ejecuta en cada petición.)"""
    original = mcp.streamable_http_app

    def app():
        aplicacion = original()
        vida_anterior = aplicacion.router.lifespan_context

        @contextlib.asynccontextmanager
        async def vida(a):
            async with vida_anterior(a) as estado:
                tarea = asyncio.create_task(publicador.correr())
                try:
                    yield estado
                finally:
                    tarea.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await tarea

        aplicacion.router.lifespan_context = vida
        return aplicacion

    mcp.streamable_http_app = app
