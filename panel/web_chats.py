"""Páginas de los chats de WhatsApp. Todas son del dueño: el equipo no entra aquí."""

from __future__ import annotations

import asyncio

from starlette.requests import Request
from starlette.responses import FileResponse

from .chats import Chats
from .datos import Conflicto, NoExiste
from .escucha import Escucha
from .vistas_chats import VistasChats
from .web import Sitio, ir, pagina

AVISOS = {
    "ya": ("bien", "Listo: ya no espera respuesta."), "descartado": ("bien", "Listo: no era un pedido."),
    "guardada": ("bien", "Idea guardada."), "descartada": ("bien", "Quitada. El agente no la vuelve a proponer."),
    "conectado": ("bien", "Conectado. Los mensajes nuevos empiezan a llegar."),
    "desconectado": ("bien", "Desconectado. Lo que ya estaba guardado sigue aquí."), "borrado": ("bien", "Borrado."),
}


def registrar(sitio: Sitio, chats: Chats, escucha: Escucha, ver: VistasChats) -> None:
    ruta = sitio.ruta

    def aviso_de(request: Request):
        return AVISOS.get(request.query_params.get("ok", ""))

    def numero(form, clave: str) -> int:
        v = str(form.get(clave, ""))
        if not v.isascii() or not v.isdecimal() or len(v) > 9:
            raise Conflicto("Actualizá la página e intentá otra vez.")
        return int(v)

    @ruta("/panel/chats", ["GET"])
    async def chats_lista(request, sesion):
        return pagina(ver.lista(sesion, request.query_params.get("q", "").strip()[:80], aviso_de(request)))

    @ruta("/panel/chats/{id:int}", ["GET", "POST"])
    async def chat(request: Request, sesion, form=None):
        id = request.path_params["id"]
        if form is None:
            return pagina(ver.chat(sesion, chats.chat(id), aviso_de(request)))
        if form.get("que") == "descartar":
            chats.cerrar_propuesta(numero(form, "propuesta"), "descartada")
            return ir("/panel/chats", "descartado")
        chats.ya_esta(id)
        return ir("/panel/chats", "ya")

    @ruta("/panel/chats/foto/{sha}", ["GET"])
    async def chat_foto(request, sesion):
        archivo = chats.ruta_foto(request.path_params["sha"], chica="m" in request.query_params)
        if not archivo.is_file():
            raise NoExiste("Esa foto ya no está.")
        return FileResponse(archivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @ruta("/panel/chats/aprendido", ["GET", "POST"])
    async def chats_aprendido(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.aprendido(sesion, aviso_de(request)))
        estado = str(form.get("estado", ""))
        chats.decidir_idea(numero(form, "idea"), estado)
        return ir("/panel/chats/aprendido", estado)

    @ruta("/panel/chats/conexion", ["GET", "POST"])
    async def chats_conexion(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.conexion(sesion, aviso_de(request)))
        que = form.get("que")
        try:
            if que == "conectar":
                await escucha.conectar(str(form.get("llave", "")))
                return ir("/panel/chats/conexion", "conectado")
            if que == "desconectar":
                await escucha.desconectar()
                return ir("/panel/chats/conexion", "desconectado")
            if que == "borrar" and form.get("seguro") == "1":
                await asyncio.to_thread(chats.borrar_todo)
                return ir("/panel/chats/conexion", "borrado")
            raise Conflicto("Esa acción no existe.")
        except Conflicto as e:
            return pagina(ver.conexion(sesion, ("error", str(e))), 409)
