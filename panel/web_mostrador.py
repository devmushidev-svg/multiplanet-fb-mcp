"""Páginas del mostrador: las usa el equipo, y el dueño también puede verlas."""

from __future__ import annotations

import asyncio
import json
import re

from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from .chats import Chats
from .datos import Conflicto
from .documentos import a_word
from .ia import MAX_FOTO, MAX_FOTOS, IA
from .paso import Paso
from .pedidos import Pedidos
from .vistas_mostrador import VistasMostrador
from .web import Sitio, ir, pagina
from .web_pedidos import AVISOS as DE_PEDIDOS

AVISOS = DE_PEDIDOS | {"respuesta": ("bien", "Respuesta guardada."), "sin-respuesta": ("bien", "Respuesta quitada."),
                       "ia": ("bien", "Conectada. Ya se pueden sacar figuras de las fotos."), "sin-ia": ("bien", "Desconectada."),
                       "google": ("bien", "Llave de Google guardada. Probala con una foto en Toppers."), "sin-google": ("bien", "Llave de Google quitada.")}


def registrar(sitio: Sitio, pedidos: Pedidos, ia: IA, chats: Chats | None = None, paso: Paso | None = None) -> None:
    ruta, ver = sitio.ruta, VistasMostrador(pedidos, sitio.vista)

    def aviso_de(request: Request):
        return AVISOS.get(request.query_params.get("ok", ""))

    def al_lado(request: Request) -> bool:
        return request.query_params.get("al-lado") == "1"

    def json_de(x) -> dict:
        try:
            d = json.loads(x) if isinstance(x, str) and len(x) < 2000 else {}
        except (ValueError, RecursionError):
            d = {}
        return d if isinstance(d, dict) else {}

    @ruta("/panel/mostrador", ["GET"], equipo=True)
    async def mostrador(request, sesion):
        return pagina(ver.ver.lista(sesion, aviso=aviso_de(request), seccion="mostrador"))

    @ruta("/panel/trabajo", ["GET"], equipo=True)
    async def trabajo(request, sesion):
        return pagina(ver.trabajo(sesion, ia.lista()))

    @ruta("/panel/hoja", ["GET"], equipo=True)
    async def hoja(request, sesion):
        return pagina(ver.hoja(sesion, al_lado(request)), al_lado=al_lado(request))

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

    @ruta("/panel/topper", ["GET"], equipo=True)
    async def topper(request, sesion):
        return pagina(ver.topper(sesion, ia.lista(), ia.quedan(), ia.busca(), al_lado(request)), fotos_de_afuera=ia.busca(), al_lado=al_lado(request))

    @ruta("/panel/texto", ["GET", "POST"], equipo=True, maximo=12 * 1024 * 1024)
    async def texto(request: Request, sesion, form=None):
        if form is None:
            m = request.query_params.get("mensaje", "")
            previo = chats.contenido(int(m)) if chats and m.isascii() and m.isdecimal() and len(m) < 10 else ""
            return pagina(ver.texto(sesion, ia.lista(), previo, al_lado=al_lado(request)), al_lado=al_lado(request))
        # las hojas sumadas (cédula, título, fotos) vienen como archivos; `hojas` dice cuáles van juntas y de qué ancho
        escrito, imagenes = str(form.get("texto", "")), [await a.read() for a in form.getlist("imagen")[:40] if hasattr(a, "read")]
        try:
            hojas = [[(imagenes[int(n)], float(ancho)) for n, ancho in h] for h in json.loads(str(form.get("hojas") or "[]"))][:40]
            retrato = imagenes[int(form["retrato"])] if form.get("retrato") else None
            if not escrito.strip() and not hojas:
                raise Conflicto("Todavía no hay nada escrito.")
            word = await asyncio.to_thread(a_word, escrito, json_de(form.get("estilo")), hojas, retrato)
        except Conflicto as e:
            return pagina(ver.texto(sesion, ia.lista(), "", ("error", str(e)), al_lado(request)), 409, al_lado=al_lado(request))
        except (ValueError, TypeError, IndexError, KeyError, OSError):
            return pagina(ver.texto(sesion, ia.lista(), escrito, ("error", "Una de las fotos no se pudo poner en el Word."), al_lado(request)), 409, al_lado=al_lado(request))
        return Response(word, media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        headers={"Content-Disposition": 'attachment; filename="documento.docx"'})

    @ruta("/panel/ia/hacer", ["POST"], equipo=True, maximo=2 * MAX_FOTO + 100_000)
    async def ia_hacer(request: Request, sesion, form):
        """Lo que piden topper.js, texto.js y pedido.js. Contesta datos, no una página."""
        que, fotos = form.get("que"), [await a.read() for a in form.getlist("foto")[:MAX_FOTOS] if hasattr(a, "read")]
        foto = fotos[0] if fotos else b""
        try:
            if que == "leer":
                r = {"lee": await ia.leer(foto)}
            elif que == "separar":
                r = {"imagen": await ia.separar(foto, str(form.get("cual", "")))}
            elif que == "parecidas":
                r = await ia.parecidas(foto)
            elif que == "enlace":  # para buscarla con Google Lens
                if not paso or not paso.enlace.startswith("https://"):
                    raise Conflicto("Eso solo funciona en el panel de verdad, no en una prueba.")
                r = {"url": await asyncio.to_thread(paso.poner, ia._foto(foto), "jpg")}
            elif que == "pedido":
                r = {"pedido": await ia.pedido(str(form.get("texto", "")))}
            elif que == "transcribir":
                r = {"texto": re.sub(r" ?~~.+?~~", "", await ia.transcribir(foto))}
            elif que == "que_es":
                r = {"que": await ia.que_es(foto)}
            elif que == "escanear":
                r = {"imagen": await ia.escanear(foto, form.get("tarjeta") == "1")}
            elif que == "documento":
                r = await ia.documento(fotos, str(form.get("dicho", "")))
            elif que == "cambiar":
                r = await ia.cambiar(str(form.get("texto", "")), json_de(form.get("estilo")), str(form.get("orden", "")))
            elif que == "crear":
                r = {"imagen": await ia.crear(str(form.get("texto", "")))}
            else:
                raise Conflicto("Eso no se puede pedir.")
        except Conflicto as e:
            return JSONResponse({"error": str(e)}, 409)
        return JSONResponse(r | {"quedan": ia.quedan()})

    @ruta("/panel/ia", ["GET", "POST"])
    async def ia_conexion(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.ia(sesion, ia.lista(), ia.quedan(), ia.busca(), aviso_de(request)))
        try:
            if form.get("que") == "desconectar":
                ia.desconectar()
                return ir("/panel/ia", "sin-ia")
            if form.get("que") in ("google", "sin-google"):
                await ia.conectar_google(str(form.get("llave", ""))) if form.get("que") == "google" else pedidos.ajustar(vision_llave="")
                return ir("/panel/ia", form.get("que"))
            await ia.conectar(str(form.get("cuenta", "")), str(form.get("llave", "")))
        except Conflicto as e:
            return pagina(ver.ia(sesion, ia.lista(), ia.quedan(), ia.busca(), ("error", str(e))), 409)
        return ir("/panel/ia", "ia")
