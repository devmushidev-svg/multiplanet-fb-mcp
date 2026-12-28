"""Las pantallas de quien atiende: el tablero de trabajos, armar hojas para imprimir y las respuestas listas. Nada usa IA ni sale a internet."""

from __future__ import annotations

import re

from . import pedidos as reglas
from .archivos import LETRAS, url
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

    # -- toppers y figuras -----------------------------------------------------------------

    def topper(self, sesion, con_ia: bool, quedan: int, con_google: bool = False) -> Html:
        """Rehace el topper de una foto: cada figura suelta, con el nombre y los años nuevos. La IA solo saca las figuras; las letras las pone el panel."""
        return self.m.pagina(
            "topper", "Toppers y figuras", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "form", csrf(sesion),
                h("div",
                  h("label", h("span", icono("publicaciones"), "Foto que mandó el cliente"), h("small", "Pegala con Ctrl + V, arrastrala o tocá para elegirla."),
                    h("input", type="file", id="archivos", accept="image/*"), class_="soltar"),
                  h("div", h("canvas", id="original", width=1, height=1), h("div", h("button", icono("topper"), "Sacar las figuras", type="button", id="sacar", class_="principal", disabled=not con_ia),
                    con_ia and h("button", "Sacarlas juntas, como en la foto", type="button", id="juntas"),
                    h("button", "Ya tiene fondo blanco", type="button", id="blanca"),
                    h("p", f"Quedan {quedan} imágenes gratis hoy." if con_ia else "La IA todavía no está conectada. Con una imagen de fondo blanco sí se puede.", class_="tenue", id="quedan")),
                    class_="foto-topper", id="foto-topper", hidden=True),
                  h("details", h("summary", "Buscar la imagen oficial"),
                    h("div", h("label", "Personaje", h("input", id="personaje", maxlength=80, autocomplete="off", placeholder="Nombre del personaje")),
                      h("div", h("a", icono("buscar"), "Google Imágenes", href="https://www.google.com/search?udm=2", target="_blank", rel="noopener noreferrer", id="google", class_="boton"),
                        con_google and h("button", "Buscar por la foto", type="button", id="parecidas"), class_="botones"), class_="ficha"),
                    h("div", id="halladas", class_="muestras"),
                    h("p", "En la imagen que te guste: clic derecho, «Copiar imagen», y pegala aquí con Ctrl + V. Si tiene fondo blanco, tocá «Ya tiene fondo blanco».", class_="tenue"),
                    class_="mas", id="oficial"),
                  con_ia and h("details", h("summary", "O pedir un dibujo nuevo"), h("label", "¿Qué dibujo?", h("input", name="crear", maxlength=300, autocomplete="off",
                                                                                                         placeholder="Un astronauta bebé con un cohete")),
                               h("button", "Dibujar", type="button", id="dibujar"), class_="mas"),
                  h("p", id="problema", class_="malo", role="alert"),
                  h("div", h("label", "Nombre", h("input", name="nombre", maxlength=30, autocomplete="off")), h("label", "Años o número", h("input", name="edad", maxlength=6, autocomplete="off")), class_="dos"),
                  h("fieldset", h("legend", "Letra"), h("div", (h("label", h("input", type="radio", name="letra", value=v, checked=v == "pacifico"), h("span", n, class_=f"l-{v}")) for v, n in (
                      ("pacifico", "Valentina"), ("lobster", "Valentina"), ("great-vibes", "Valentina"), ("fredoka", "Valentina"), ("chewy", "Valentina"), ("luckiest-guy", "Valentina"))), class_="elegibles")),
                  h("div", h("label", "Color del nombre", h("input", type="color", name="color_nombre", value="#7b3fb5")), h("label", "Color del número", h("input", type="color", name="color_edad", value="#d4a017")), class_="dos"),
                  h("label", "Ancho de todo el topper (cm)", h("input", type="number", name="ancho", value=14, min=4, max=40, step="0.5"),
                    h("small", "Para un pastel de 15 a 18 cm va bien de 12 a 14; para uno de 20 a 22, de 15 a 17.")),
                  h("ul", id="piezas", class_="fotos-hoja"),
                  h("details", h("summary", "Más opciones"),
                    h("fieldset", h("legend", "Papel"), h("div", (h("label", h("input", type="radio", name="papel", value=v, checked=v == "carta"), h("span", n)) for v, n in PAPELES), class_="elegibles")),
                    h("div", h("label", "Orilla blanca (cm)", h("input", type="number", name="orilla", value="0.25", min=0, max=1, step="0.05")),
                      h("label", "Cuántos toppers", h("input", type="number", name="copias", value=1, min=1, max=50)), class_="dos"),
                    h("label", h("input", type="checkbox", name="clara"), "La figura es blanca o muy clara (limpiar menos)", class_="opcion"), class_="mas"),
                  class_="controles"),
                h("div", h("p", "Aquí vas a ver las piezas acomodadas.", id="resumen", role="status"), h("div", id="hojas", class_="hojas"),
                  h("div", h("button", icono("impresion"), "Imprimir", type="button", id="imprimir", class_="principal", disabled=True), h("button", "Bajar PDF", type="button", id="bajar", disabled=True),
                    h("a", "Anotar pedido", href="/panel/pedidos/nuevo?tipo=topper", id="anotar", class_="boton"), class_="botones"),
                  h("p", "Cada pieza sale suelta, con su orilla para recortar. Imprimí a escala 100 %.", class_="tenue"), class_="vista-hoja"),
                class_="armar", id="topper", data_hoja=url("hoja.js"), data_letras=" ".join(url(f"{n}.woff2") for n in LETRAS)),
            sesion=sesion, clase="de-hoja", guiones=("topper.js",))

    def texto(self, sesion, con_ia: bool, previo: str = "", aviso=None) -> Html:
        return self.m.pagina(
            "texto", "Foto a texto", h("noscript", h("p", "Esta pantalla necesita JavaScript.")), h(
                "form", csrf(sesion),
                h("div", h("label", h("span", icono("documento"), "Fotos de la hoja"), h("small", "Pegalas con Ctrl + V, arrastralas o tocá para elegirlas. Se leen en orden."),
                           h("input", type="file", id="archivos", accept="image/*", multiple=True), class_="soltar"),
                  h("p", id="problema", class_="malo", role="alert"), h("div", id="fotos", class_="fotos-texto"), class_="controles"),
                h("div", h("p", id="estado", role="status", class_="tenue"),
                  h("label", "Texto", h("textarea", previo, name="texto", rows=22, maxlength=100000, spellcheck="true", lang="es")),
                  h("label", h("input", type="checkbox", name="titulo", value="1"), "El primer renglón es el título", class_="opcion"),
                  h("div", h("button", "Bajar Word", class_="principal"), h("button", icono("impresion"), "Imprimir o guardar PDF", type="button", id="imprimir"),
                    h("button", "Copiar", type="button", id="copiar"), class_="botones"), class_="vista-hoja"),
                class_="armar", id="texto", method="post", action="/panel/texto", data_ia=con_ia or None),
            sesion=sesion, aviso=aviso, clase="de-hoja", guiones=("texto.js",))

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
            h("section", h("h2", "Qué se manda"), h("p", "La foto que alguien elija para sacar figuras o pasar a texto, y lo que escribió el cliente al anotar un pedido desde su chat. No van su "
                                                        "nombre de contacto ni su teléfono. Cloudflare dice que no lo guarda ni entrena con eso. "
                                                        "No uses fotos donde salgan niños.")),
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
