"""Páginas de los chats de WhatsApp. Los atiende el equipo; la conexión, lo aprendido y bajar el historial son solo del dueño."""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
from pathlib import Path

from starlette.background import BackgroundTask
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

from . import agenda
from .chats import Chats
from .datos import Conflicto, NoExiste
from .escucha import Escucha
from .ia import IA
from .vistas_chats import VistasChats
from .waia import Falla
from .web import AL_LADO, Sitio, ir, pagina

MAX_ADJUNTO = 12 * 1024 * 1024
AVISOS = {
    "completo": ("bien", "Chat completado. Vuelve a salir si el cliente escribe."), "abierto": ("bien", "El chat volvió a la lista."), "descartado": ("bien", "Listo: no era un pedido."),
    "guardada": ("bien", "Idea guardada."), "descartada": ("bien", "Quitada. El agente no la vuelve a proponer."),
    "confirmada": ("bien", "Anotado."), "quitada": ("bien", "Quitado. El agente no lo vuelve a anotar."),
    "propone": ("bien", "Listo: desde ahora también propone pedidos e ideas."), "aprende": ("bien", "Listo: vuelve a solo aprender."),
    "conectado": ("bien", "Conectado. Los mensajes nuevos empiezan a llegar."),
    "desconectado": ("bien", "Desconectado. Lo que ya estaba guardado sigue aquí."), "borrado": ("bien", "Borrado."),
}


def registrar(sitio: Sitio, chats: Chats, escucha: Escucha, ver: VistasChats, ia: IA) -> None:
    ruta = sitio.ruta

    def aviso_de(request: Request):
        return AVISOS.get(request.query_params.get("ok", ""))

    def cuantos(request: Request) -> int:
        """Cuántos chats de la lista: se piden de 60 en 60."""
        n = request.query_params.get("n", "")
        return int(n) if n.isascii() and n.isdecimal() and len(n) < 5 else 60

    def numero(form, clave: str) -> int:
        v = str(form.get(clave, ""))
        if not v.isascii() or not v.isdecimal() or len(v) > 9:
            raise Conflicto("Actualizá la página e intentá otra vez.")
        return int(v)

    @ruta("/panel/chats", ["GET"], equipo=True)
    async def chats_lista(request, sesion):
        return pagina(ver.lista(sesion, request.query_params.get("q", "").strip()[:80], aviso_de(request), str(request.query_params.get("ver", "")), cuantos(request)))

    @ruta("/panel/chats/{id:int}", ["GET", "POST"], equipo=True)
    async def chat(request: Request, sesion, form=None):
        id = request.path_params["id"]
        if form is None:
            v = request.query_params
            return pagina(ver.chat(sesion, chats.chat(id), aviso_de(request), v.get("q", "").strip()[:80], v.get("ver", "")))
        if form.get("que") == "descartar":
            chats.cerrar_propuesta(numero(form, "propuesta"), "descartada")
            return ir("/panel/chats", "descartado")
        if form.get("que") == "abrir":
            chats.completar(id, False)
            return ir(f"/panel/chats/{id}", "abierto")
        chats.completar(id)
        return ir("/panel/chats", "completo")

    @ruta("/panel/chats/lista", ["GET"], equipo=True)
    async def chats_al_dia(request, sesion):
        """La lista de la izquierda como está ahora, si cambió. La pide conversa.js."""
        v = request.query_params
        elegido = int(v["elegido"]) if v.get("elegido", "").isascii() and v.get("elegido", "").isdecimal() and len(v["elegido"]) < 10 else None
        html = str(ver.filas(v.get("ver", ""), elegido, n=cuantos(request)))
        huella = hashlib.sha256(html.encode()).hexdigest()[:16]
        return JSONResponse({"huella": huella} | ({} if v.get("h") == huella else {"html": html}))

    @ruta("/panel/chats/{id:int}/leer", ["POST"], equipo=True, maximo=10_000)
    async def chat_leer(request: Request, sesion, form):
        """Qué hay que hacer según la conversación. Lo pide trabajo.js; si ya se leyó y no hay nada nuevo, contesta lo guardado."""
        id = request.path_params["id"]
        c = chats.chat(id)
        t = chats.trabajo(c)
        try:
            if mirar := chats.por_mirar(t, c):  # una foto sin explicación también dice qué quiere
                async def ver_foto(mensaje, archivo):
                    try:
                        chats.guardar_que(mensaje, await ia.que_es(await asyncio.to_thread(archivo.read_bytes)))
                    except (Conflicto, OSError):
                        pass  # se sigue sin eso
                await asyncio.gather(*(ver_foto(*x) for x in mirar))
                c = chats.chat(id)
                t = chats.trabajo(c)
            if not (r := chats.leido(id, t["lineas"])):
                r = await ia.pedido("\n".join(t["lineas"]), True, chats.saludado(c))
                chats.guardar_leido(id, t["lineas"], r)
        except Conflicto as e:
            return JSONResponse({"error": str(e)}, 409)
        return JSONResponse({"pedido": r, "que": ver.que_son(c, t)})

    @ruta("/panel/chats/{id:int}/contestar", ["POST"], equipo=True, maximo=MAX_ADJUNTO + 100_000)
    async def chat_contestar(request: Request, sesion, form):
        """Lo que una persona escribió en la caja del chat. Si falla, el texto se queda en la caja: `repetir` dice si vale la misma clave."""
        archivo = form.get("archivo")
        datos, nombre = (await archivo.read(), archivo.filename or "") if getattr(archivo, "filename", None) else (b"", "")
        try:
            await escucha.contestar(request.path_params["id"], str(form.get("texto", "")).replace("\r\n", "\n"), str(form.get("llave", "")), datos, nombre)
        except (Conflicto, Falla) as e:
            return JSONResponse({"error": str(e), "repetir": isinstance(e, Falla) and not e.codigo}, 409)
        return JSONResponse({"ok": True})

    @ruta("/panel/chats/{id:int}/nuevos", ["GET"], equipo=True)
    async def chat_nuevos(request, sesion):
        """La conversación como está ahora, si cambió desde la que ya tiene la página."""
        c = chats.chat(request.path_params["id"])
        html = str(ver.burbujas(c))
        huella = hashlib.sha256(html.encode()).hexdigest()[:16]
        if request.query_params.get("h") == huella:
            return JSONResponse({"huella": huella})
        t = chats.trabajo(c)
        return JSONResponse({"huella": huella, "html": html, "dicho": t["dicho"], "fotos": [f"/panel/chats/foto/{s}" for s in t["fotos"]], "docs": [m["id"] for m in t["papeles"] if ver.es_pdf(m)], "espera": bool(c["mensajes"]) and not c["mensajes"][-1]["mio"], "del_cliente": sum(not m["mio"] for m in c["mensajes"])})

    @ruta("/panel/chats/documento/{id:int}", ["GET"], equipo=True)
    async def chat_documento(request, sesion):
        archivo, nombre = await escucha.papel(request.path_params["id"])
        with archivo.open("rb") as f:
            es_pdf = f.read(5) == b"%PDF-"
        # solo el PDF se abre en el navegador; lo demás se baja, para que nada de afuera corra dentro del panel
        return FileResponse(archivo, media_type="application/pdf" if es_pdf else "application/octet-stream", filename=nombre,
                            content_disposition_type="inline" if es_pdf else "attachment", headers={"Cache-Control": "private, max-age=3600"} | (AL_LADO if es_pdf else {}))

    @ruta("/panel/documento", ["GET"], equipo=True)
    async def documento(request, sesion):
        """Ver e imprimir PDF: los de un chat (?doc=…) o los que trae el navegador (#local=…)."""
        ids = [int(x) for x in request.query_params.getlist("doc")[:12] if x.isascii() and x.isdecimal() and len(x) < 10]
        al_lado = request.query_params.get("al-lado") == "1"
        return pagina(ver.visor(sesion, chats.nombres(ids) if ids else [], al_lado), al_lado=al_lado)

    @ruta("/panel/chats/foto/{sha}", ["GET"], equipo=True)
    async def chat_foto(request, sesion):
        archivo = chats.ruta_foto(request.path_params["sha"], chica="m" in request.query_params)
        if not archivo.is_file():
            raise NoExiste("Esa foto ya no está.")
        return FileResponse(archivo, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=3600"})

    @ruta("/panel/chats/aprendido", ["GET", "POST"])
    async def chats_aprendido(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.aprendido(sesion, aviso_de(request)))
        que, estado = form.get("que"), str(form.get("estado", ""))
        try:
            if que == "proponer":
                chats.empezar_a_proponer()
                return ir("/panel/chats/aprendido", "propone")
            if que == "aprender":
                chats.ajustar(propone=None)
                return ir("/panel/chats/aprendido", "aprende")
            if que == "costumbre":
                chats.decidir_costumbre(numero(form, "costumbre"), estado, str(form.get("texto", "")))
                return ir("/panel/chats/aprendido", estado)
        except Conflicto as e:
            return pagina(ver.aprendido(sesion, ("error", str(e))), 409)
        chats.decidir_idea(numero(form, "idea"), estado)
        return ir("/panel/chats/aprendido", estado)

    @ruta("/panel/chats/historial.zip", ["GET"])
    async def chats_historial(request, sesion):
        with tempfile.NamedTemporaryFile(dir=chats.fotos.parent, prefix="historial-", suffix=".zip", delete=False) as f:
            archivo = Path(f.name)
        borrar = BackgroundTask(archivo.unlink, missing_ok=True)
        try:
            await asyncio.to_thread(chats.exportar, archivo)
        except BaseException:
            archivo.unlink(missing_ok=True)
            raise
        return FileResponse(archivo, media_type="application/zip", filename="historial-whatsapp.zip", background=borrar,
                            headers={"Cache-Control": "no-store"})

    @ruta("/panel/chats/conexion", ["GET", "POST"])
    async def chats_conexion(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.conexion(sesion, aviso_de(request)))
        que = form.get("que")
        try:
            if que == "conectar":
                await escucha.conectar(str(form.get("llave", "")))
                return ir("/panel/chats/conexion", None if chats.ajuste("falla") or chats.ajuste("z_falla") else "conectado")
            if que == "agenda":
                archivo = form.get("archivo")
                if not getattr(archivo, "filename", None):
                    raise Conflicto("Elegí el archivo de contactos.")
                contactos = await asyncio.to_thread(agenda.leer, archivo.file)
                n = await asyncio.to_thread(chats.guardar_agenda, contactos)
                return pagina(ver.conexion(sesion, ("bien", f"Listo: leí {len(contactos)} números y {n} chats ya salen con su nombre.")))
            if que == "desconectar":
                await escucha.desconectar()
            if que == "desconectar_zernio":
                await escucha.desconectar_zernio()
            if que in ("desconectar", "desconectar_zernio"):
                return ir("/panel/chats/conexion", "desconectado")
            if que == "borrar" and form.get("seguro") == "1":
                await asyncio.to_thread(chats.borrar_todo)
                return ir("/panel/chats/conexion", "borrado")
            raise Conflicto("Esa acción no existe.")
        except Conflicto as e:
            return pagina(ver.conexion(sesion, ("error", str(e))), 409)
