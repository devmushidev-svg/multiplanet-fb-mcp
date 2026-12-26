"""Panel de publicaciones: propuestas de los agentes, aprobación de una persona y publicación.

    datos.py         SQLite, estados y reglas (la fuente de verdad)
    precios.py       compara los precios del texto con la tabla de productos
    acceso.py        contraseña, sesiones y límite de intentos
    web.py/vistas.py pantallas; lo único que puede aprobar
    herramientas.py  herramientas MCP; ninguna aprueba
    publicador.py    publica lo aprobado cuando toca
    cola.py          el trabajo diario de los agentes: quién sigue, reintentos y fallos
    agentes.py       una dirección MCP por agente, cada una con sus permisos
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

from starlette.routing import Route

from . import agentes, demo, herramientas, web
from .acceso import Acceso, hash_valido
from .cola import Cola
from .datos import Almacen
from .publicador import Publicador, Rechazada

__all__ = ["Panel", "Rechazada", "activar"]
_log = logging.getLogger("fbmcp.panel")


@dataclass
class Panel:
    almacen: Almacen
    acceso: Acceso
    publicador: Publicador
    cola: Cola


def activar(mcp, *, usuario: str, clave_hash: str, carpeta: Path, tz: ZoneInfo, simulado: bool,
            publicar: Callable[[dict], Awaitable[str]], ruta_bandeja: Callable[[str], Path],
            parse_fecha: Callable[[str], datetime], recibir_imagenes: Callable, enlace: str = "",
            cookie_segura: bool = True, con_demo: bool = True) -> Panel | None:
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
    cola = Cola(almacen)
    panel = Panel(almacen, Acceso(almacen, usuario.strip(), clave_hash),
                  Publicador(almacen, publicar, antes=cola.vuelta), cola)
    web.registrar(mcp, almacen, panel.acceso, panel.publicador, cola, parse_fecha, enlace, cookie_segura)
    herramientas.registrar(mcp, almacen, ruta_bandeja, parse_fecha, enlace)
    mcp._mcp_server.instructions = (mcp._mcp_server.instructions or "") + herramientas.INSTRUCCIONES
    _al_encender(mcp, panel, recibir_imagenes)
    return panel


def _al_encender(mcp, panel: Panel, recibir_imagenes: Callable) -> None:
    """El publicador y las direcciones de los agentes viven mientras el servidor web está encendido.
    (El `lifespan` de FastMCP no sirve para esto: en modo stateless se ejecuta en cada petición.)"""
    original = mcp.streamable_http_app

    def app():
        aplicacion = original()
        puerta = agentes.Puerta(panel.cola, mcp.settings.transport_security, recibir_imagenes)
        aplicacion.router.routes.append(Route("/agente/{token}", endpoint=puerta))
        vida_anterior = aplicacion.router.lifespan_context

        @contextlib.asynccontextmanager
        async def vida(a):
            async with vida_anterior(a) as estado, puerta.abierta():
                tarea = asyncio.create_task(panel.publicador.correr())
                try:
                    yield estado
                finally:
                    tarea.cancel()
                    with contextlib.suppress(asyncio.CancelledError):
                        await tarea

        aplicacion.router.lifespan_context = vida
        return aplicacion

    mcp.streamable_http_app = app
