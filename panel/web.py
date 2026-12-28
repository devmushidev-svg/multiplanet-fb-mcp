"""La base de las páginas: sesión, permisos, formularios y archivos. Las pantallas se registran con `Sitio.ruta`."""

from __future__ import annotations

import asyncio
import hmac
import logging
import secrets
from collections.abc import Awaitable, Callable
from urllib.parse import urlsplit

from mcp.server.fastmcp import FastMCP
from starlette.requests import Request
from starlette.responses import HTMLResponse, RedirectResponse, Response

from . import archivos, marco
from .acceso import DURACION, DURACION_EQUIPO, Acceso, Bloqueado
from .datos import Conflicto, NoExiste

MAX_CUERPO = 60 * 1024 * 1024
CABECERAS = {
    "Content-Security-Policy": "default-src 'none'; img-src 'self' data: blob:; media-src 'self'; style-src 'self'; "
                               "font-src 'self'; script-src 'self'; connect-src 'self'; frame-src 'self'; form-action 'self'; frame-ancestors 'none'; "
                               "base-uri 'none'",
    "X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
    "Referrer-Policy": "same-origin", "Cache-Control": "no-store",
}
_log = logging.getLogger("fbmcp.panel")


class Prohibido(Exception):
    pass


# para lo que el panel abre al lado de un chat: solo se deja meter en una página del mismo panel
AL_LADO = {"Content-Security-Policy": CABECERAS["Content-Security-Policy"].replace("frame-ancestors 'none'", "frame-ancestors 'self'"), "X-Frame-Options": "SAMEORIGIN"}


def pagina(contenido: str, codigo: int = 200, fotos_de_afuera: bool = False, al_lado: bool = False) -> HTMLResponse:
    """`fotos_de_afuera`: deja mostrar imágenes de otros sitios, solo en esa página. `al_lado`: se abre dentro de otra del panel."""
    mas = dict(AL_LADO) if al_lado else {}
    if fotos_de_afuera:
        mas["Content-Security-Policy"] = (AL_LADO if al_lado else CABECERAS)["Content-Security-Policy"].replace("blob:;", "blob: https:;")
    return HTMLResponse(contenido, codigo, mas or None)


def ir(ruta: str, ok: str | None = None) -> RedirectResponse:
    return RedirectResponse(f"{ruta}{'&' if '?' in ruta else '?'}ok={ok}" if ok else ruta, 303)


async def subir(archivos, guardar: Callable[[bytes], str]) -> list[str]:
    return [await asyncio.to_thread(guardar, await f.read()) for f in archivos if getattr(f, "filename", None)]


class Sitio:
    def __init__(self, mcp: FastMCP, acceso: Acceso, vista: marco.Marco, cookie_segura: bool = True,
                 enlace: str = ""):
        self.mcp, self.acceso, self.vista, self.segura = mcp, acceso, vista, cookie_segura
        self.propio = urlsplit(enlace).netloc
        # El prefijo __Host- obliga al navegador a exigir HTTPS y a no compartirla con otros dominios.
        prefijo = "__Host-" if cookie_segura else ""
        self.cookie, self.cookie_previa = f"{prefijo}panel", f"{prefijo}panel_entrada"
        self._entrada()

    def _poner_cookie(self, r: Response, nombre: str, valor: str, segundos: int) -> None:
        r.set_cookie(nombre, valor, max_age=segundos, path="/", secure=self.segura, httponly=True, samesite="lax")

    def _quitar_cookie(self, r: Response, nombre: str) -> None:
        r.delete_cookie(nombre, path="/", secure=self.segura, httponly=True, samesite="lax")

    def _mismo_origen(self, request: Request) -> None:
        origen = request.headers.get("origin")
        # Algunos proxies cambian Host: también vale el dominio con el que se configuró el servidor.
        if origen is not None and urlsplit(origen).netloc not in filter(None, (request.headers.get("host"), self.propio)):
            raise Prohibido
        if request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            raise Prohibido

    @staticmethod
    async def leer_form(request: Request, maximo: int = MAX_CUERPO):
        largo = request.headers.get("content-length", "")
        if not largo.isascii() or not largo.isdecimal() or int(largo) > maximo:
            raise Conflicto(f"Lo que mandaste pesa demasiado (máximo {maximo // 1024 ** 2 or 1} MB en total).")
        return await request.form(max_files=20, max_fields=300, max_part_size=1024 * 1024)

    def ruta(self, camino: str, metodos: list[str], publica: bool = False, equipo: bool = False, maximo: int = MAX_CUERPO):
        """Registra una página. Por defecto es solo para el dueño; `equipo=True` la abre a quien tenga cuenta.
        En POST exige además origen propio y token CSRF."""
        def decorador(fn: Callable[..., Awaitable[Response]]):
            async def atender(request: Request) -> Response:
                try:
                    r = await self._atender(fn, request, publica, equipo, maximo)
                except Prohibido:
                    r = pagina(marco.mensaje("No se pudo", "La página venció. Volvé a abrirla e intentá otra vez."), 403)
                except NoExiste as e:
                    r = pagina(marco.mensaje("No está", str(e)), 404)
                except Conflicto as e:
                    r = pagina(marco.mensaje("No se pudo", str(e)), 409)
                for k, v in CABECERAS.items():
                    r.headers.setdefault(k, v)
                return r
            self.mcp.custom_route(camino, methods=metodos, name=f"panel_{fn.__name__}", include_in_schema=False)(atender)
            return fn
        return decorador

    async def _atender(self, fn, request: Request, publica: bool, equipo: bool, maximo: int) -> Response:
        if request.method == "POST":
            self._mismo_origen(request)
        if publica:
            return await fn(request)
        sesion = self.acceso.sesion(request.cookies.get(self.cookie))
        if not sesion:
            return ir("/panel/entrar")
        if not (sesion["dueno"] or equipo):
            return ir(self.vista.inicio(sesion)) if request.method == "GET" else pagina(
                marco.mensaje("Eso lo hace el dueño", "Tu usuario solo puede trabajar con pedidos."), 403)
        if request.method != "POST":
            return await fn(request, sesion)
        form = await self.leer_form(request, maximo)
        try:
            if not hmac.compare_digest(str(form.get("csrf", "")).encode(), sesion["csrf"].encode()):
                raise Prohibido
            return await fn(request, sesion, form)
        finally:
            await form.close()

    # -- entrar, salir y archivos fijos ----------------------------------------------------

    def _pantalla_entrar(self, error: str = "", codigo: int = 200) -> Response:
        token = secrets.token_urlsafe(24)
        r = pagina(marco.entrar(token, error), codigo)
        self._poner_cookie(r, self.cookie_previa, token, 3600)
        return r

    def _entrada(self) -> None:
        @self.ruta("/panel/entrar", ["GET", "POST"], publica=True)
        async def entrar(request: Request) -> Response:
            if request.method == "GET":
                sesion = self.acceso.sesion(request.cookies.get(self.cookie))
                return ir(self.vista.inicio(sesion)) if sesion else self._pantalla_entrar()
            form = await self.leer_form(request, 10_000)
            previa = request.cookies.get(self.cookie_previa, "")
            if not previa or not hmac.compare_digest(str(form.get("csrf", "")).encode(), previa.encode()):
                return self._pantalla_entrar("La página venció. Intentá otra vez.", 403)
            ip = request.client.host if request.client else ""
            try:
                token = await self.acceso.entrar(str(form.get("usuario", "")), str(form.get("clave", "")), ip)
            except Bloqueado:
                _log.warning("panel: demasiados intentos de entrada")
                return self._pantalla_entrar("Demasiados intentos. Esperá 15 minutos.", 429)
            if not token:
                return self._pantalla_entrar("Usuario o contraseña incorrectos.", 401)
            r = ir(self.vista.inicio(self.acceso.sesion(token)))
            self._poner_cookie(r, self.cookie, token, int(DURACION.total_seconds()))
            self._quitar_cookie(r, self.cookie_previa)
            return r

        @self.ruta("/panel/turno/{secreto}", ["GET", "POST"], publica=True)
        async def turno(request: Request) -> Response:
            """El enlace del equipo: siempre el mismo. Se toca el nombre y listo."""
            secreto = request.path_params["secreto"][:80]
            if not self.acceso.enlace_ok(secreto):
                raise NoExiste("Ese enlace ya no sirve. Pedile el nuevo al dueño.")
            if request.method == "POST":
                form = await self.leer_form(request, 10_000)
                if token := self.acceso.entrar_por_enlace(secreto, str(form.get("nombre", ""))):
                    r = ir(self.vista.inicio(self.acceso.sesion(token)))
                    self._poner_cookie(r, self.cookie, token, int(DURACION_EQUIPO.total_seconds()))
                    return r
            return pagina(marco.quien_sos([u["nombre"] for u in self.acceso.base.equipo() if u["activo"]], secreto))

        @self.ruta("/panel/salir", ["POST"], equipo=True)
        async def salir(request: Request, sesion, form) -> Response:
            self.acceso.salir(request.cookies[self.cookie])
            r = ir("/panel/entrar")
            self._quitar_cookie(r, self.cookie)
            return r

        @self.ruta("/panel/estatico/{nombre}", ["GET"], publica=True)
        async def estatico(request):
            gz = "gzip" in request.headers.get("accept-encoding", "")
            if not (archivo := archivos.abrir(request.path_params["nombre"], gz)):
                raise NoExiste("Ese archivo no existe.")
            contenido, tipo, comprimido = archivo
            return Response(contenido, media_type=tipo, headers={
                "Cache-Control": "public, max-age=31536000, immutable" if "v" in request.query_params else "no-cache",
                "Vary": "Accept-Encoding", **({"Content-Encoding": "gzip"} if comprimido else {})})
