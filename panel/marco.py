"""Lo que comparten todas las pantallas: documento, navegación, íconos y piezas chicas."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

from .datos import MESES, desde_iso, hora_12
from .html import Html, h

DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
_TRAZOS = {
    "hoy": '<path d="M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5h-5v5H5a1 1 0 0 1-1-1z"/>',
    "pedidos": '<path d="M6 4h12v16l-3-2-3 2-3-2-3 2z"/><path d="M9 9h6M9 13h6"/>',
    "publicaciones": '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="m4 16 4.5-4.5 4 4 2.5-2.5 5 5"/>'
                     '<circle cx="15" cy="9" r="1.5"/>',
    "calendario": '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3v4M15.5 3v4"/>',
    "resultados": '<path d="M5 20V12M12 20V5M19 20v-5"/>',
    "calcular": '<rect x="5" y="3.5" width="14" height="17" rx="2"/><path d="M8.5 7.5h7M8.5 12h.01M12 12h.01'
                'M15.5 12h.01M8.5 16h.01M12 16h.01M15.5 16h.01"/>',
    "ajustes": '<path d="M4 7h9M17 7h3M4 17h3M11 17h9"/><circle cx="15" cy="7" r="2"/><circle cx="9" cy="17" r="2"/>',
    "buscar": '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>',
    "mas": '<path d="M12 5v14M5 12h14"/>',
    "atras": '<path d="m14 6-6 6 6 6"/>',
    "sigue": '<path d="m10 6 6 6-6 6"/>',
    "bien": '<path d="m5 13 4.5 4.5L19 7"/>',
    "ojo": '<path d="M12 4 2.5 20h19zM12 10v4M12 17h.01"/>',
    "mal": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5M12 16h.01"/>',
    "salir": '<path d="M14 4H6v16h8M10 12h11M17.5 8.5 21 12l-3.5 3.5"/>',
    "gente": '<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-4 2.5-6 6-6s6 2 6 6M16 5a3.5 3.5 0 0 1 0 6.5M18 14.5'
             'c2 .7 3 2.5 3 5.5"/>',
    "agentes": '<rect x="5" y="8" width="14" height="11" rx="2"/><path d="M12 8V4M9 13h.01M15 13h.01M2.5 12v3M21.5 12v3"/>',
    "actividad": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
    "productos": '<path d="M4 4h8l8 8-8 8-8-8z"/><path d="M8.5 8.5h.01"/>',
    # tipos de pedido
    "impresion": '<path d="M7 8V4h10v4M7 17H4V9h16v8h-3M7 14h10v6H7z"/>',
    "documento": '<path d="M6 3.5h8l4 4V20H6zM14 3.5V8h4M9 12h6M9 16h6"/>',
    "topper": '<path d="M5 13h14v7H5zM5 16.5c2 1.5 3-1 5 0s3 1.5 4.5 0 2.5-1 4.5 0M12 13V8M8 3.5h8V8H8z"/>',
    "papeleria": '<rect x="3.5" y="6" width="17" height="12" rx="1.5"/><path d="m4 7 8 6 8-6"/>',
    "detalle": '<path d="M4 9h16v4H4zM5.5 13h13v7h-13zM12 9v11M12 9c-5 0-5-5-2.5-5S12 9 12 9s0-5 2.5-5S17 9 12 9"/>',
    "globos": '<path d="M12 15c3 0 5-3 5-6a5 5 0 0 0-10 0c0 3 2 6 5 6zM12 15v2c0 2-2 2-2 4M12 7a2 2 0 0 1 2 2"/>',
    "flores": '<circle cx="12" cy="8" r="2"/><path d="M12 6c-1-4 4-4 2 .5 4-1 4 4 0 3 1 4-4 4-3.5.5-4 1-4-4 0-3-2-4 2.5-4.5'
              ' 1.5-1M12 13v8M12 19c0-3 2-4 5-4 0 3-2 4-5 4z"/>',
    "otro": '<circle cx="6" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="18" cy="12" r="1"/>',
}


def icono(nombre: str) -> Html:
    return Html(f'<svg class="i" viewBox="0 0 24 24" aria-hidden="true">{_TRAZOS[nombre]}</svg>')


def documento(titulo: str, cuerpo, refrescar: bool = False, clase: str | None = None) -> Html:
    return Html("<!doctype html>" + h(
        "html",
        h("head", h("meta", charset="utf-8"),
          h("meta", name="viewport", content="width=device-width,initial-scale=1,viewport-fit=cover"),
          h("meta", name="robots", content="noindex"), h("meta", name="theme-color", content="#8f1550"),
          refrescar and h("meta", http_equiv="refresh", content="5"),
          h("title", f"{titulo} · Multiplanet"),
          h("link", rel="icon", href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 8 8'%3E"
                                     "%3Crect width='8' height='8' rx='2' fill='%238f1550'/%3E%3Ccircle cx='4' cy='4' r='2' "
                                     "fill='white'/%3E%3C/svg%3E"),
          h("link", rel="preload", href="/panel/estatico/bricolage.woff2", as_="font", type="font/woff2", crossorigin=True),
          h("link", rel="stylesheet", href="/panel/estatico/panel.css"),
          h("script", src="/panel/estatico/panel.js", defer=True)),
        h("body", cuerpo, class_=clase), lang="es"))


def csrf(sesion: dict) -> Html:
    return h("input", type="hidden", name="csrf", value=sesion["csrf"])


def oculto(**campos) -> list[Html]:
    return [h("input", type="hidden", name=k, value=v) for k, v in campos.items()]


def nota(clase: str, *texto, **attrs) -> Html:
    return h("div", icono({"bien": "bien", "ojo": "ojo", "error": "mal"}[clase]), h("div", *texto),
             class_=f"nota {clase}", **attrs)


def vacio(titulo: str, *sigue, dibujo: str = "bien") -> Html:
    """Una pantalla vacía dice cómo está todo y qué sigue."""
    return h("div", icono(dibujo), h("p", titulo), sigue and h("div", *sigue), class_="vacio")


class Marco:
    """`con_publicaciones` es False en modo real, donde por ahora solo funcionan los pedidos."""

    def __init__(self, tz: ZoneInfo, reloj, con_publicaciones: bool, avisos=lambda: {}):
        self.tz, self.reloj, self.con_publicaciones, self.avisos = tz, reloj, con_publicaciones, avisos

    def inicio(self, sesion: dict) -> str:
        return "/panel" if self._todo(sesion) else "/panel/pedidos"

    def _todo(self, sesion: dict) -> bool:
        return self.con_publicaciones and sesion["dueno"]

    def _secciones(self, sesion: dict) -> list[tuple[str, str, str]]:
        if self._todo(sesion):
            return [("hoy", "Hoy", "/panel"), ("pedidos", "Pedidos", "/panel/pedidos"),
                    ("publicaciones", "Publicaciones", "/panel/borradores"),
                    ("calendario", "Calendario", "/panel/calendario"), ("resultados", "Resultados", "/panel/resultados")]
        return [("pedidos", "Pedidos", "/panel/pedidos"), ("nuevo", "Anotar", "/panel/pedidos/nuevo"),
                ("calcular", "Calcular", "/panel/calcular")]

    def fecha(self, momento: str | None, vacio: str = "Al aprobar") -> str:
        if not momento:
            return vacio
        d = desde_iso(momento).astimezone(self.tz)
        return f"{self.dia(d)}, {hora_12(f'{d:%H:%M}')}"

    def dia(self, d: datetime) -> str:
        hoy = self.reloj().astimezone(self.tz).date()
        return {0: "hoy", 1: "mañana", -1: "ayer"}.get(
            (d.date() - hoy).days, f"{DIAS[d.weekday()]} {d.day} {MESES[d.month - 1][:3]}"
            + (f" {d.year}" if d.year != hoy.year else ""))

    def pagina(self, seccion: str, titulo: str, *cuerpo, sesion: dict, aviso: tuple | None = None, refrescar: bool = False,
               volver: str | None = None, barra=None, junto=None, clase: str = "", sobre=None) -> Html:
        """`barra`: los botones de decisión, fijos abajo en el celular. `junto`: algo a la derecha del título."""
        numeros = self.avisos()
        nav = h("nav", *(h("a", icono({"nuevo": "mas"}.get(clave, clave)), h("span", nombre),
                           numeros.get(clave, 0) > 0 and h("b", numeros[clave], class_="globo"),
                           href=ruta, aria_current="page" if clave == seccion else None)
                         for clave, nombre, ruta in self._secciones(sesion)), class_="tabs", aria_label="Secciones")
        arriba = h("header",
                   h("a", h("span", class_="punto"), "Multiplanet", href=self.inicio(sesion), class_="marca"),
                   h("a", icono("ajustes"), h("span", "Ajustes" if sesion["dueno"] else sesion["usuario"]),
                     href="/panel/ajustes", class_="ajustes", aria_current="page" if seccion == "ajustes" else None),
                   class_="arriba")
        return documento(titulo, [
            arriba, nav,
            h("main",
              self._todo(sesion) and seccion not in ("pedidos", "ajustes") and
              h("p", h("b", "Modo de prueba."), " Nada de lo que aprobés sale en Facebook.", class_="simulado"),
              aviso and nota(aviso[0], aviso[1], aviso[2] if len(aviso) > 2 else None, role="status"),
              volver and h("a", icono("atras"), "Volver", href=volver, class_="volver"),
              sobre, h("div", h("h1", titulo), junto, class_="titulo"), *cuerpo, class_=clase or None),
            barra and h("div", barra, class_="barra")],
            refrescar, "con-barra" if barra else None)


def entrar(csrf_: str, error: str = "") -> Html:
    return documento("Entrar", h(
        "main", h("p", h("span", class_="punto"), "Multiplanet", class_="marca"), h("h1", "Entrá a tu trabajo de hoy"),
        error and nota("error", error, role="alert"),
        h("form", h("input", type="hidden", name="csrf", value=csrf_),
          h("label", "Usuario", h("input", name="usuario", autocomplete="username", autocapitalize="none", required=True,
                                  autofocus=True)),
          h("label", "Contraseña", h("input", type="password", name="clave", autocomplete="current-password",
                                     required=True)),
          h("button", "Entrar", class_="principal"), method="post", action="/panel/entrar", class_="ficha"),
        class_="entrada"), clase="fuera")


def mensaje(titulo: str, texto: str) -> Html:
    return documento(titulo, h("main", h("h1", titulo), h("p", texto),
                               h("a", "Volver al inicio", href="/panel", class_="boton"), class_="entrada"), clase="fuera")
