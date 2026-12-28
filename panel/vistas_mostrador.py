"""Las pantallas de quien atiende: el tablero de trabajos, armar hojas para imprimir y las respuestas listas. Nada usa IA ni sale a internet."""

from __future__ import annotations

import json
import re

from . import pedidos as reglas
from . import vistas_trabajo
from .documentos import BASICO, LETRAS_DOC
from .archivos import LETRAS, url
from .datos import DIAS_LARGOS, MESES, hora_12
from .html import Html, h
from .marco import Marco, csrf, dibujo, icono, oculto, vacio
from .pedidos import Pedidos
from .precios import mostrar
from .vistas_pedidos import VistasPedidos

COLUMNAS = (("falta", "Falta un dato"), ("nuevo", "Por hacer"), ("haciendo", "Haciéndose"), ("listo", "Listo para entregar"))
PAPELES = (("carta", "Carta"), ("a4", "A4"), ("oficio", "Oficio"), ("legal", "Legal"), ("tabloide", "Tabloide"))


def _ocupado() -> Html:
    """El aviso de que se está trabajando: grande y en medio, para que nadie crea que no pasa nada."""
    return h("div", h("span", class_="gira"), h("b"), h("small"), id="ocupado", class_="ocupado", role="status", hidden=True)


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

    # -- trabajo nuevo ---------------------------------------------------------------------

    def trabajo(self, sesion, con_ia: bool) -> Html:
        """Para el cliente que está enfrente: la foto, lo que dice y las mismas tres opciones que en un chat."""
        return self.m.pagina(
            "trabajo", "Trabajo nuevo", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "div", h("div", h("label", icono("mas"), h("span", "Agregar fotos o PDF"), h("input", type="file", id="archivos", accept="image/*,.pdf", multiple=True), class_="soltar chica"),
                         h("div", id="mias", class_="minis"),
                         h("label", "¿Qué quiere?", h("textarea", id="dice", rows=4, maxlength=3000, placeholder="6 fotos de 9 cm de alto, pasa a las 4")), class_="controles"),
                vistas_trabajo.panel(sesion, leer="/panel/ia/hacer" if con_ia else ""), class_="armar de-frente"),
            sesion=sesion, clase="de-hoja", guiones=("trabajo.js",))

    # -- armar hoja ------------------------------------------------------------------------

    def hoja(self, sesion, al_lado: bool = False) -> Html:
        """Todo pasa en el navegador (hoja.js): la foto no se sube. A la vista solo lo que se usa siempre: tamaño, cuántas, papel e Imprimir."""
        def elegir(nombre, opciones, elegida):
            return h("div", (h("label", h("input", type="radio", name=nombre, value=v, checked=v == elegida), h("span", n)) for v, n in opciones), class_="junto")

        def numero(nombre, etiqueta, **mas):
            return h("label", etiqueta, h("input", type="number", name=nombre, inputmode="decimal", **mas))
        return self.m.pagina(
            "hoja", "Imprimir fotos", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "form",
                h("div",
                  h("div", h("div", id="fotos", class_="minis"), h("label", icono("mas"), h("span", "Agregar fotos o PDF"), h("input", type="file", id="archivos", accept="image/*,.pdf", multiple=True), class_="soltar chica"),
                    class_="las-fotos"),
                  h("fieldset", h("legend", "Tamaño"), elegir("modo", (("varias", "Por hoja"), ("medida", "En cm"), ("poster", "Póster")), "varias"),
                    h("div", numero("por", "Fotos en cada hoja", min=1, max=100), class_="m-varias"),
                    h("div", numero("alto", "Alto", min=0.5, step="0.1"), numero("ancho", "Ancho", min=0.5, step="0.1"), h("small", "Vale para todas. El otro lado sale solo."), class_="m-medida dos"),
                    h("div", numero("cols", "Hojas de ancho", min=1, max=8, value=2), numero("filas", "Hojas de alto", min=1, max=8, value=2), class_="m-poster dos")),
                  numero("cuantas", "Copias de cada foto", min=1, max=500, placeholder="1"),
                  h("details", h("summary", "Más"),
                    h("label", "Varias medidas a la vez (cm)", h("input", name="medidas", autocomplete="off", placeholder="16 14 12 10"), h("small", "Saca una de cada medida, por el lado más largo."), class_="m-medida"),
                    h("label", h("input", type="checkbox", name="gris"), "Blanco y negro", class_="opcion"),
                    h("label", h("input", type="checkbox", name="guias", checked=True), "Líneas para cortar", class_="opcion"),
                    h("label", h("input", type="checkbox", name="llenar"), "Llenar el espacio aunque corte la orilla", class_="opcion"),
                    h("div", numero("orilla", "Orilla (cm)", value="0.5", min=0, max=3, step="0.1"), numero("espacio", "Separación (cm)", value="0.3", min=0, max=3, step="0.1"), class_="dos"), class_="mas"),
                  class_="controles"),
                h("div",
                  h("div", elegir("papel", PAPELES, "carta"), h("button", icono("impresion"), "Imprimir", type="button", id="imprimir", class_="principal", disabled=True), class_="mando"),
                  h("p", id="problema", class_="malo", role="alert"), h("p", "Tocá una foto de la hoja: arrastrá los puntos para recortarla o ↻ para girarla.", id="tocar", class_="tenue", hidden=True), h("div", id="hojas", class_="hojas"),
                  h("p", h("b", id="resumen", role="status"), " ", h("button", "Guardar en PDF", type="button", id="bajar", class_="enlace", disabled=True), class_="bajo-hoja"),
                  class_="vista-hoja"),
                h("div", h("div", h("label", "Alto (cm)", h("input", type="number", id="f-alto", min=0.5, step="0.1", inputmode="decimal")),
                    h("label", "Ancho (cm)", h("input", type="number", id="f-ancho", min=0.5, step="0.1", inputmode="decimal")), class_="dos"),
                  h("button", "Todas a este tamaño", type="button", id="f-todas"),
                  h("label", "Copias de esta", h("input", type="number", id="f-copias", min=1, max=500, inputmode="numeric", placeholder="1")),
                  h("div", h("button", "Girar 90°", type="button", id="f-girar", class_="enlace"), h("button", "Foto completa", type="button", id="f-entera", class_="enlace", hidden=True), h("button", "Quitar", type="button", id="f-quitar", class_="enlace"), h("button", "Listo", type="button", id="f-listo"), class_="pie-menu"),
                  id="menu-foto", role="dialog", aria_label="Esta foto", hidden=True),
                class_="armar", id="armar"),
            sesion=sesion, clase="de-hoja", guiones=("hoja.js",), al_lado=al_lado)

    # -- toppers y figuras -----------------------------------------------------------------

    def topper(self, sesion, con_ia: bool, quedan: int, con_google: bool = False, al_lado: bool = False) -> Html:
        """Rehace el topper de una foto: cada figura suelta, con el nombre y los años nuevos. La IA solo saca las figuras; las letras las pone el panel."""
        return self.m.pagina(
            "topper", "Sacar imágenes de una foto", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "form", csrf(sesion),
                h("div",
                  h("div", h("button", h("canvas", id="original", width=1, height=1), type="button", id="foto-topper", class_="mini", aria_label="Recortar la foto", hidden=True),
                    h("label", icono("mas"), h("span", "Poner foto"), h("input", type="file", id="archivos", accept="image/*", multiple=True), class_="soltar chica"), class_="las-fotos"),
                  h("fieldset", h("legend", "Buscar la imagen en internet"),
                    h("button", icono("buscar"), "Buscar con esta foto", type="button", id="lens", disabled=True),
                    h("div", h("input", id="personaje", maxlength=80, autocomplete="off", placeholder="Nombre del personaje", aria_label="Nombre del personaje"),
                      h("a", "Buscar", href="https://www.google.com/search?udm=2", target="google", id="google", class_="boton"), class_="pedir"),
                    con_google and h("button", "Ver parecidas aquí", type="button", id="parecidas"),
                    h("small", "En Google, copiá la que te guste y pegala aquí con Ctrl + V."), h("div", id="halladas", class_="muestras")),
                  h("fieldset", h("legend", "Si es topper"),
                    h("div", h("label", "Nombre", h("input", name="nombre", maxlength=30, autocomplete="off")), h("label", "Años", h("input", name="edad", maxlength=6, autocomplete="off")), class_="dos"),
                    h("label", "Ancho de todo (cm)", h("input", type="number", name="ancho", value=14, min=4, max=40, step="0.5"), h("small", "Pastel de 15 a 18 cm: 12 a 14. De 20 a 22: 15 a 17."))),
                  h("ul", id="piezas", class_="fotos-hoja"),
                  h("details", h("summary", "Letra y colores"),
                    h("div", (h("label", h("input", type="radio", name="letra", value=v, checked=v == "pacifico"), h("span", "Valentina", class_=f"l-{v}")) for v in LETRAS), class_="elegibles"),
                    h("div", h("label", "Color del nombre", h("input", type="color", name="color_nombre", value="#7b3fb5")),
                      h("label", "Color del número", h("input", type="color", name="color_edad", value="#d4a017")), class_="dos"), class_="mas"),
                  h("details", h("summary", "Más"),
                    h("div", h("button", "Sacar las figuras otra vez", type="button", id="sacar", disabled=not con_ia), con_ia and h("button", "Todas pegadas, como en la foto", type="button", id="juntas"),
                      h("button", "La foto ya tiene fondo blanco", type="button", id="blanca"), class_="botones"),
                    h("p", f"Quedan {quedan} imágenes gratis hoy." if con_ia else "La IA todavía no está conectada: usá una imagen de fondo blanco.", class_="tenue", id="quedan"),
                    con_ia and h("div", h("label", "Pedir un dibujo nuevo", h("input", name="crear", maxlength=300, autocomplete="off", placeholder="Un astronauta bebé con un cohete")),
                                 h("button", "Dibujar", type="button", id="dibujar")),
                    h("div", h("label", "Cuántos juegos", h("input", type="number", name="copias", value=1, min=1, max=50)),
                      h("label", "Orilla blanca (cm)", h("input", type="number", name="orilla", value="0.25", min=0, max=1, step="0.05")), class_="dos"),
                    h("label", h("input", type="checkbox", name="clara"), "La figura es blanca o muy clara", class_="opcion"), class_="mas"),
                  class_="controles"),
                h("div",
                  h("div", h("div", (h("label", h("input", type="radio", name="papel", value=v, checked=v == "carta"), h("span", n)) for v, n in PAPELES), class_="junto"),
                    h("button", icono("impresion"), "Imprimir", type="button", id="imprimir", class_="principal", disabled=True), class_="mando"),
                  h("p", id="problema", class_="malo", role="alert"), h("button", "Sacar las figuras de la foto", type="button", id="empezar", class_="principal", hidden=True), _ocupado(), h("div", id="hojas", class_="hojas"),
                  h("p", h("b", id="resumen", role="status"), " ", h("button", "Guardar en PDF", type="button", id="bajar", class_="enlace", disabled=True), class_="bajo-hoja"),
                  class_="vista-hoja"),
                class_="armar", id="topper", data_hoja=url("hoja.js"), data_letras=" ".join(url(f"{n}.woff2") for n in LETRAS), data_ia=con_ia or None),
            sesion=sesion, clase="de-hoja", guiones=("topper.js",), al_lado=al_lado)

    def texto(self, sesion, con_ia: bool, previo: str = "", aviso=None, al_lado: bool = False) -> Html:
        """La foto a un lado y el documento ya armado al otro. Se corrige ahí mismo, o se le pide el cambio con palabras."""
        def escoger(nombre, etiqueta, opciones, elegida):
            return h("select", (h("option", n, value=v, selected=v == elegida) for v, n in opciones), name=nombre, aria_label=etiqueta)
        return self.m.pagina(
            "texto", "Documento", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "form", csrf(sesion), h("textarea", previo, name="texto", hidden=True, aria_label="Texto"), oculto(estilo="", tamano="12"),
                h("div", h("div", id="fotos", class_="fotos-texto"), class_="controles"),
                h("div",
                  h("label", icono("documento"), h("b", "Poné las fotos"), h("small", "La hoja escrita, la cédula por los dos lados, el título. Tocá aquí, arrastralas o pegalas con Ctrl + V: se arma solo."),
                    h("input", type="file", accept="image/*", multiple=True, class_="archivos"), class_="soltar grande si-vacio"),
                  _ocupado(),
                  h("div", h("div", (h("label", h("input", type="radio", name="modo", value=v, checked=v == "orden"), h("span", n)) for v, n in (("orden", "Documento ordenado"), ("copia", "Solo copiar el texto"))), id="modos", class_="junto"),
                    h("div", h("button", "Bajar Word"), h("button", icono("impresion"), "Imprimir", type="button", id="imprimir", class_="principal"), class_="botones"), class_="mando si-listo"),
                  h("div", h("ul", id="piezas"), h("label", icono("mas"), h("span", "Sumar foto"), h("input", type="file", accept="image/*", multiple=True, class_="archivos"), class_="soltar chica"),
                    class_="armado si-listo"),
                  h("p", id="problema", class_="malo", role="alert"),
                  h("div", id="ojo", class_="pregunta si-listo"),
                  h("div", h("button", "A−", type="button", id="menos", aria_label="Letra más pequeña"), h("button", "A+", type="button", id="mas", aria_label="Letra más grande"),
                    escoger("letra", "Letra", ((x, x) for x in LETRAS_DOC), "Arial"), escoger("papel", "Papel", PAPELES[:4], "carta"),
                    h("div", (h("label", h("input", type="radio", name="ancho", value=v, checked=v == "real"), h("span", n)) for v, n in (("real", "Cédula tamaño real"), ("grande", "Ampliada"))),
                      class_="junto", id="ancho-cedula", hidden=True),
                    h("button", "Deshacer", type="button", id="deshacer", class_="enlace", hidden=True), h("small", id="cuantas"), class_="vestido si-listo"),
                  h("div", h("div", id="papel", class_="papel", contenteditable="true", role="textbox", aria_multiline="true", aria_label="Hoja para corregir", spellcheck="true", lang="es"), h("div", id="sumadas"), id="mesa-papel", class_="si-listo"),
                  con_ia and h("div", h("label", h("span", "¿Qué le cambio?", class_="si-listo"), h("span", "O escribí qué documento necesitás", class_="si-vacio"),
                                        h("input", id="orden", maxlength=1000, autocomplete="off", placeholder="Ponelo en A4 y agregá la firma de Ana Ruiz, secretaria")),
                               h("button", "Hacerlo", type="button", id="cambiar"), class_="pedir"),
                  class_="vista-hoja"),
                class_="armar", id="texto", method="post", action="/panel/texto" + ("?al-lado=1" if al_lado else ""), data_estado="vacio", data_ia=con_ia or None, data_hoja=url("hoja.js"), data_armado=url("armado.js"), data_basico=json.dumps(BASICO)),
            sesion=sesion, aviso=aviso, clase="de-hoja", guiones=("texto.js",), al_lado=al_lado)

    def ia(self, sesion, con_ia: bool, quedan: int, con_google: bool = False, aviso=None) -> Html:
        paso = lambda t, *d: h("li", h("b", t), h("p", *d))  # noqa: E731
        form = h("form", csrf(sesion), oculto(que="conectar"), h("label", "Account ID", h("input", name="cuenta", required=True, maxlength=40, autocomplete="off")),
                 h("label", "Llave (API Token)", h("input", type="password", name="llave", required=True, maxlength=300, autocomplete="off"), h("small", "Se guarda en tu servidor y no se vuelve a mostrar.")),
                 h("button", "Conectar", class_="principal"), method="post", action="/panel/ia", class_="ficha", data_una_vez=True)
        return self.m.pagina(
            "ajustes", "IA para toppers",
            con_ia and h("section", h("h2", "Conectada"), h("p", f"Quedan {quedan} imágenes gratis hoy. El panel se detiene solo antes de pasarse."),
                         h("form", csrf(sesion), oculto(que="desconectar"), h("button", "Desconectar"), method="post", action="/panel/ia")),
            not con_ia and h("section", h("h2", "Cómo se conecta"), h("ol", paso("Entrá a Cloudflare", h("a", "dash.cloudflare.com", href="https://dash.cloudflare.com/?to=/:account/ai/workers-ai", target="_blank",
                rel="noopener noreferrer"), ", en AI, Workers AI."), paso("Tocá «Use REST API»", "Ahí mismo creás la llave con «Create a Workers AI API Token»."),
                paso("Copiá los dos datos", "La llave y el Account ID, y pegalos aquí."), class_="pasos-conexion")),
            h("section", form) if not con_ia else h("details", h("summary", "Cambiar la llave"), form, class_="mas"),
            h("section", h("h2", "Buscar la imagen original", h("small", "Conectada" if con_google else "Opcional")),
              h("p", "Con una llave de Google Cloud Vision, el panel busca en internet dónde sale esa misma imagen. Google da 1,000 búsquedas gratis al mes y puede pedir "
                     "una tarjeta; el panel se detiene en 900. Sin esto igual se puede buscar por nombre en Google Imágenes.", class_="tenue"),
              h("form", csrf(sesion), oculto(que="sin-google"), h("button", "Quitar la llave de Google"), method="post", action="/panel/ia") if con_google else
              h("form", csrf(sesion), oculto(que="google"), h("label", "Llave de Google Cloud", h("input", type="password", name="llave", required=True, maxlength=100, autocomplete="off", placeholder="AIza…")),
                h("button", "Guardar llave"), method="post", action="/panel/ia", class_="ficha", data_una_vez=True)),
            h("section", h("h2", "Qué se manda"), h("p", "De cada chat que se abra: la conversación reciente y una copia chica de las últimas fotos del cliente, para saber qué pidió. También la foto que se use para sacar figuras o hacer un documento. No van su "
                                                        "nombre de contacto ni su teléfono. Cloudflare dice que no lo guarda ni entrena con eso. "
                                                        "No uses fotos donde salgan niños."),
              h("p", "«Buscar con esta foto» le da la foto a Google por una dirección que dura 15 minutos.")),
            sesion=sesion, aviso=aviso, clase="angosta", volver="/panel/ajustes")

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
