"""Panel del negocio: pedidos, y publicaciones que proponen los agentes y aprueba una persona.

    pedidos.py       pedidos, pagos, tarifas y equipo (en su propia base)
    paginas.py       cuenta las páginas de un PDF sin guardarlo

    datos.py         SQLite, estados y reglas (la fuente de verdad)
    precios.py       compara los precios del texto con la tabla de productos
    acceso.py        contraseña, sesiones y límite de intentos
    web.py           sesión, permisos y formularios; marco.py, lo común de las pantallas
    web_*/vistas_*   pantallas; las de publicaciones son lo único que puede aprobar
    herramientas.py  herramientas MCP; ninguna aprueba
    publicador.py    publica lo aprobado cuando toca
    cola.py          el trabajo diario de los agentes: quién sigue, reintentos y fallos
    agentes.py       una dirección MCP por agente, cada una con sus permisos
    taller.py        la dirección del programa que arma los videos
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

from . import agentes, demo, herramientas, web, web_pedidos, web_publicaciones
from .acceso import Acceso, hash_valido
from .cola import Cola
from .datos import Almacen
from .marco import Marco
from .pedidos import Pedidos
from .publicador import Publicador, Rechazada

__all__ = ["Panel", "Rechazada", "activar"]
_log = logging.getLogger("fbmcp.panel")


@dataclass
class Panel:
    pedidos: Pedidos
    acceso: Acceso
    almacen: Almacen | None = None  # None: solo pedidos
    publicador: Publicador | None = None
    cola: Cola | None = None


def activar(mcp, *, usuario: str, clave_hash: str, carpeta: Path, tz: ZoneInfo, simulado: bool,
            publicar: Callable[[dict], Awaitable[str]], ruta_bandeja: Callable[[str], Path],
            parse_fecha: Callable[[str], datetime], recibir_imagenes: Callable, enlace: str = "",
            cookie_segura: bool = True, con_demo: bool = True) -> Panel | None:
    """Enciende el panel sobre un servidor FastMCP. Si algo no está bien configurado devuelve None
    y no toca nada: el resto del servidor sigue igual."""
    if not usuario.strip() or not hash_valido(clave_hash):
        _log.warning("Panel apagado: hacen falta PANEL_USUARIO y un PANEL_CLAVE_HASH válido "
                     "(generalo con: python -m panel.clave).")
        return None
    pedidos = Pedidos(carpeta, tz)
    acceso = Acceso(pedidos, usuario.strip(), clave_hash)
    if not simulado:
        # Los pedidos no tocan Facebook, así que sirven ya. Las publicaciones siguen solo en modo de prueba.
        _log.warning("Panel: solo pedidos. Las publicaciones funcionan únicamente en modo simulado (FB_DRY_RUN=1).")
        web_pedidos.registrar(web.Sitio(mcp, acceso, Marco(tz, pedidos.reloj, False), cookie_segura, enlace), pedidos)
        _al_encender(mcp, pedidos)
        return Panel(pedidos, acceso)
    almacen = Almacen(carpeta, tz, simulado)
    if con_demo:
        demo.cargar(almacen)
    cola = Cola(almacen)
    publicador = Publicador(almacen, publicar, antes=cola.vuelta)

    def avisos() -> dict[str, int]:
        return {"publicaciones": almacen.conteos().get("pendiente", 0)}

    sitio = web.Sitio(mcp, acceso, Marco(tz, almacen.reloj, True, avisos), cookie_segura, enlace)
    web_publicaciones.registrar(sitio, almacen, publicador, cola, pedidos, parse_fecha, enlace)
    web_pedidos.registrar(sitio, pedidos)
    herramientas.registrar(mcp, almacen, ruta_bandeja, parse_fecha, enlace)
    mcp._mcp_server.instructions = (mcp._mcp_server.instructions or "") + herramientas.INSTRUCCIONES
    _al_encender(mcp, pedidos, publicador, lambda: agentes.Puerta(cola, mcp.settings.transport_security, recibir_imagenes))
    return Panel(pedidos, acceso, almacen, publicador, cola)


async def _limpieza(pedidos: Pedidos) -> None:
    """Una vez al día borra las fotos de pedidos viejos."""
    while True:
        try:
            await asyncio.to_thread(pedidos.limpiar)
        except Exception:
            _log.exception("falló la limpieza de fotos de pedidos")
        await asyncio.sleep(24 * 3600)


def _al_encender(mcp, pedidos: Pedidos, publicador: Publicador | None = None, crear_puerta: Callable | None = None) -> None:
    """El publicador y las direcciones de los agentes viven mientras el servidor web está encendido.
    (El `lifespan` de FastMCP no sirve para esto: en modo stateless se ejecuta en cada petición.)"""
    original = mcp.streamable_http_app

    def app():
        aplicacion = original()
        puerta = crear_puerta() if crear_puerta else None
        for camino in ("/agente/{token}", "/agente/{token}/{resto:path}") if puerta else ():
            aplicacion.router.routes.append(Route(camino, endpoint=puerta))
        vida_anterior = aplicacion.router.lifespan_context

        @contextlib.asynccontextmanager
        async def vida(a):
            async with vida_anterior(a) as estado, puerta.abierta() if puerta else contextlib.nullcontext():
                tareas = [asyncio.create_task(_limpieza(pedidos))]
                if publicador:
                    tareas.append(asyncio.create_task(publicador.correr()))
                try:
                    yield estado
                finally:
                    for t in tareas:
                        t.cancel()
                    await asyncio.gather(*tareas, return_exceptions=True)

        aplicacion.router.lifespan_context = vida
        return aplicacion

    mcp.streamable_http_app = app
