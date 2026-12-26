"""Rutas web del panel. Es el ÚNICO lugar desde donde se aprueba, y siempre con una sesión de persona."""

from __future__ import annotations

import asyncio
import hmac
import logging
import re
import secrets
from collections.abc import Awaitable, Callable
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import FileResponse, HTMLResponse, RedirectResponse, Response

from . import vistas
from .acceso import DURACION, Acceso, Bloqueado
from .cola import Cola
from .datos import ESTADOS, Almacen, Conflicto, NoExiste
from .precios import a_centavos
from .publicador import Publicador

ESTATICOS = Path(__file__).parent / "estaticos"
MAX_CUERPO = 60 * 1024 * 1024
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
                               "form-action 'self'; frame-ancestors 'none'; base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin", "Cache-Control": "no-store",
}
AVISOS = {
    "aprobado": ("bien", "Aprobado."), "ya": ("ojo", "Ya estaba aprobado: no se hizo dos veces."),
    "corregido": ("bien", "Guardado. Quedó por aprobar."), "rechazado": ("bien", "Rechazado. No se va a publicar."),
    "reintento": ("bien", "Listo: revisalo y aprobalo de nuevo."), "aclarado": ("bien", "Anotado."),
    "producto": ("bien", "Producto guardado."),
    "encendido": ("bien", "Encendido. Las tareas se crean solas cada día."),
    "apagado": ("bien", "Apagado. No se crean tareas nuevas."),
    "creadas": ("bien", "Listo: el investigador ya tiene su tarea."), "ya-creadas": ("ojo", "Las de hoy ya existen."),
    "quitada": ("bien", "Listo: ese agente ya no puede entrar."), "otra": ("bien", "Vuelve a estar lista."),
}
_log = logging.getLogger("fbmcp.panel")


class Prohibido(Exception):
    pass


def registrar(mcp: FastMCP, almacen: Almacen, acceso: Acceso, publicador: Publicador, cola: Cola,
              parse_fecha: Callable[[str], datetime], enlace: str, cookie_segura: bool = True) -> None:
    ver = vistas.Vistas(almacen, cola)
    # El prefijo __Host- obliga al navegador a exigir HTTPS y a no compartirla con otros dominios.
    prefijo = "__Host-" if cookie_segura else ""
    cookie_sesion, cookie_previa = f"{prefijo}panel", f"{prefijo}panel_entrada"

    def poner_cookie(r: Response, nombre: str, valor: str, segundos: int) -> None:
        r.set_cookie(nombre, valor, max_age=segundos, path="/", secure=cookie_segura, httponly=True, samesite="lax")

    def pagina(contenido: str, codigo: int = 200) -> HTMLResponse:
        return HTMLResponse(contenido, codigo)

    def ir(ruta: str, ok: str | None = None) -> RedirectResponse:
        return RedirectResponse(f"{ruta}?ok={ok}" if ok else ruta, 303)

    def mismo_origen(request: Request) -> None:
        origen = request.headers.get("origin")
        if origen is not None and urlsplit(origen).netloc != request.headers.get("host"):
            raise Prohibido
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            raise Prohibido

    async def leer_form(request: Request, maximo: int = MAX_CUERPO):
        largo = request.headers.get("content-length", "")
        if not largo.isascii() or not largo.isdecimal() or int(largo) > maximo:
            raise Conflicto("Lo que mandaste pesa demasiado (máximo 60 MB en total).")
        return await request.form(max_files=20, max_fields=300, max_part_size=1024 * 1024)

    def aviso_de(request: Request):
        return AVISOS.get(request.query_params.get("ok", ""))

    def ruta(camino: str, metodos: list[str], publica: bool = False):
        """Registra una página: exige sesión, y en POST también origen propio y token CSRF."""
        def decorador(fn: Callable[..., Awaitable[Response]]):
            async def atender(request: Request) -> Response:
                try:
                    if request.method == "POST":
                        mismo_origen(request)
                    if publica:
                        r = await fn(request)
                    else:
                        sesion = acceso.sesion(request.cookies.get(cookie_sesion))
                        if not sesion:
                            r = ir("/panel/entrar")
                        elif request.method == "POST":
                            form = await leer_form(request)
                            try:
                                if not hmac.compare_digest(str(form.get("csrf", "")).encode(), sesion["csrf"].encode()):
                                    raise Prohibido
                                r = await fn(request, sesion, form)
                            finally:
                                await form.close()
                        else:
                            r = await fn(request, sesion)
                except Prohibido:
                    r = pagina(vistas.mensaje("No se pudo", "La página venció. Volvé a abrirla e intentá otra vez."), 403)
                except NoExiste as e:
                    r = pagina(vistas.mensaje("No está", str(e)), 404)
                except Conflicto as e:
                    r = pagina(vistas.mensaje("No se pudo", str(e)), 409)
                for k, v in CABECERAS.items():
                    r.headers.setdefault(k, v)
                return r
            mcp.custom_route(camino, methods=metodos, name=f"panel_{fn.__name__}", include_in_schema=False)(atender)
            return fn
        return decorador

    # -- entrar y salir --------------------------------------------------------------------

    def pantalla_entrar(error: str = "", codigo: int = 200) -> Response:
        token = secrets.token_urlsafe(24)
        r = pagina(vistas.entrar(token, almacen.simulado, error), codigo)
        poner_cookie(r, cookie_previa, token, 3600)
        return r

    @ruta("/panel/entrar", ["GET", "POST"], publica=True)
    async def entrar(request: Request) -> Response:
        if request.method == "GET":
            if acceso.sesion(request.cookies.get(cookie_sesion)):
                return ir("/panel")
            return pantalla_entrar()
        form = await leer_form(request, 10_000)
        previa = request.cookies.get(cookie_previa, "")
        if not previa or not hmac.compare_digest(str(form.get("csrf", "")).encode(), previa.encode()):
            return pantalla_entrar("La página venció. Intentá otra vez.", 403)
        ip = request.client.host if request.client else ""
        try:
            token = await acceso.entrar(str(form.get("usuario", "")), str(form.get("clave", "")), ip)
        except Bloqueado:
            _log.warning("panel: demasiados intentos de entrada")
            return pantalla_entrar("Demasiados intentos. Esperá 15 minutos.", 429)
        if not token:
            return pantalla_entrar("Usuario o contraseña incorrectos.", 401)
        r = ir("/panel")
        poner_cookie(r, cookie_sesion, token, int(DURACION.total_seconds()))
        r.delete_cookie(cookie_previa, path="/", secure=cookie_segura, httponly=True, samesite="lax")
        return r

    @ruta("/panel/salir", ["POST"])
    async def salir(request: Request, sesion, form) -> Response:
        acceso.salir(request.cookies[cookie_sesion])
        r = ir("/panel/entrar")
        r.delete_cookie(cookie_sesion, path="/", secure=cookie_segura, httponly=True, samesite="lax")
        return r

    # -- vistas ----------------------------------------------------------------------------

    @ruta("/panel", ["GET"])
    async def hoy(request, sesion):
        return pagina(ver.hoy(sesion, aviso_de(request)))

    @ruta("/panel/borradores", ["GET"])
    async def borradores(request, sesion):
        estado = request.query_params.get("estado")
        return pagina(ver.borradores(sesion, estado if estado in ESTADOS else None))

    @ruta("/panel/calendario", ["GET"])
    async def calendario(request, sesion):
        m = re.fullmatch(r"(20\d\d)-(0[1-9]|1[0-2])", request.query_params.get("mes", ""))
        ahora = almacen.reloj().astimezone(almacen.tz)
        return pagina(ver.calendario(sesion, *(map(int, m.groups()) if m else (ahora.year, ahora.month))))

    @ruta("/panel/resultados", ["GET"])
    async def resultados(request, sesion):
        return pagina(ver.resultados(sesion))

    @ruta("/panel/actividad", ["GET"])
    async def actividad(request, sesion):
        return pagina(ver.actividad(sesion, request.query_params.get("quien")))

    # -- un borrador -----------------------------------------------------------------------

    def version_de(form) -> int:
        v = str(form.get("version", ""))
        if not re.fullmatch(r"\d{1,9}", v):
            raise Conflicto("Falta la versión que viste. Actualizá la página.")
        return int(v)

    def accion(nombre: str):
        """Botones de un borrador. Si algo cambió mientras tanto, muestra el estado actual y el motivo."""
        def decorador(fn):
            async def atender(request: Request, sesion, form):
                id = request.path_params["id"]
                try:
                    ok = fn(id, version_de(form), sesion["usuario"], form)
                except NoExiste:
                    raise
                except Conflicto as e:
                    return pagina(ver.detalle(sesion, almacen.borrador(id), ("error", str(e))), 409)
                publicador.despertar()
                return ir(f"/panel/borradores/{id}", ok)
            atender.__name__ = nombre
            return ruta(f"/panel/borradores/{{id:int}}/{nombre}", ["POST"])(atender)
        return decorador

    @ruta("/panel/borradores/{id:int}", ["GET"])
    async def detalle(request, sesion):
        return pagina(ver.detalle(sesion, almacen.borrador(request.path_params["id"]), aviso_de(request)))

    @accion("aprobar")
    def _(id, version, usuario, form):
        return almacen.aprobar(id, version, usuario)

    @accion("rechazar")
    def _(id, version, usuario, form):
        almacen.rechazar(id, version, usuario, str(form.get("motivo", "")))
        return "rechazado"

    @accion("reintentar")
    def _(id, version, usuario, form):
        almacen.reintentar(id, version, usuario)
        return "reintento"

    @accion("aclarar")
    def _(id, version, usuario, form):
        if form.get("salio") not in ("si", "no"):
            raise Conflicto("Decí si salió o no.")
        almacen.aclarar(id, version, usuario, form["salio"] == "si")
        return "aclarado"

    async def subir(archivos) -> list[str]:
        shas = []
        for f in archivos:
            if getattr(f, "filename", None):
                datos = await f.read()
                shas.append(await asyncio.to_thread(almacen.guardar_foto, datos))
        return shas

    @ruta("/panel/borradores/{id:int}/corregir", ["GET", "POST"])
    async def corregir(request: Request, sesion, form=None):
        id = request.path_params["id"]
        b = almacen.borrador(id)
        if form is None:
            return pagina(ver.corregir(sesion, b))
        texto, pag = str(form.get("texto", "")), str(form.get("pagina", ""))
        fecha = str(form.get("fecha", ""))
        try:
            version = version_de(form)
            productos = [int(p) for p in form.getlist("productos") if re.fullmatch(r"\d{1,9}", str(p))]
            conservar = [s for s in map(str, form.getlist("fotos")) if s in b["fotos"]]
            programado = None
            if fecha:
                try:
                    programado = parse_fecha(fecha)
                except (ValueError, OverflowError):
                    raise Conflicto("La fecha no se entiende.") from None
                if programado <= almacen.reloj():
                    raise Conflicto("Esa fecha ya pasó. Dejala vacía para que salga al aprobar.")
            almacen.corregir(id, version, sesion["usuario"], texto, pag,
                             conservar + await subir(form.getlist("nuevas")), productos, programado)
        except Conflicto as e:
            # Devuelve lo que la persona escribió, para no perderlo.
            b["texto"] = texto
            return pagina(ver.corregir(sesion, b, ("error", str(e))), 409)
        return ir(f"/panel/borradores/{id}", "corregido")

    # -- productos -------------------------------------------------------------------------

    @ruta("/panel/productos", ["GET", "POST"])
    async def productos(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.productos(sesion, aviso_de(request)))
        try:
            await guardar_producto(form, sesion, None)
        except Conflicto as e:
            return pagina(ver.productos(sesion, ("error", str(e))), 409)
        return ir("/panel/productos", "producto")

    @ruta("/panel/productos/{id:int}", ["GET", "POST"])
    async def producto(request: Request, sesion, form=None):
        p = almacen.producto(request.path_params["id"])
        if form is None:
            return pagina(ver.producto(sesion, p))
        try:
            await guardar_producto(form, sesion, p["id"])
        except Conflicto as e:
            return pagina(ver.producto(sesion, p, ("error", str(e))), 409)
        return ir("/panel/productos", "producto")

    async def guardar_producto(form, sesion, id: int | None) -> None:
        precio = re.sub(r"^(?:l|lps?)\.?\s*", "", str(form.get("precio", "")).strip(), flags=re.I)
        if not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{1,8}(?:\.\d{1,2})?", precio):
            raise Conflicto("El precio no se entiende. Escribilo así: 1250.00")
        fechas = []
        for campo in ("desde", "hasta"):
            valor = str(form.get(campo, "")).strip()
            try:
                fechas.append(date.fromisoformat(valor).isoformat() if valor else None)
            except ValueError:
                raise Conflicto("La fecha de vigencia no se entiende.") from None
        foto = await subir([form.get("foto")])
        almacen.guardar_producto(str(form.get("nombre", "")), a_centavos(precio), foto[0] if foto else None, *fechas,
                                 activo=id is None or form.get("activo") == "1", id=id, usuario=sesion["usuario"])

    # -- agentes ---------------------------------------------------------------------------

    @ruta("/panel/agentes", ["GET", "POST"])
    async def agentes(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.agentes(sesion, aviso_de(request)))
        que, rol, usuario = str(form.get("que", "")), str(form.get("rol", "")), sesion["usuario"]
        try:
            if que == "direccion":  # se muestra una sola vez: en la base queda solo la huella
                codigo = cola.nueva_direccion(rol, usuario)
                return pagina(ver.agentes(sesion, nueva=(rol, f"{enlace}/agente/{codigo}")))
            if que == "quitar":
                cola.quitar_direccion(rol, usuario)
                return ir("/panel/agentes", "quitada")
            if que in ("encender", "apagar"):
                cola.encender(que == "encender", usuario)
                return ir("/panel/agentes", "encendido" if que == "encender" else "apagado")
            if que == "crear":
                return ir("/panel/agentes", "creadas" if cola.crear_hoy(usuario) else "ya-creadas")
            if que == "reintentar" and re.fullmatch(r"\d{1,9}", str(form.get("tarea", ""))):
                cola.reintentar(int(form["tarea"]), usuario)
                return ir("/panel/agentes", "otra")
            raise Conflicto("Esa acción no existe.")
        except Conflicto as e:
            return pagina(ver.agentes(sesion, ("error", str(e))), 409)

    # -- archivos --------------------------------------------------------------------------

    @ruta("/panel/foto/{sha}", ["GET"])
    async def foto(request, sesion):
        archivo = almacen.ruta_foto(request.path_params["sha"], chica="m" in request.query_params)
        if not archivo.is_file():
            raise NoExiste("Esa foto no existe.")
        return FileResponse(archivo, media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @ruta("/panel/estatico/{nombre}", ["GET"], publica=True)
    async def estatico(request):
        tipo = {"panel.css": "text/css", "panel.js": "text/javascript"}.get(request.path_params["nombre"])
        if not tipo:
            raise NoExiste("Ese archivo no existe.")
        return FileResponse(ESTATICOS / request.path_params["nombre"], media_type=tipo,
                            headers={"Cache-Control": "no-cache"})
