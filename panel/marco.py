"""Lo que comparten todas las pantallas: documento, barra de arriba, íconos y piezas chicas."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

from .archivos import url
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
    "publicar": '<path d="M4 12 20 5l-4.5 15-3.8-6.2z"/><path d="M20 5l-8.3 8.8"/>',
    "buscar": '<circle cx="11" cy="11" r="6"/><path d="m16 16 4 4"/>',
    "mas": '<path d="M12 5v14M5 12h14"/>',
    "atras": '<path d="m14 6-6 6 6 6"/>',
    "sigue": '<path d="m10 6 6 6-6 6"/>',
    "bien": '<path d="m5 13 4.5 4.5L19 7"/>',
    "ojo": '<path d="M12 4 2.5 20h19zM12 10v4M12 17h.01"/>',
    "mal": '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v5M12 16h.01"/>',
    "salir": '<path d="M14 4H6v16h8M10 12h11M17.5 8.5 21 12l-3.5 3.5"/>',
    "persona": '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.5 3.5-7 8-7s8 2.5 8 7"/>',
    "palomita": '<path d="m5 13 4.5 4.5L19 7"/>',
    "gente": '<circle cx="9" cy="8" r="3.5"/><path d="M3 20c0-4 2.5-6 6-6s6 2 6 6M16 5a3.5 3.5 0 0 1 0 6.5M18 14.5'
             'c2 .7 3 2.5 3 5.5"/>',
    "mostrador": '<path d="M4 10h16v10H4zM2.5 10h19M7 10V5h10v5M9 15h6"/>',
    "hoja": '<rect x="5" y="3.500" width="14" height="17" rx="1"/><path d="M12 6.500v11M8 9.500h8M8 14.500h8"/>',
    "respuestas": '<path d="M4 5h16v11h-9l-5 4v-4H4zM8 9h8M8 12.500h5"/>',
    "agentes": '<rect x="5" y="8" width="14" height="11" rx="2"/><path d="M12 8V4M9 13h.01M15 13h.01M2.5 12v3M21.5 12v3"/>',
    "chats": '<path d="M12 4.5a8 7.5 0 0 0-6.6 11.7L4.5 20l4-1.1A8 7.5 0 1 0 12 4.5zM8.5 12h.01M12 12h.01M15.5 12h.01"/>',
    "regla": '<path d="M5 4h11a3 3 0 0 1 3 3v13H8a3 3 0 0 1-3-3zM5 17a3 3 0 0 1 3-3h11M9 8h6"/>',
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


def dibujo(nombre: str) -> Html:
    """Un ícono en su casilla. Adorna: el texto de al lado siempre dice lo mismo."""
    return h("span", icono(nombre), class_="dibujo", aria_hidden="true")


def documento(titulo: str, cuerpo, refrescar: bool = False, clase: str | None = None, guiones: tuple = ()) -> Html:
    return Html("<!doctype html>" + h(
        "html",
        h("head", h("meta", charset="utf-8"),
          h("meta", name="viewport", content="width=device-width,initial-scale=1,viewport-fit=cover"),
          h("meta", name="robots", content="noindex"), h("meta", name="theme-color", content="#ffffff"),
          refrescar and h("meta", http_equiv="refresh", content="5"),
          h("title", f"{titulo} · Multiplanet"),
          h("link", rel="icon", type="image/svg+xml", href=url("logo.svg")),
          h("link", rel="preload", href=url("geist.woff2"), as_="font", type="font/woff2", crossorigin=True),
          h("link", rel="stylesheet", href=url("panel.css")),
          h("script", src=url("panel.js"), defer=True),
          (h("script", type="module", src=url(g)) for g in guiones)),
        h("body", cuerpo, class_=clase), lang="es"))


_dibujo = dibujo  # `vacio` recibe un `dibujo` por nombre


def marca(**attrs) -> Html:
    return h("a" if "href" in attrs else "p", h("img", src=url("logo.svg"), alt="", width=30, height=30), "Multiplanet", class_="marca", **attrs)


def csrf(sesion: dict) -> Html:
    return h("input", type="hidden", name="csrf", value=sesion["csrf"])


def oculto(**campos) -> list[Html]:
    return [h("input", type="hidden", name=k, value=v) for k, v in campos.items()]


def nota(clase: str, *texto, **attrs) -> Html:
    return h("div", icono({"bien": "bien", "ojo": "ojo", "error": "mal"}[clase]), h("div", *texto),
             class_=f"nota {clase}", **attrs)


def vacio(titulo: str, *sigue, dibujo: str = "bien") -> Html:
    """Una pantalla vacía dice cómo está todo y qué sigue."""
    return h("div", _dibujo(dibujo), h("p", titulo), sigue and h("div", *sigue), class_="vacio")


_PARTES = {  # pestañas dentro de una sección: (clave, nombre, ruta, clase)
    "publicaciones": (("publicaciones", "Lista", "/panel/borradores", ""), ("calendario", "Calendario", "/panel/calendario", ""),
                      ("resultados", "Resultados", "/panel/resultados", "")),
    "pedidos": (("pedidos", "Pedidos", "/panel/pedidos", ""), ("chats", "Chats", "/panel/chats", "")),
    "hoja": (("trabajo", "Trabajo nuevo", "/panel/trabajo", ""), ("hoja", "Imprimir", "/panel/hoja", ""), ("topper", "Sacar imágenes", "/panel/topper", ""),
             ("texto", "Documento", "/panel/texto", "")),
    "chats": (("pedidos", "Pedidos", "/panel/pedidos", "solo-celular"), ("chats", "Chats", "/panel/chats", ""),
              ("aprendido", "Aprendido", "/panel/chats/aprendido", ""), ("conexion", "Conexión", "/panel/chats/conexion", "")),
}
_DENTRO = {"visor": "hoja", "trabajo": "hoja", "topper": "hoja", "texto": "hoja", "calendario": "publicaciones", "resultados": "publicaciones", "aprendido": "chats", "conexion": "chats"}


def enlace_hoja(fotos: list[str], dicho: str = "", a: str = "hoja", **mas: str) -> str:
    """Abre «Armar hoja» con estas fotos y lo que escribió el cliente. Todo va después del «#»: no llega al servidor."""
    return f"/panel/{a}#" + urlencode([("foto", f) for f in fotos[:12]] + [x for x in {"dicho": dicho[-600:], **mas}.items() if x[1]])


class Marco:
    """`con_publicaciones` es False en modo real, donde por ahora solo funcionan los pedidos."""

    def __init__(self, tz: ZoneInfo, reloj, con_publicaciones: bool, avisos=lambda: {}, simulado: bool = True):
        self.tz, self.reloj, self.con_publicaciones, self.avisos, self.simulado = tz, reloj, con_publicaciones, avisos, simulado

    def inicio(self, sesion: dict) -> str:
        return "/panel" if self._todo(sesion) else "/panel/pedidos" if sesion["dueno"] else "/panel/chats"

    def _todo(self, sesion: dict) -> bool:
        return self.con_publicaciones and sesion["dueno"]

    def _secciones(self, sesion: dict) -> list[tuple[str, str, str, str]]:
        """(clave, nombre, ruta, clase). En el celular caben cuatro y el botón «+»; en la compu se ven todas."""
        if self._todo(sesion):
            return [("hoy", "Hoy", "/panel", ""), ("pedidos", "Pedidos", "/panel/pedidos", ""),
                    ("chats", "Chats", "/panel/chats", "solo-compu"), ("publicaciones", "Publicaciones", "/panel/borradores", ""),
                    ("calendario", "Calendario", "/panel/calendario", "solo-compu"),
                    ("resultados", "Resultados", "/panel/resultados", "solo-compu"),
                    ("agentes", "Agentes", "/panel/agentes", "")]
        if not sesion["dueno"]:  # quien atiende: los chats primero, y lo que usa en el mostrador
            return [("chats", "Chats", "/panel/chats", ""), ("mostrador", "Mostrador", "/panel/mostrador", ""), ("hoja", "Trabajo nuevo", "/panel/trabajo", "")]
        return [("pedidos", "Pedidos", "/panel/pedidos", ""), ("calcular", "Calcular", "/panel/calcular", ""),
                ("chats", "Chats", "/panel/chats", "solo-compu")]

    def _crear(self, sesion: dict) -> Html:
        cosas = [("detalle", "Anotar pedido", "/panel/pedidos/nuevo")]
        if self._todo(sesion):
            cosas += [("impresion", "Trabajo nuevo", "/panel/trabajo"), ("calcular", "Calcular impresión", "/panel/calcular"), ("productos", "Agregar producto", "/panel/productos#nuevo"),
                      ("regla", "Enseñarles algo", "/panel/agentes#regla")]
        if len(cosas) == 1:
            return h("a", h("span", icono("mas"), class_="mas"), h("span", "Anotar", class_="dice"), href=cosas[0][2], class_="crear")
        return h("details", h("summary", h("span", icono("mas"), class_="mas"), h("span", "Crear", class_="dice")),
                 h("div", (h("a", dibujo(d), n, href=r) for d, n, r in cosas), class_="abanico"), class_="crear")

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

    def partes(self, seccion: str, sesion: dict) -> Html | None:
        """Las pestañas de adentro de una sección."""
        grupo, numeros = _DENTRO.get(seccion, seccion), self.avisos()
        return h("nav", (h("a", n, numeros.get(c, 0) > 0 and c != seccion and grupo == "pedidos" and h("b", numeros[c], class_="cuantos"), href=r,
                           class_=k or None, aria_current="true" if c == seccion else None) for c, n, r, k in _PARTES[grupo]),
                 class_=f"partes p-{grupo}", aria_label="Dentro de esta sección") if grupo in _PARTES and (grupo not in ("pedidos", "chats") or sesion["dueno"]) else None

    def pagina(self, seccion: str, titulo: str, *cuerpo, sesion: dict, aviso: tuple | None = None, refrescar: bool = False,
               volver: str | None = None, barra=None, junto=None, clase: str = "", cabeza=None, entera: bool = False,
               guiones: tuple = (), refrescar_cada: int = 0, al_lado: bool = False) -> Html:
        """La barra de secciones, la cabeza (título y `junto`) y la hoja con el trabajo. `cabeza` reemplaza la de siempre; `entera` la
        quita: la página arma sus propias columnas. `barra`: los botones de decisión, fijos abajo en el celular."""
        if al_lado:  # la abre un chat a la par: va sola, sin la barra
            return documento(titulo, h("main", h("div", aviso and nota(aviso[0], aviso[1], role="status"), *cuerpo, class_="hoja"), class_=clase or None), clase="al-lado-de", guiones=guiones)
        numeros, todo, grupo = self.avisos(), self._todo(sesion), _DENTRO.get(seccion, seccion)
        aviso = aviso and nota(aviso[0], aviso[1], aviso[2] if len(aviso) > 2 else None, role="status")
        enlaces = [h("a", icono({"publicaciones": "publicar"}.get(clave, clave)), h("span", nombre),
                     numeros.get(clave, 0) > 0 and h("b", numeros[clave], class_="globo"), href=ruta, class_=c or None,
                     aria_current="page" if clave == seccion or (clave == "chats" and grupo == "chats") or (
                         clave == "mostrador" and seccion == "pedidos") or (clave == "hoja" and grupo == "hoja") else None,
                     # en el celular hay menos secciones: calendario y resultados viven en Publicaciones, y los chats en Pedidos
                     data_dentro=clave == "publicaciones" and seccion in ("calendario", "resultados") or
                     clave == "pedidos" and grupo == "chats")
                   for clave, nombre, ruta, c in self._secciones(sesion)]
        if sesion["dueno"]:
            enlaces.insert(1 if len(enlaces) == 3 else 2, self._crear(sesion))
        arriba = h("header",
                   marca(href=self.inicio(sesion)),
                   todo and (h("span", "Modo de prueba", class_="de-prueba", title="Nada de lo que aprobés sale en Facebook.")
                             if self.simulado else
                             h("span", "Publica de verdad", class_="de-prueba en-vivo", title="Lo que aprobés sale en Facebook.")),
                   h("a", h("span", sesion["usuario"][:1].upper(), class_="inicial"), h("span", "Ajustes", class_="dice"),
                     href="/panel/ajustes", class_="ajustes", aria_label=f"Ajustes de {sesion['usuario']}",
                     aria_current="page" if seccion == "ajustes" else None), class_="arriba")
        return documento(titulo, [
            arriba, h("nav", enlaces, class_="tabs", aria_label="Secciones"),
            h("main", [aviso, *cuerpo] if entera else [
                cabeza or h("div", volver and h("a", icono("atras"), "Volver", href=volver, class_="volver"),
                            h("div", h("h1", titulo), junto, class_="titulo"), not volver and not barra and self.partes(seccion, sesion),
                            class_="cabecera"),
                h("div", aviso, *cuerpo, class_="hoja")], class_=clase or None, data_refrescar=refrescar_cada or None),
            barra and h("div", barra, class_="barra")],
            refrescar, "con-barra" if barra else None, guiones)


def entrar(csrf_: str, error: str = "") -> Html:
    return documento("Entrar", h(
        "main",
        h("div", h("img", src=url("logo.svg"), alt="", width=320, height=320), class_="lado"),
        h("div", marca(), h("h1", "Entrar al panel"), error and nota("error", error, role="alert"),
          h("form", h("input", type="hidden", name="csrf", value=csrf_),
            h("label", "Usuario", h("input", name="usuario", autocomplete="username", autocapitalize="none", required=True)),
            h("label", "Contraseña", h("input", type="password", name="clave", autocomplete="current-password", required=True)),
            h("button", "Entrar", class_="principal"), method="post", action="/panel/entrar", class_="ficha", data_una_vez=True),
          class_="hoja"), class_="entrada"), clase="fuera")


def mensaje(titulo: str, texto: str) -> Html:
    return documento(titulo, h("main", h("div", marca(), h("h1", titulo), h("p", texto),
                                         h("a", "Volver al inicio", href="/panel", class_="boton principal"), class_="hoja"),
                               class_="entrada corta"), clase="fuera")


def quien_sos(nombres: list[str], secreto: str) -> Html:
    return documento("Entrar", h("main", h("div", h("img", src=url("logo.svg"), alt="", width=320, height=320), class_="lado"), h(
        "div", marca(), h("h1", "¿Quién sos?"),
        h("form", (h("button", n, name="nombre", value=n) for n in nombres), method="post", action=f"/panel/turno/{secreto}", class_="nombres") if nombres else
        h("p", "Todavía no hay nombres. El dueño los agrega en Ajustes, Equipo."), class_="hoja"), class_="entrada"), clase="fuera")
