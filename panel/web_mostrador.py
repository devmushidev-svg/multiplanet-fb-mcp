"""Páginas del mostrador: las usa el equipo, y el dueño también puede verlas."""

from __future__ import annotations

from starlette.requests import Request

from .datos import Conflicto
from .pedidos import Pedidos
from .vistas_mostrador import VistasMostrador
from .web import Sitio, ir, pagina
from .web_pedidos import AVISOS as DE_PEDIDOS

AVISOS = DE_PEDIDOS | {"respuesta": ("bien", "Respuesta guardada."), "sin-respuesta": ("bien", "Respuesta quitada.")}


def registrar(sitio: Sitio, pedidos: Pedidos) -> None:
    ruta, ver = sitio.ruta, VistasMostrador(pedidos, sitio.vista)

    def aviso_de(request: Request):
        return AVISOS.get(request.query_params.get("ok", ""))

    @ruta("/panel/mostrador", ["GET"], equipo=True)
    async def mostrador(request, sesion):
        return pagina(ver.tablero(sesion, aviso_de(request)))

    @ruta("/panel/hoja", ["GET"], equipo=True)
    async def hoja(request, sesion):
        return pagina(ver.hoja(sesion))

    @ruta("/panel/respuestas", ["GET", "POST"], equipo=True)
    async def respuestas(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.respuestas(sesion, aviso_de(request)))
        id = str(form.get("id", "0"))
        try:
            if not sesion["dueno"]:
                raise Conflicto("Las respuestas las cambia solo el dueño.")
            if not (id.isascii() and id.isdecimal() and len(id) < 10):
                raise Conflicto("Actualizá la página e intentá otra vez.")
            if form.get("que") == "quitar":
                pedidos.quitar_respuesta(int(id))
                return ir("/panel/respuestas", "sin-respuesta")
            pedidos.guardar_respuesta(int(id), str(form.get("titulo", "")), str(form.get("texto", "")))
        except Conflicto as e:
            return pagina(ver.respuestas(sesion, ("error", str(e))), 409)
        return ir("/panel/respuestas", "respuesta")
