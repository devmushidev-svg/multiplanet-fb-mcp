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
    medidor.py       trae de Facebook los números de lo publicado
    cola.py          el trabajo diario de los agentes: quién sigue, reintentos y fallos
    agentes.py       una dirección MCP por agente, cada una con sus permisos
    taller.py        la dirección del programa que arma los videos

    chats.py         los chats de WhatsApp y lo que se aprende de ellos (en su propia base)
    waia.py          la conexión oficial de WhatsApp, por WAIA Connect
    zernio.py        la misma conexión, por Zernio: sirve para un segundo número
    escucha.py       la dirección a donde llegan los mensajes, y las fotos por bajar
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

from . import agentes, demo, herramientas, web, web_chats, web_mostrador, web_pedidos, web_publicaciones
from .acceso import Acceso, hash_valido
from .chats import Chats
from .cola import Cola
from .datos import Almacen
from .escucha import CAMINO, Escucha
from .paso import CAMINO as DE_PASO, Paso
from .ia import IA
from .marco import Marco
from .medidor import Medidor, NoConectada, NoSePudo
from .pedidos import Pedidos
from .publicador import Publicador, Rechazada
from .vistas_chats import VistasChats

__all__ = ["NoConectada", "NoSePudo", "Panel", "Rechazada", "activar"]
_log = logging.getLogger("fbmcp.panel")


@dataclass
class Panel:
    pedidos: Pedidos
    acceso: Acceso
    almacen: Almacen | None = None  # None: solo pedidos
    publicador: Publicador | None = None
    cola: Cola | None = None
    medidor: Medidor | None = None  # solo con Facebook de verdad
    chats: Chats | None = None
    escucha: Escucha | None = None


def activar(mcp, *, usuario: str, clave_hash: str, carpeta: Path, tz: ZoneInfo, simulado: bool,
            publicar: Callable[[dict], Awaitable[str]], ruta_bandeja: Callable[[str], Path],
            parse_fecha: Callable[[str], datetime], recibir_imagenes: Callable, enlace: str = "",
            cookie_segura: bool = True, con_demo: bool = True, publicar_de_verdad: bool = False,
            leer_posts: Callable[[str], Awaitable[tuple[list[dict], str]]] | None = None,
            bajar_foto: Callable[[str], Awaitable[bytes | None]] | None = None) -> Panel | None:
    """Enciende el panel sobre un servidor FastMCP. Si algo no está bien configurado devuelve None
    y no toca nada: el resto del servidor sigue igual."""
    if not usuario.strip() or not hash_valido(clave_hash):
        _log.warning("Panel apagado: hacen falta PANEL_USUARIO y un PANEL_CLAVE_HASH válido "
                     "(generalo con: python -m panel.clave).")
        return None
    pedidos = Pedidos(carpeta, tz)
    acceso = Acceso(pedidos, usuario.strip(), clave_hash)
    chats = Chats(carpeta, tz)
    paso = Paso(carpeta, enlace)
    escucha, ia = Escucha(chats, enlace, paso=paso), IA(pedidos)
    mcp.custom_route(CAMINO, methods=["POST"], name="whatsapp_aviso", include_in_schema=False)(escucha.recibir)
    mcp.custom_route(DE_PASO, methods=["GET"], name="de_paso", include_in_schema=False)(paso.dar)
    if not simulado and not publicar_de_verdad:
        # Los pedidos no tocan Facebook. Publicar de verdad se enciende aparte y a propósito.
        _log.warning("Panel: solo pedidos. Para publicar en Facebook desde el panel: PANEL_PUBLICAR=1.")
        sitio = web.Sitio(mcp, acceso, Marco(tz, pedidos.reloj, False, lambda: {"chats": len(chats.sin_responder())}), cookie_segura, enlace)
        ver_chats = VistasChats(chats, sitio.vista, False, ia.lista, pedidos.respuestas, pedidos.tarifas)
        web_pedidos.registrar(sitio, pedidos, ver_chats)
        web_mostrador.registrar(sitio, pedidos, ia, chats, paso)
        web_chats.registrar(sitio, chats, escucha, ver_chats, ia)
        _al_encender(mcp, pedidos, escucha)
        return Panel(pedidos, acceso, chats=chats, escucha=escucha)
    almacen = Almacen(carpeta, tz, simulado)
    if con_demo:
        demo.cargar(almacen)
    cola = Cola(almacen, chats)
    publicador = Publicador(almacen, publicar, antes=cola.vuelta)

    medidor = Medidor(almacen, leer_posts, bajar_foto) if not simulado and leer_posts and bajar_foto else None

    def avisos() -> dict[str, int]:
        return {"publicaciones": almacen.conteos().get("pendiente", 0), "chats": len(chats.sin_responder())}

    sitio = web.Sitio(mcp, acceso, Marco(tz, almacen.reloj, True, avisos, simulado), cookie_segura, enlace)
    ver_chats = VistasChats(chats, sitio.vista, True, ia.lista, pedidos.respuestas, pedidos.tarifas)
    web_publicaciones.registrar(sitio, almacen, publicador, cola, pedidos, parse_fecha, enlace, medidor, ver_chats)
    web_pedidos.registrar(sitio, pedidos, ver_chats)
    web_mostrador.registrar(sitio, pedidos, ia, chats, paso)
    web_chats.registrar(sitio, chats, escucha, ver_chats, ia)
    herramientas.registrar(mcp, almacen, ruta_bandeja, parse_fecha, enlace)
    mcp._mcp_server.instructions = (mcp._mcp_server.instructions or "") + herramientas.INSTRUCCIONES
    _al_encender(mcp, pedidos, escucha, publicador, lambda: agentes.Puerta(cola, mcp.settings.transport_security, recibir_imagenes), medidor)
    return Panel(pedidos, acceso, almacen, publicador, cola, medidor, chats, escucha)


async def _limpieza(pedidos: Pedidos, chats: Chats) -> None:
    """Una vez al día borra las fotos de pedidos viejos y los chats viejos."""
    while True:
        for que in (pedidos, chats):
            try:
                await asyncio.to_thread(que.limpiar)
            except Exception:
                _log.exception("falló la limpieza de %s", type(que).__name__.lower())
        await asyncio.sleep(24 * 3600)


def _al_encender(mcp, pedidos: Pedidos, escucha: Escucha, publicador: Publicador | None = None, crear_puerta: Callable | None = None,
                medidor: Medidor | None = None) -> None:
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
                tareas = [asyncio.create_task(_limpieza(pedidos, escucha.c)), asyncio.create_task(escucha.correr())]
                if publicador:
                    tareas.append(asyncio.create_task(publicador.correr()))
                if medidor:
                    tareas.append(asyncio.create_task(medidor.correr()))
                try:
                    yield estado
                finally:
                    for t in tareas:
                        t.cancel()
                    await asyncio.gather(*tareas, return_exceptions=True)

        aplicacion.router.lifespan_context = vida
        return aplicacion

    mcp.streamable_http_app = app
