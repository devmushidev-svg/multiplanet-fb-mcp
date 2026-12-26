"""Herramientas MCP del panel. Crean y leen; NINGUNA aprueba, rechaza ni publica.

Aprobar solo existe en panel/web.py, detrás de la sesión de una persona.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

from .datos import ESTADOS, PAGINAS, Almacen, Conflicto, desde_iso
from .precios import mostrar

LEE = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=False)
ESCRIBE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
Agente = Annotated[str, Field(min_length=2, max_length=40, description="Tu nombre: 'Claude', 'ChatGPT', etc.")]
Pagina = Literal["tocoa", "floristeria"]
INSTRUCCIONES = (
    " Panel de aprobación: para PROPONER publicaciones (sin orden explícita de publicar) usá crear_borrador; "
    "una persona las aprueba en el panel y vos no podés aprobarlas. Consultá listar_productos antes de escribir un "
    "precio y ligá el producto al borrador; nunca inventés precios. Al terminar una tarea usá registrar_actividad."
)


def resumen(almacen: Almacen, b: dict, enlace: str = "", completo: bool = False) -> str:
    cuando = (f"{desde_iso(b['programado_para']).astimezone(almacen.tz):%Y-%m-%d %H:%M}"
              if b["programado_para"] else "al aprobar")
    lineas = [f"Borrador {b['id']} · versión {b['version']} · {b['estado'].upper()} · {PAGINAS[b['pagina']]} "
              f"· sale: {cuando} · fotos: {len(b['fotos'])}" + (" · EJEMPLO" if b["es_ejemplo"] else "")]
    if completo:
        lineas.append(f"Autor de esta versión: {b['autor']}" + (f" ({b['nota']})" if b["nota"] else ""))
        for p in b["productos"]:
            lineas.append(f"Producto {p['id']}: {p['nombre']} = {mostrar(p['precio_centavos'])}")
        lineas += ["Texto:", b["texto"]]
        if b["publicacion"] and b["publicacion"]["error"]:
            lineas.append(f"Detalle de la publicación: {b['publicacion']['error']}")
    else:
        lineas.append("  " + " ".join(b["texto"].split())[:120])
    if b["estado"] in ("borrador", "pendiente", "aprobado"):
        lineas += [f"  NO SE PUEDE APROBAR: {p}" for p in b["revision"].problemas]
    if enlace:
        lineas.append(f"Se aprueba en {enlace}/panel/borradores/{b['id']}")
    return "\n".join(lineas)


def registrar(mcp: FastMCP, almacen: Almacen, ruta_bandeja: Callable[[str], Path],
              parse_fecha: Callable[[str], datetime], enlace: str) -> None:
    def fecha_futura(fecha: str | None) -> datetime | None:
        if not fecha:
            return None
        dt = parse_fecha(fecha)
        if dt <= almacen.reloj():
            raise ValueError(f"La fecha {fecha} ya pasó.")
        return dt

    async def fotos_de_bandeja(nombres: list[str]) -> list[str]:
        rutas = [ruta_bandeja(n) for n in nombres]
        if any(r.stat().st_size > 40 * 1024 * 1024 for r in rutas):
            raise Conflicto("Por ahora los borradores solo llevan fotos (no videos) de hasta 40 MB.")
        return [await asyncio.to_thread(lambda r=r: almacen.guardar_foto(r.read_bytes(), r.name)) for r in rutas]

    @mcp.tool(annotations=ESCRIBE)
    async def crear_borrador(agente: Agente, texto: str, pagina: Pagina = "tocoa",
                             imagenes: list[str] | None = None, productos: list[int] | None = None,
                             fecha: str | None = None, listo: bool = True) -> str:
        """Deja una PROPUESTA de publicación para que una persona la apruebe en el panel. No publica nada.

        Args:
            agente: Tu nombre, ej. 'Claude' o 'ChatGPT'.
            texto: Texto completo del post.
            pagina: 'tocoa' (por defecto) o 'floristeria' (contenido floral).
            imagenes: Nombres de fotos de la bandeja (ver listar_imagenes). Hasta 10. Opcional.
            productos: Números de los productos mencionados (ver listar_productos). Obligatorio si el texto
                       trae un precio: el precio debe ser igual al de la tabla.
            fecha: 'AAAA-MM-DD HH:MM' en hora de Honduras. Si se omite, sale al aprobarse.
            listo: True lo manda a aprobar; False lo guarda como borrador sin terminar.
        """
        cuando = fecha_futura(fecha)
        id = almacen.crear_borrador(texto, pagina, agente, await fotos_de_bandeja(imagenes or []),
                                    productos or [], cuando, listo)
        return resumen(almacen, almacen.borrador(id), enlace)

    @mcp.tool(annotations=ESCRIBE)
    async def corregir_borrador(agente: Agente, borrador_id: int, version: int, texto: str | None = None,
                                pagina: Pagina | None = None, imagenes: list[str] | None = None,
                                productos: list[int] | None = None, fecha: str | None = None) -> str:
        """Guarda una versión nueva de un borrador y lo deja pendiente. Si estaba aprobado, esa aprobación
        deja de valer. Lo que omitás queda igual.

        Args:
            agente: Tu nombre.
            borrador_id: Número del borrador.
            version: La versión que leíste con leer_borrador. Si ya hay otra más nueva, no se guarda.
            texto: Texto nuevo completo.
            pagina: Página nueva.
            imagenes: Fotos de la bandeja que REEMPLAZAN a las actuales. [] las quita.
            productos: Números de productos que REEMPLAZAN a los actuales. [] los quita.
            fecha: 'AAAA-MM-DD HH:MM', o '' para que salga al aprobarse.
        """
        b = almacen.borrador(borrador_id)
        cuando = (desde_iso(b["programado_para"]) if b["programado_para"] else None) if fecha is None \
            else fecha_futura(fecha)
        almacen.corregir(
            borrador_id, version, agente, b["texto"] if texto is None else texto, pagina or b["pagina"],
            b["fotos"] if imagenes is None else await fotos_de_bandeja(imagenes),
            [p["id"] for p in b["productos"]] if productos is None else productos, cuando, tipo="agente")
        return resumen(almacen, almacen.borrador(borrador_id), enlace)

    @mcp.tool(annotations=LEE)
    async def leer_borrador(borrador_id: int) -> str:
        """Muestra un borrador completo: texto, estado, versión, productos y qué falta corregir."""
        return resumen(almacen, almacen.borrador(borrador_id), completo=True)

    @mcp.tool(annotations=LEE)
    async def listar_borradores(estado: Literal[ESTADOS] | None = None, limite: int = 20) -> str:
        """Lista los borradores del panel, del más reciente al más viejo. Se puede filtrar por estado."""
        filas = almacen.listar((estado,) if estado else (), max(1, min(limite, 100)))
        return "\n".join(resumen(almacen, b) for b in filas) or "No hay borradores."

    @mcp.tool(annotations=LEE)
    async def listar_productos() -> str:
        """Productos con su precio oficial y vigencia. Es la única fuente válida de precios para un post."""
        filas = []
        for p in almacen.productos(solo_activos=True):
            vigencia = " ".join(f"{palabra} {p[campo]}" for palabra, campo in
                                (("desde", "vigente_desde"), ("hasta", "vigente_hasta")) if p[campo])
            filas.append(f"- {p['id']}: {p['nombre']} = {mostrar(p['precio_centavos'])}"
                         + (f" (vigente {vigencia})" if vigencia else "")
                         + (" · EJEMPLO" if p["es_ejemplo"] else ""))
        return "\n".join(filas) or "Todavía no hay productos. Una persona los agrega en el panel."

    @mcp.tool(annotations=ESCRIBE)
    async def registrar_actividad(agente: Agente, tarea: Annotated[str, Field(min_length=3, max_length=120)],
                                  detalle: Annotated[str, Field(max_length=500)] = "",
                                  estado: Literal["en_curso", "terminada", "fallida"] = "terminada",
                                  borrador_id: int | None = None) -> str:
        """Anota en el panel qué tarea hiciste, para que el equipo lo vea. No cambia ningún borrador.
        No incluyás datos de clientes, contraseñas ni enlaces secretos."""
        almacen.anotar_agente(agente.strip(), tarea.strip(), detalle.strip(), estado, borrador_id)
        return f"Anotado: {agente} · {tarea} ({estado.replace('_', ' ')})."
