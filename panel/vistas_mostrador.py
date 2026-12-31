"""Las pantallas de quien atiende: el tablero de trabajos, armar hojas para imprimir y las respuestas listas. Nada usa IA ni sale a internet."""

from __future__ import annotations

import json
import re

from . import pedidos as reglas
from . import vistas_trabajo as t
from .documentos import BASICO, LETRAS_DOC
from .archivos import LETRAS, url
from .html import Html, h
from .marco import Marco, csrf, icono, oculto, vacio
from .pedidos import Pedidos
from .vistas_pedidos import VistasPedidos



def _ocupado() -> Html:
    """El aviso de que se está trabajando: grande y en medio, para que nadie crea que no pasa nada."""
    return h("div", h("span", class_="gira"), h("b"), h("small"), id="ocupado", class_="ocupado", role="status", hidden=True)


class VistasMostrador:
    def __init__(self, pedidos: Pedidos, marco: Marco):
        self.p, self.m, self.ver = pedidos, marco, VistasPedidos(pedidos, marco)

    # -- trabajo nuevo ---------------------------------------------------------------------

    def trabajo(self, sesion, con_ia: bool) -> Html:
        """Para el cliente que está enfrente: la foto, lo que dice y las mismas tres opciones que en un chat."""
        return self.m.pagina(
            "trabajo", "Trabajo", h("noscript", h("p", "Esta pantalla necesita JavaScript.")),
            h("div", h("h1", "Trabajo"), h("p", "Para quien está enfrente.", class_="tenue"),
              t.agregar("Agregar fotos o PDF", "image/*,.pdf", clase="ancha"), h("div", id="mias", class_="minis"),
              h("label", "¿Qué quiere?", h("textarea", id="dice", rows=5, maxlength=3000, placeholder="6 fotos de 9 cm de alto, pasa a las 4")),
              h("a", "Ver la hoja", href="#trabajo", class_="boton principal ver-trabajo"), h("p", h("a", "Calcular cuánto cobrar", href="/panel/calcular")), class_="controles", id="chat"),
            h("aside", t.panel(sesion, leer="/panel/ia/hacer" if con_ia else ""), class_="ficha-chat"),
            sesion=sesion, clase="mesa de-frente", entera=True, guiones=("trabajo.js",))

    # -- armar hoja ------------------------------------------------------------------------

    def hoja(self, sesion, al_lado: bool = False) -> Html:
        """Todo pasa en el navegador (hoja.js): la foto no se sube. A la vista solo lo que se usa siempre: cuántas por hoja, copias, papel, tinta e Imprimir."""
        def numero(nombre, etiqueta, **mas):
            return h("label", etiqueta, h("input", type="number", name=nombre, inputmode="decimal", **mas))
        return self.m.pagina(
            "hoja", "Imprimir fotos", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), t.taller(
                "armar",
                [h("div", (h("button", h("span", (h("i") for _ in range(n)), class_=f"mi re re{n}"), str(n), type="button", data_por=n, title=f"{n} por hoja") for n in (1, 2, 4, 9)),
                   class_="tira-por", role="group", aria_label="Fotos en cada hoja"),
                 h("div", id="fotos", class_="minis"), t.agregar("Agregar", "image/*,.pdf")],
                [h("p", id="problema", class_="malo", role="alert"), h("div", id="hojas", class_="hojas"),
                 h("p", "Tocá una foto para recortarla o girarla.", id="tocar", class_="pista", hidden=True)],
                [h("div", t.copias(), t.papel(), t.tinta(), t.mas(
                    h("p", id="resumen", role="status", class_="tenue"),
                    h("fieldset", h("legend", "Tamaño"), t.seg("modo", (("varias", "Por hoja"), ("medida", "En cm"), ("poster", "Póster")), "varias"),
                      h("div", numero("por", "Fotos en cada hoja", min=1, max=100), class_="m-varias"),
                      h("div", numero("alto", "Alto", min=0.5, step="0.1"), numero("ancho", "Ancho", min=0.5, step="0.1"), h("small", "Vale para todas. El otro lado sale solo."), class_="m-medida dos"),
                      h("div", numero("cols", "Hojas de ancho", min=1, max=8, value=2), numero("filas", "Hojas de alto", min=1, max=8, value=2), class_="m-poster dos")),
                    numero("cuantas", "Cuántas de cada foto", min=1, max=500, placeholder="1"),
                    h("label", "Varias medidas a la vez (cm)", h("input", name="medidas", autocomplete="off", placeholder="16 14 12 10"), h("small", "Saca una de cada medida, por el lado más largo."), class_="m-medida"),
                    h("label", h("input", type="checkbox", name="guias", checked=True), "Líneas para cortar", class_="opcion"),
                    h("label", h("input", type="checkbox", name="llenar"), "Llenar el espacio aunque corte la orilla", class_="opcion"),
                    h("div", numero("orilla", "Orilla (cm)", value="0.5", min=0, max=3, step="0.1"), numero("espacio", "Separación (cm)", value="0.3", min=0, max=3, step="0.1"), class_="dos"),
                    t.papel_grande(), h("button", "Guardar en PDF", type="button", id="bajar", disabled=True)), class_="r"),
                 t.imprimir()],
                h("div", h("div", h("label", "Alto (cm)", h("input", type="number", id="f-alto", min=0.5, step="0.1", inputmode="decimal")),
                    h("label", "Ancho (cm)", h("input", type="number", id="f-ancho", min=0.5, step="0.1", inputmode="decimal")), class_="dos"),
                  h("button", "Todas a este tamaño", type="button", id="f-todas"),
                  h("label", "Copias de esta", h("input", type="number", id="f-copias", min=1, max=500, inputmode="numeric", placeholder="1")),
                  h("div", h("button", "Girar 90°", type="button", id="f-girar", class_="enlace"), h("button", "Foto completa", type="button", id="f-entera", class_="enlace", hidden=True), h("button", "Quitar", type="button", id="f-quitar", class_="enlace"), h("button", "Listo", type="button", id="f-listo"), class_="pie-menu"),
                  id="menu-foto", role="dialog", aria_label="Esta foto", hidden=True), data_tarifas=json.dumps(t.tarifas(self.p.tarifas()))),
            sesion=sesion, clase="de-hoja", guiones=("hoja.js",), al_lado=al_lado, entera=not al_lado)

    # -- toppers y figuras -----------------------------------------------------------------

    def topper(self, sesion, con_ia: bool, quedan: int, con_google: bool = False, al_lado: bool = False) -> Html:
        """Rehace el topper de una foto: cada figura suelta, con el nombre y los años nuevos. La IA solo saca las figuras; las letras las pone el panel."""
        return self.m.pagina(
            "topper", "Imágenes", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), t.taller(
                "topper",
                [h("button", h("canvas", id="original", width=1, height=1), type="button", id="foto-topper", class_="mini", aria_label="Recortar la foto", hidden=True),
                 t.agregar("Poner foto", "image/*"), h("ul", id="piezas")],
                [h("p", id="problema", class_="malo", role="alert"), _ocupado(), h("div", id="hojas", class_="hojas"),
                 h("div", h("button", icono("topper"), h("span", h("b", "Sacar las figuras de la foto"), h("small", f"Quedan {quedan} imágenes gratis hoy." if con_ia else "La IA todavía no está conectada.", id="quedan")), type="button", id="empezar", hidden=True),
                   h("button", icono("buscar"), h("span", h("b", "Buscar esta imagen en Google"), h("small", "Sale la original, más nítida.")), type="button", id="lens", disabled=True),
                   con_google and h("button", icono("imagen"), h("span", h("b", "Ver parecidas aquí")), type="button", id="parecidas"),
                   h("div", h("input", id="personaje", maxlength=80, autocomplete="off", placeholder="O buscá por nombre: Bluey", aria_label="Nombre del personaje"),
                     h("a", "Buscar", href="https://www.google.com/search?udm=2", target="google", id="google", class_="boton"), class_="pedir"),
                   h("small", "Copiá la que te guste y pegala aquí con Ctrl + V."), h("div", id="halladas", class_="muestras"), class_="inicio", id="inicio")],
                [csrf(sesion),
                 h("div", h("input", name="nombre", maxlength=30, autocomplete="off", placeholder="Nombre", aria_label="Nombre"), h("input", name="edad", maxlength=6, autocomplete="off", placeholder="Años", aria_label="Años"),
                   t.papel(), t.mas(
                     h("p", id="resumen", role="status", class_="tenue"),
                     h("div", h("label", "Ancho de todo (cm)", h("input", type="number", name="ancho", value=14, min=4, max=40, step="0.5")),
                       h("label", "Cuántos juegos", h("input", type="number", name="copias", value=1, min=1, max=50)), class_="dos"),
                     h("small", "Pastel de 15 a 18 cm: 12 a 14. De 20 a 22: 15 a 17."),
                     h("fieldset", h("legend", "Letra"), h("div", (h("label", h("input", type="radio", name="letra", value=v, checked=v == "pacifico"), h("span", "Valentina", class_=f"l-{v}")) for v in LETRAS), class_="elegibles")),
                     h("div", h("label", "Color del nombre", h("input", type="color", name="color_nombre", value="#7b3fb5")),
                       h("label", "Color del número", h("input", type="color", name="color_edad", value="#d4a017")), class_="dos"),
                     h("fieldset", h("legend", "Las figuras"),
                       h("div", h("button", "Sacarlas otra vez", type="button", id="sacar", disabled=not con_ia), con_ia and h("button", "Todas pegadas", type="button", id="juntas"),
                         h("button", "Ya tiene fondo blanco", type="button", id="blanca"), h("button", "Buscar otra", type="button", id="otra-imagen"), class_="botones"),
                       h("label", h("input", type="checkbox", name="clara"), "La figura es blanca o muy clara", class_="opcion")),
                     con_ia and h("div", h("label", "Pedir un dibujo nuevo", h("input", name="crear", maxlength=300, autocomplete="off", placeholder="Un astronauta bebé con un cohete")),
                                  h("button", "Dibujar", type="button", id="dibujar"), class_="pedir"),
                     h("label", "Orilla blanca (cm)", h("input", type="number", name="orilla", value="0.25", min=0, max=1, step="0.05")),
                     t.papel_grande(), h("button", "Guardar en PDF", type="button", id="bajar", disabled=True)), class_="r"),
                 t.imprimir()],
                data_hoja=url("hoja.js"), data_letras=" ".join(url(f"{n}.woff2") for n in LETRAS), data_ia=con_ia or None),
            sesion=sesion, clase="de-hoja", guiones=("topper.js",), al_lado=al_lado, entera=not al_lado)

    def texto(self, sesion, con_ia: bool, previo: str = "", aviso=None, al_lado: bool = False) -> Html:
        """La foto a un lado y el documento ya armado al otro. Se corrige ahí mismo, o se le pide el cambio con palabras."""
        def escoger(nombre, etiqueta, opciones, elegida):
            return h("select", (h("option", n, value=v, selected=v == elegida) for v, n in opciones), name=nombre, aria_label=etiqueta)
        return self.m.pagina(
            "texto", "Documento", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), t.taller(
                "texto",
                [h("ul", id="piezas"), t.agregar("Sumar foto", "image/*", id=None)],
                [h("textarea", previo, name="texto", hidden=True, aria_label="Texto"), oculto(estilo="", tamano="12"),
                 h("div", h("button", "A−", type="button", id="menos", aria_label="Letra más pequeña"), h("button", "A+", type="button", id="mas", aria_label="Letra más grande"),
                   escoger("letra", "Letra", ((x, x) for x in LETRAS_DOC), "Arial"), escoger("papel", "Papel", t.PAPELES[:4], "carta"),
                   t.seg("ancho", (("real", "Tamaño real"), ("grande", "Ampliada")), "real", id="ancho-cedula", hidden=True),
                   h("button", "Deshacer", type="button", id="deshacer", class_="enlace", hidden=True),
                   t.seg("modo", (("orden", "Ordenado"), ("copia", "Solo copiar")), "orden", id="modos"), class_="vestido si-listo"),
                 h("p", id="problema", class_="malo", role="alert"), h("div", id="ojo", class_="pregunta si-listo"),
                 h("label", icono("documento"), h("b", "Poné las fotos"), h("small", "La hoja escrita, la cédula por los dos lados, el título. Se arma solo."),
                   h("input", type="file", accept="image/*", multiple=True, class_="archivos"), class_="soltar grande si-vacio"),
                 _ocupado(),
                 h("div", h("div", id="papel", class_="papel", contenteditable="true", role="textbox", aria_multiline="true", aria_label="Hoja para corregir", spellcheck="true", lang="es"), h("div", id="sumadas"), id="mesa-papel", class_="si-listo"),
                 h("div", id="fotos", class_="fotos-texto", hidden=True)],
                [csrf(sesion),
                 con_ia and h("div", h("input", id="orden", maxlength=1000, autocomplete="off", placeholder="Constancia de trabajo para Ana Ruiz, cajera en la tienda desde 2021", aria_label="Qué documento necesitás o qué le cambio"),
                              h("button", "Hacerlo", type="button", id="cambiar"), class_="pedir"),
                 h("div", h("button", "Bajar Word"), t.imprimir(), class_="r-word si-listo")],
                method="post", action="/panel/texto" + ("?al-lado=1" if al_lado else ""), data_estado="vacio", data_ia=con_ia or None, data_hoja=url("hoja.js"), data_armado=url("armado.js"), data_basico=json.dumps(BASICO)),
            sesion=sesion, aviso=aviso, clase="de-hoja", guiones=("texto.js",), al_lado=al_lado, entera=not al_lado)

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
