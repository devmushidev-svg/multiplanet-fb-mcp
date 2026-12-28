"""Las pantallas de quien atiende: el tablero de trabajos, armar hojas para imprimir y las respuestas listas. Nada usa IA ni sale a internet."""

from __future__ import annotations

import re

from . import pedidos as reglas
from .datos import DIAS_LARGOS, MESES, hora_12
from .html import Html, h
from .marco import Marco, csrf, dibujo, icono, oculto, vacio
from .pedidos import Pedidos
from .precios import mostrar
from .vistas_pedidos import VistasPedidos

COLUMNAS = (("falta", "Falta un dato"), ("nuevo", "Por hacer"), ("haciendo", "Haciéndose"), ("listo", "Listo para entregar"))
PAPELES = (("carta", "Carta"), ("oficio", "Oficio"), ("legal", "Legal"), ("a4", "A4"), ("tabloide", "Tabloide"))
MEDIDAS = ("2.5x3", "3x4", "5x5", "10x15", "13x18", "15x20")


class VistasMostrador:
    def __init__(self, pedidos: Pedidos, marco: Marco):
        self.p, self.m, self.ver = pedidos, marco, VistasPedidos(pedidos, marco)

    # -- el tablero ------------------------------------------------------------------------

    def _paso(self, sesion, p: dict) -> Html:
        """El siguiente paso, en un toque. Lo que lleva dinero o hay que pensar se hace en la ficha."""
        def avanzar(texto, **c):
            return self.ver._form(sesion, p, "avanzar", texto, "principal", volver="mostrador", **c)
        ficha = f"/panel/pedidos/{p['id']}"
        if p["estado"] == "nuevo" and p["falta"]:
            return self.ver._whatsapp(p, reglas.mensaje_falta(p), "Preguntarle") if p["telefono"] else h("a", "Completar", href=f"{ficha}/editar", class_="boton")
        if p["estado"] == "nuevo":
            return avanzar("Empezar igual", igual=1) if p["reparo"] else avanzar("Empezar")
        if p["estado"] == "haciendo":
            return avanzar("Marcar listo")
        return h("div", p["telefono"] and self.ver._whatsapp(p, reglas.mensaje_listo(p), "Avisarle"),
                 avanzar("Entregar") if not p["reparo"] else
                 h("a", f"Cobrar {mostrar(p['saldo'])}" if p["saldo"] else "Entregar", href=ficha, class_="boton principal"), class_="botones")

    def _trabajo(self, sesion, p: dict) -> Html:
        tarde = p["cuando"] == "atrasado"
        hora = h("b", hora_12(p["hora"])) if p["hora"] else h("b", self.ver._dia(p["dia"])) if p["dia"] else h("b", "Sin fecha")
        return h("article",
                 h("a", h("p", hora, p["hora"] and h("small", self.ver._dia(p["dia"])), class_="para"),
                   h("img", src=f"/panel/pedidos/foto/{p['fotos'][0]['sha']}?m=1", alt="", loading="lazy", class_="muestra") if p["fotos"] else dibujo(p["tipo"]),
                   h("div", h("h3", p["cliente"]), h("p", self.ver._corto(p))), href=f"/panel/pedidos/{p['id']}"),
                 h("p", tarde and h("span", self.ver._tarde(p), class_="et tarde"),
                   p["estado"] == "nuevo" and p["reparo"] and h("span", p["reparo"].rstrip("."), class_="et falta"),
                   p["estado"] == "haciendo" and p["responsable"] and h("span", p["responsable"], class_="et haciendo"),
                   bool(p["saldo"]) and h("span", "Debe ", h("b", mostrar(p["saldo"])), class_="debe"), class_="marcas"),
                 self._paso(sesion, p), class_="trabajo" + (" tarde" if tarde else ""))

    def tablero(self, sesion, aviso=None) -> Html:
        filas, hoy = self.p.abiertos(), self.p.local()
        grupos = {k: [] for k, _ in COLUMNAS}
        for p in filas:
            grupos["falta" if p["estado"] == "nuevo" and p["falta"] else p["estado"]].append(p)
        tarde, de_hoy = (sum(p["cuando"] == c for p in filas) for c in ("atrasado", "hoy"))
        titulo = ", ".join(filter(None, (de_hoy and f"{de_hoy} para hoy", tarde and f"{tarde} {'atrasado' if tarde == 1 else 'atrasados'}"))) or (
            "Nada para hoy" if filas else "No hay trabajos pendientes")
        cuerpo = h("div", (h("section", h("h2", n, h("small", len(grupos[k]))),
                             [self._trabajo(sesion, p) for p in grupos[k][:40]] or h("p", "Nada aquí.", class_="tenue"),
                             class_=f"c-{k}") for k, n in COLUMNAS), class_="tablero") if filas else vacio(
            "Todo al día.", h("p", "Cuando alguien pida algo, anotalo y aparece aquí."), dibujo="bien")
        return self.m.pagina(
            "mostrador", titulo, cuerpo, sesion=sesion, aviso=aviso, clase="de-mostrador", refrescar_cada=60,
            junto=[h("p", f"{DIAS_LARGOS[hoy.weekday()].capitalize()} {hoy.day} de {MESES[hoy.month - 1]}"),
                   h("form", h("input", type="search", name="q", placeholder="Nombre, teléfono o detalle", aria_label="Buscar pedidos"),
                     h("button", icono("buscar"), aria_label="Buscar"), method="get", action="/panel/pedidos", class_="buscador", role="search"),
                   h("a", icono("mas"), "Anotar pedido", href="/panel/pedidos/nuevo", class_="boton principal anotar")])

    # -- armar hoja ------------------------------------------------------------------------

    def hoja(self, sesion) -> Html:
        """Todo pasa en el navegador (hoja.js): la foto del cliente no se sube a ningún lado."""
        def elegir(nombre, opciones, elegida):
            return h("div", (h("label", h("input", type="radio", name=nombre, value=v, checked=str(v) == str(elegida)), h("span", n)) for v, n in opciones),
                     class_="elegibles")
        return self.m.pagina(
            "hoja", "Armar hoja", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "form",
                h("div",
                  h("label", h("span", icono("publicaciones"), "Elegir fotos"), h("small", "También podés copiar la foto en WhatsApp Web y pegarla aquí con Ctrl + V, o arrastrarla."),
                    h("input", type="file", id="archivos", accept="image/*", multiple=True), class_="soltar"),
                  h("label", "Lo que pidió el cliente", h("textarea", name="dicho", rows=2, maxlength=1500,
                                                          placeholder="Pegá su mensaje: «10 en cada página, son 40, paso a las 2»"), h("small", id="entendi", role="status")),
                  h("ul", id="fotos", class_="fotos-hoja"), h("p", id="problema", class_="malo", role="alert"),
                  h("fieldset", h("legend", "¿Cómo la quiere?"), elegir("modo", (("varias", "Varias por página"), ("medida", "Con medida"), ("poster", "Póster en hojas")), "varias")),
                  h("fieldset", h("legend", "Cuántas en cada página"), elegir("por", ((n, n) for n in (1, 2, 4, 6, 8, 9, 10, 12)), 4),
                    h("label", "Otra cantidad", h("input", type="number", name="otra", min=1, max=100, inputmode="numeric")), class_="m-varias"),
                  h("fieldset", h("label", "Medidas en centímetros", h("input", name="medidas", value="10x15", autocomplete="off", placeholder="16 14 12 10"),
                                  h("small", "Un número es el lado más largo: «16 14 12» saca una de cada medida. Con «10x15» sale de 10 de ancho por 15 de alto.")),
                    h("div", (h("button", m.replace("x", " × "), type="button", data_medida=m) for m in MEDIDAS), class_="botones"), class_="m-medida"),
                  h("fieldset", h("legend", "Cuántas hojas"), elegir("hojas", (("2x2", "4 hojas"), ("2x3", "6 hojas"), ("3x3", "9 hojas"), ("4x4", "16 hojas")), "2x2"),
                    h("div", h("label", "Hojas de ancho", h("input", type="number", name="ancho", min=1, max=8, inputmode="numeric")),
                      h("label", "Hojas de alto", h("input", type="number", name="alto", min=1, max=8, inputmode="numeric")), class_="dos"),
                    h("small", "Cada hoja repite 1 cm de la de al lado para poder pegarlas."), class_="m-poster"),
                  h("fieldset", h("legend", "Papel"), elegir("papel", PAPELES, "carta")),
                  h("details", h("summary", "Más opciones"),
                    h("label", h("input", type="checkbox", name="llenar"), "Llenar el espacio, aunque se recorte la orilla", class_="opcion"),
                    h("label", h("input", type="checkbox", name="guias", checked=True), "Líneas para cortar", class_="opcion"),
                    h("label", h("input", type="checkbox", name="gris"), "Blanco y negro", class_="opcion"),
                    h("div", h("label", "Orilla de la hoja (cm)", h("input", type="number", name="orilla", value="0.5", min=0, max=3, step="0.1")),
                      h("label", "Espacio entre fotos (cm)", h("input", type="number", name="espacio", value="0.3", min=0, max=3, step="0.1")), class_="dos"), class_="mas"),
                  class_="controles"),
                h("div", h("p", "Aquí vas a ver la hoja.", id="resumen", role="status"), h("div", id="hojas", class_="hojas"),
                  h("div", h("button", icono("impresion"), "Imprimir", type="button", id="imprimir", class_="principal", disabled=True),
                    h("button", "Bajar PDF", type="button", id="bajar", disabled=True),
                    h("a", "Calcular el precio", href="/panel/calcular", id="precio", class_="boton"),
                    h("a", "Anotar pedido", href="/panel/pedidos/nuevo?tipo=impresion", id="anotar", class_="boton"), class_="botones"),
                  h("p", "Al imprimir, dejá la escala en 100 % para que las medidas salgan exactas.", class_="tenue"), class_="vista-hoja"),
                class_="armar", id="armar"),
            sesion=sesion, clase="de-hoja", guiones=("hoja.js",), junto=h("p", "La foto se queda en esta compu: no se sube a ningún lado."))

    # -- respuestas listas -----------------------------------------------------------------

    def _respuesta(self, sesion, r: dict) -> Html:
        huecos = list(dict.fromkeys(re.findall(r"\{([^{}\n]{1,30})\}", r["texto"])))
        return h("li", h("h2", r["titulo"]),
                 huecos and h("div", (h("label", x.capitalize(), h("input", data_hueco=x, autocomplete="off")) for x in huecos), class_="huecos solo-js"),
                 h("p", r["texto"], class_="globo-wa", data_plantilla=r["texto"]),
                 h("div", h("button", "Copiar", type="button", data_copiar=r["texto"], class_="principal solo-js"),
                   h("a", "Abrir WhatsApp", href=reglas.whatsapp("", r["texto"]), target="_blank", rel="noopener noreferrer", class_="boton wa"), class_="botones"),
                 sesion["dueno"] and h("details", h("summary", "Cambiar"), self._ficha_respuesta(sesion, r),
                                       h("form", csrf(sesion), oculto(que="quitar", id=r["id"]), h("button", "Quitar", class_="enlace"), method="post", action="/panel/respuestas")),
                 class_="respuesta")

    @staticmethod
    def _ficha_respuesta(sesion, r: dict | None = None) -> Html:
        r = r or {}
        return h("form", csrf(sesion), oculto(que="guardar", id=r.get("id", 0)),
                 h("label", "Título", h("input", name="titulo", value=r.get("titulo", ""), required=True, maxlength=60)),
                 h("label", "Mensaje", h("textarea", r.get("texto", ""), name="texto", rows=5, required=True, maxlength=1500),
                   h("small", "Lo que cambia cada vez va entre llaves: {total}, {hora}.")),
                 h("button", "Guardar", class_="principal"), method="post", action="/panel/respuestas", class_="ficha", data_una_vez=True)

    def respuestas(self, sesion, aviso=None) -> Html:
        todas = self.p.respuestas()
        return self.m.pagina(
            "respuestas", "Respuestas listas",
            h("ul", (self._respuesta(sesion, r) for r in todas), class_="respuestas") if todas else vacio("Todavía no hay respuestas.", dibujo="chats"),
            sesion["dueno"] and h("section", h("h2", "Agregar una"),
                                  h("p", "Poné aquí el horario, la ubicación, las cuentas para depositar y a quién pasar las bandas y las flores.", class_="tenue"),
                                  self._ficha_respuesta(sesion), id="nueva"),
            sesion=sesion, aviso=aviso, volver="/panel/ajustes" if self.m._todo(sesion) else None,
            junto=h("p", "Tocá Copiar y pegala en el chat."))
