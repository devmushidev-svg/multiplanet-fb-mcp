"""Las pantallas de los chats de WhatsApp. Solo del dueño. Muestran y ordenan: ninguna le escribe a un cliente."""

from __future__ import annotations

from datetime import timedelta

from .chats import AREAS, CLASES, NOMBRE_TIPO, TEMAS, Chats
from .datos import desde_iso, hora_12
from .html import Html, h
from .marco import Marco, csrf, dibujo, enlace_hoja, icono, nota, oculto, vacio
from .pedidos import TIPOS, mostrar_telefono


def _espera(minutos: float) -> str:
    if minutos < 60:
        return f"{max(1, round(minutos))} min"
    if minutos < 60 * 24:
        return f"{int(minutos // 60)} h"
    dias = int(minutos // 1440)
    return "1 día" if dias == 1 else f"{dias} días"


class VistasChats:
    def __init__(self, chats: Chats, marco: Marco, con_agente: bool):
        self.c, self.m, self.con_agente = chats, marco, con_agente

    # -- piezas ----------------------------------------------------------------------------

    def _linea(self, c: dict) -> str:
        """Tigo o Claro, solo si hay más de una."""
        return (c["linea_nombre"] or mostrar_telefono(c["linea_telefono"])) if len(self.c.lineas()) > 1 else ""

    @staticmethod
    def _vista_previa(c: dict) -> str:
        if c["borrado"]:
            return "Mensaje borrado"
        texto = " ".join(c["texto"].split())
        return ("Vos: " if c["mio"] else "") + (texto if c["tipo"] == "text" else ": ".join(filter(None, (NOMBRE_TIPO.get(c["tipo"], "Mensaje"), texto))))

    def fila(self, c: dict, esperando: bool = False, elegido: int | None = None) -> Html:
        minutos = (self.c.reloj() - desde_iso(c["cuando"])).total_seconds() / 60
        linea = self._linea(c)
        return h("a", h("b", c["titulo"]), h("time", _espera(minutos) if esperando else self._cuando(c["cuando"])),
                 h("p", self._vista_previa(c)), linea and h("small", linea),
                 href=f"/panel/chats/{c['id']}", class_="fila-chat" + (" espera-respuesta" if esperando else ""),
                 aria_current="true" if c["id"] == elegido else None)

    def _cuando(self, momento: str) -> str:
        d = desde_iso(momento).astimezone(self.c.tz)
        dia = self.m.dia(d)
        return hora_12(f"{d:%H:%M}") if dia == "hoy" else dia

    def propuesta(self, sesion, p: dict, en_chat: bool = False) -> Html:
        fotos = self.c.fotos_de(p["chat_id"], p["mensajes"], 1) if p["mensajes"] else []
        cuando = p["dia"] and self.m.dia(self.c.reloj().astimezone(self.c.tz).replace(
            year=int(p["dia"][:4]), day=1, month=int(p["dia"][5:7])).replace(day=int(p["dia"][8:])))
        return h("article",
                 h("img", src=f"/panel/chats/foto/{fotos[0]}?m=1", alt="Foto que mandó el cliente", loading="lazy", class_="muestra") if fotos
                 else dibujo(p["tipo"]),
                 h("div", h("h3", TIPOS[p["tipo"]][0]), h("p", p["detalle"]),
                   h("p", not en_chat and h("a", p["titulo"], href=f"/panel/chats/{p['chat_id']}", class_="et"),
                     cuando and h("span", "Para ", cuando + (f", {hora_12(p['hora'])}" if p["hora"] else ""), class_="et falta"), class_="marcas")),
                 h("div", h("a", "Anotar pedido", href=f"/panel/pedidos/nuevo?propuesta={p['id']}", class_="boton principal"),
                   h("form", csrf(sesion), oculto(que="descartar", propuesta=p["id"]), h("button", "No es pedido", class_="enlace"),
                     method="post", action=f"/panel/chats/{p['chat_id']}", data_una_vez=True), class_="botones"),
                 class_="propuesta")

    def cuantos_esperan(self) -> int:
        return len(self.c.sin_responder())

    def esperando(self, limite: int = 5) -> Html | None:
        """El aviso para la pantalla de inicio."""
        filas = self.c.sin_responder()
        return h("section", h("h2", h("a", "Esperan respuesta", href="/panel/chats"), h("small", len(filas))),
                 h("div", (self.fila(c, True) for c in filas[:limite]), class_="filas-chat")) if filas else None

    # -- la lista y las tres columnas ------------------------------------------------------

    def _buzon(self, sesion, q: str = "", elegido: int | None = None) -> Html:
        """La columna de la izquierda: primero quien espera."""
        recientes, faltan = self.c.recientes(q), self.c.sin_responder()
        ids, pedidos = {c["id"] for c in faltan}, self.c.propuestas()
        otros = [c for c in recientes if c["id"] not in ids]
        titulo = "Chats" if q or not faltan else f"{len(faltan)} {'espera' if len(faltan) == 1 else 'esperan'} respuesta"
        return h("div", h("h1", titulo), self.m.partes("chats", sesion),
                 h("form", h("input", type="search", name="q", value=q, placeholder="Nombre, teléfono o texto", aria_label="Buscar en los chats"),
                   h("button", icono("buscar"), aria_label="Buscar"), method="get", action="/panel/chats", class_="buscador", role="search"),
                 q and h("p", f"{len(recientes)} con «{q}». ", h("a", "Ver todos", href="/panel/chats"), class_="tenue") or
                 h("div", (self.fila(c, True, elegido) for c in faltan), class_="filas-chat"),
                 pedidos and not q and h("section", h("h2", "Pedidos que encontré", h("small", len(pedidos))), h("div", (
                     h("a", h("b", TIPOS[p["tipo"]][0]), h("p", p["detalle"]), h("small", p["titulo"]), href=f"/panel/chats/{p['chat_id']}",
                       class_="fila-chat") for p in pedidos), class_="filas-chat")),
                 h("section", not q and (faltan or pedidos) and h("h2", "Los demás"),
                   h("div", (self.fila(c, False, elegido) for c in (recientes if q else otros)), class_="filas-chat")),
                 class_="buzon")

    def lista(self, sesion, q: str = "", aviso=None) -> Html:
        recientes, conectado = self.c.recientes(), self.c.conectado()
        aviso = aviso or self._problema()
        if not recientes:
            return self.m.pagina(
                "chats", "Chats", vacio(
                    "Conectado. Todavía no llega ningún mensaje." if conectado else "Todavía no hay ninguna línea conectada.",
                    h("p", "Los chats viejos pueden tardar unas horas en llegar." if conectado else
                      "Al conectarla, aquí vas a ver quién espera respuesta, los pedidos que aparecen en los chats y qué podrían mejorar."),
                    h("a", "Ver la conexión" if conectado else "Conectar WhatsApp", href="/panel/chats/conexion", class_="boton principal"),
                    dibujo="chats"), sesion=sesion, aviso=aviso)
        primero = None if q else self.c.chat((self.c.sin_responder() or recientes)[0]["id"])
        return self.m.pagina(  # en la compu se ve de una vez el que más espera; en el celular, solo la lista
            "chats", "Chats", self._buzon(sesion, q, primero and primero["id"]),
            self._conversacion(sesion, primero) if primero else h("div", vacio("Elegí un chat de la lista.", dibujo="chats"), class_="conversa"),
            primero and self._al_lado(sesion, primero), sesion=sesion, aviso=aviso, clase="mesa", entera=True)

    def _problema(self):
        if falla := self.c.ajuste("falla"):
            return ("ojo", falla, h("p", h("a", "Ver la conexión", href="/panel/chats/conexion")))
        caidas = [x["nombre"] or mostrar_telefono(x["telefono"]) or "una línea" for x in self.c.lineas()
                  if x["estado"] in ("disconnected", "banned", "sin recibir")] if self.c.conectado() else []
        return ("ojo", f"No están llegando mensajes de {' ni de '.join(caidas)}.",
                h("p", h("a", "Ver la conexión", href="/panel/chats/conexion"))) if caidas else None

    # -- un chat ---------------------------------------------------------------------------

    def _burbuja(self, m: dict) -> Html:
        hora = hora_12(f"{desde_iso(m['cuando']).astimezone(self.c.tz):%H:%M}")
        if m["borrado"]:
            dentro = h("p", "Borró este mensaje", class_="aparte")
        else:
            foto = m["foto"] and self._foto(m)
            que = NOMBRE_TIPO.get(m["tipo"], "Mensaje")
            if m["tipo"] == "document":
                que += f" de {m['paginas']} {'página' if m['paginas'] == 1 else 'páginas'}" if m["paginas"] else {
                    "pendiente": ", bajando", "perdida": " que no se pudo leer"}.get(m["archivo"], "")
            if m["tipo"] == "image" and not foto:
                que = {"pendiente": "Foto, bajando…", "borrada": "Foto (se borró a los 90 días)"}.get(m["archivo"], "Foto que no se pudo bajar")
            dentro = [m["anuncio"] and h("p", f"Vino por el anuncio «{m['anuncio']}»", class_="aparte"), foto,
                      (m["tipo"] == "document" or m["tipo"] != "text" and not foto) and h("p", que, m["nombre_archivo"] and f": {m['nombre_archivo']}", class_="aparte"),
                      m["contenido"] and h("details", h("summary", "Lo que dice"), h("p", m["contenido"][:3000]), class_="dice"),
                      m["texto"] and h("p", m["texto"])]
        return h("li", dentro, h("small", hora, bool(m["editado"] and not m["borrado"]) and " · editado"), class_="mio" if m["mio"] else "suyo")

    @staticmethod
    def _foto(m: dict) -> Html:
        """La foto y, en la esquina, la casilla para escogerla."""
        ruta = f"/panel/chats/foto/{m['foto']}"
        return h("span", h("a", h("img", src=ruta + "?m=1", alt="Foto del chat", loading="lazy"), href=ruta, target="_blank"),
                 h("label", h("input", type="checkbox", value=ruta, class_="escoge"), h("span", "Escoger esta foto", class_="oculto"), class_="casilla solo-js"), class_="foto-chat")

    def _grupos(self, mensajes: list[dict]) -> list[list[dict]]:
        """Junta las fotos que alguien mandó seguidas, como hace WhatsApp: misma persona, sin texto y con menos de 10 minutos entre una y otra."""
        def sola(m):
            return m["foto"] and not m["borrado"] and not m["texto"] and not m["anuncio"]
        r: list[list[dict]] = []
        for m in mensajes:
            antes = r[-1][-1] if r else None
            if antes and sola(m) and sola(antes) and m["mio"] == antes["mio"] and desde_iso(m["cuando"]) - desde_iso(antes["cuando"]) < timedelta(minutes=10) and (
                    self._fecha(m) == self._fecha(antes)):
                r[-1].append(m)
            else:
                r.append([m])
        return r

    def _fecha(self, m: dict):
        return desde_iso(m["cuando"]).astimezone(self.c.tz).date()

    def _album(self, grupo: list[dict]) -> Html:
        hora = hora_12(f"{desde_iso(grupo[-1]['cuando']).astimezone(self.c.tz):%H:%M}")
        return h("li", h("div", map(self._foto, grupo), class_="fotos-juntas"),
                 h("div", h("small", f"{len(grupo)} fotos, {hora}"), h("button", f"Escoger las {len(grupo)}", type="button", class_="enlace todas solo-js"), class_="pie-album"),
                 class_="album " + ("mio" if grupo[0]["mio"] else "suyo"))

    def _conversacion(self, sesion, c: dict) -> Html:
        cuerpo, dia = [], None
        for grupo in self._grupos(c["mensajes"]):
            m = grupo[0]
            d = desde_iso(m["cuando"]).astimezone(self.c.tz)
            if d.date() != dia:
                dia = d.date()
                cuerpo.append(h("li", self.m.dia(d).capitalize(), class_="fecha"))
            cuerpo.append(self._album(grupo) if len(grupo) > 1 else self._burbuja(m))
        espera = any(x["id"] == c["id"] for x in self.c.sin_responder())
        datos = " · ".join(filter(None, (mostrar_telefono(c["telefono"]) if c["nombre"] else "", self._linea(c))))
        return h("div",
                 h("header", h("a", icono("atras"), "Chats", href="/panel/chats", class_="volver"), h("h2", c["titulo"]), datos and h("p", datos)),
                 h("div", h("ol", cuerpo, class_="burbujas"), class_="rollo", tabindex="0", role="region", aria_label="Mensajes"),
                 h("div", h("b", role="status"), h("div", (h("a", icono(i), n, href="#", data_a=a, class_="boton") for i, n, a in (
                     ("impresion", "Armar hoja", "/panel/hoja"), ("topper", "Hacer topper", "/panel/topper"), ("documento", "Pasar a texto", "/panel/texto"),
                     ("mas", "Anotar pedido", f"/panel/pedidos/nuevo?chat={c['id']}"))), h("button", "Bajar", type="button", class_="bajar"),
                     h("button", "Quitar", type="button", class_="enlace ninguna"), class_="botones"), class_="escogidas", hidden=True),
                 h("footer", c["telefono"] and h("a", "Contestar en WhatsApp", href=f"https://wa.me/{c['telefono']}", target="_blank",
                                                 rel="noopener noreferrer", class_="boton principal"),
                   h("a", "Anotar pedido", href=f"/panel/pedidos/nuevo?chat={c['id']}#llenar", class_="boton"),
                   espera and h("form", csrf(sesion), oculto(que="ya"), h("button", "Ya está"), method="post",
                                action=f"/panel/chats/{c['id']}", data_una_vez=True)), class_="conversa")

    def _al_lado(self, sesion, c: dict) -> Html:
        """La columna de la derecha: el pedido que se encontró y todo lo que mandó, sin buscarlo entre los mensajes."""
        fotos = [m for m in reversed(c["mensajes"]) if m["foto"] and not m["borrado"]][:12]
        papeles = [m for m in reversed(c["mensajes"]) if m["tipo"] == "document" and not m["borrado"]][:12]
        # lo último que escribió, para que la hoja ya salga con las medidas o las cantidades que pidió
        dicho = "\n".join(m["texto"] for m in c["mensajes"][-12:] if not m["mio"] and not m["borrado"] and m["texto"])
        return h("aside", c["propuestas"] and h("section", h("h2", "Pedido que encontré"),
                                                h("div", (self.propuesta(sesion, p, True) for p in c["propuestas"]), class_="propuestas")),
                 h("section", h("h2", "Fotos y documentos", h("small", len(fotos) + len(papeles))),
                   fotos and h("div", map(self._foto, fotos), class_="muestras"),
                   fotos and h("p", "Marcá las que querás y abajo del chat salen las opciones.", class_="tenue solo-js"),
                   fotos and h("a", icono("impresion"), "Armar hoja con la última", href=enlace_hoja([f"/panel/chats/foto/{fotos[0]['foto']}"], dicho), class_="boton"),
                   fotos and h("a", icono("topper"), "Hacer topper con la última", href=enlace_hoja([f"/panel/chats/foto/{fotos[0]['foto']}"], a="topper"), class_="boton"),
                   papeles and h("ul", (h("li", icono("documento"), h("span", m["nombre_archivo"] or "Documento", h("small", " · ".join(filter(None, (
                       m["paginas"] and f"{m['paginas']} {'página' if m['paginas'] == 1 else 'páginas'}", self._cuando(m["cuando"]))))),
                                                          m["contenido"] and h("a", "Editar el texto", href=f"/panel/texto?mensaje={m['id']}")))
                       for m in papeles), class_="papeles"),
                   not fotos and not papeles and h("p", "No ha mandado ninguno que se pueda ver.", class_="tenue"), class_="mandado"), class_="ficha-chat")

    def chat(self, sesion, c: dict, aviso=None) -> Html:
        return self.m.pagina("chats", c["titulo"], self._buzon(sesion, "", c["id"]), self._conversacion(sesion, c), self._al_lado(sesion, c),
                             sesion=sesion, aviso=aviso, clase="mesa un-chat", entera=True)

    # -- lo aprendido ----------------------------------------------------------------------

    def _idea(self, sesion, x: dict) -> Html:
        def boton(texto, estado, clase=None):
            return h("form", csrf(sesion), oculto(idea=x["id"], estado=estado), h("button", texto, class_=clase), method="post",
                     action="/panel/chats/aprendido", data_una_vez=True)
        n = len(x["chats"])
        return h("article", h("p", h("span", CLASES[x["clase"]], class_=f"et c-{x['clase']}"), h("small", f"Se vio en {n} {'chat' if n == 1 else 'chats'}"),
                              class_="marcas"), h("h3", x["titulo"]), h("p", x["detalle"]),
                 x["respuesta"] and h("div", h("p", x["respuesta"], class_="globo-wa"),
                                      h("button", "Copiar respuesta", type="button", data_copiar=x["respuesta"], class_="solo-js")),
                 h("div", x["estado"] == "nueva" and boton("Guardar", "guardada", "principal"),
                   boton("No sirve" if x["estado"] == "nueva" else "Quitar", "descartada"), class_="botones"), class_="idea")

    def _accion(self, sesion, texto, clase=None, **campos) -> Html:
        return h("form", csrf(sesion), oculto(**campos), h("button", texto, class_=clase), method="post", action="/panel/chats/aprendido",
                 data_una_vez=True)

    def _costumbre(self, sesion, x: dict) -> Html:
        n = len(x["chats"])
        confirmada = x["estado"] == "confirmada"
        return h("li", h("p", x["texto"]),
                 h("p", confirmada and h("span", "Confirmado", class_="et listo"), h("small", f"Se vio en {n} {'chat' if n == 1 else 'chats'}"), class_="marcas"),
                 h("div", not confirmada and self._accion(sesion, "Así es", None, que="costumbre", costumbre=x["id"], estado="confirmada"),
                   self._accion(sesion, "No es así", "enlace", que="costumbre", costumbre=x["id"], estado="quitada"), class_="botones"),
                 h("details", h("summary", "Corregir"), h(
                     "form", csrf(sesion), oculto(que="costumbre", costumbre=x["id"], estado="confirmada"),
                     h("label", "Cómo es de verdad", h("textarea", x["texto"], name="texto", rows=3, maxlength=400, required=True)),
                     h("button", "Guardar", class_="principal"), method="post", action="/panel/chats/aprendido", class_="ficha", data_una_vez=True)))

    def _progreso(self, sesion) -> Html | None:
        """Mientras aprende: por dónde va y qué falta para que pueda proponer."""
        a = self.c.aprendizaje()
        if self.c.propone():
            return None
        if a["listo"]:
            return h("section", dibujo("bien"), h("div", h("h2", "Ya leyó todo el historial"),
                     h("p", "Revisá si entendió bien cómo trabajan. Cuando estés conforme, dale permiso de proponer pedidos e ideas."),
                     self._accion(sesion, "Ya puede proponer", "principal", que="proponer")), class_="aprendiendo ya")
        dice = ("Todavía están llegando los chats viejos." if a["llegando"] else f"Va por {a['leidos']} de {a['total']} mensajes." if self.con_agente
                else "El agente que lee los chats funciona con el panel completo.")
        return h("section", dibujo("chats"),
                 h("div", h("h2", "Primero está aprendiendo"),
                   h("p", dice, " Hasta que lea todo el historial no propone pedidos ni ideas."),
                   h("meter", f"{a['leidos']} de {a['total']}", min=0, max=max(a["total"], 1), value=a["leidos"], aria_label="Mensajes leídos"),
                   self.con_agente and h("p", h("a", "Ver el agente", href="/panel/agentes#atencion"))), class_="aprendiendo")

    def _asi_trabajan(self, sesion) -> Html | None:
        todas = self.c.costumbres()
        return h("section", h("h2", "Así entendí que trabajan", h("small", len(todas))), h("div", (
            h("div", h("h3", nombre), h("ul", (self._costumbre(sesion, x) for x in todas if x["area"] == area), class_="costumbres"))
            for area, nombre in AREAS.items() if any(x["area"] == area for x in todas)), class_="areas")) if todas else None

    def aprendido(self, sesion, aviso=None) -> Html:
        n, temas = self.c.numeros(), self.c.temas()
        nuevas, guardadas = self.c.ideas("nueva"), self.c.ideas("guardada")
        mayor = max((x for _, x in temas), default=1)
        por_leer = self.c.cuantos_por_leer()
        falta = por_leer > 0 and (f"{por_leer} chats por leer. " + ("Los lee el agente de atención cuando entra." if self.con_agente else
                                                                "El agente que los lee funciona con el panel completo."))
        if not n["mensajes"]:
            cuerpo = [vacio("Aquí va lo que se aprende de los chats.", h("p", "Primero hay que conectar una línea."),
                            h("a", "Conectar WhatsApp", href="/panel/chats/conexion", class_="boton principal"), dibujo="regla")]
        else:
            cuerpo = [
                self._progreso(sesion), self._asi_trabajan(sesion),
                h("dl", h("div", h("dd", _espera(n["respuesta"]) if n["respuesta"] is not None else "—"), h("dt", "tardan normalmente en contestar, de 7 a. m. a 6 p. m.")),
                  h("div", h("dd", n["clientes"]), h("dt", "clientes escribieron en 30 días")),
                  h("div", h("dd", self.c.se_enfriaron()), h("dt", "preguntaron y no siguieron")),
                  h("div", h("dd", n["fotos"]), h("dt", "fotos y ", n["documentos"], " documento guardados" if n["documentos"] == 1 else " documentos guardados")), class_="cifras"),
                falta and self.c.propone() and h("p", falta, self.con_agente and h("a", "Ver el agente", href="/panel/agentes#atencion"), class_="tenue"),
                h("section", h("h2", "Ideas nuevas", h("small", len(nuevas))), h("div", (self._idea(sesion, x) for x in nuevas), class_="ideas"))
                if nuevas else None,
                temas and h("section", h("h2", "Qué piden"), h("p", "Clientes distintos en 90 días.", class_="tenue"), h("ul", (
                    h("li", h("span", TEMAS.get(t, t)), h("meter", str(x), min=0, max=mayor, value=x), h("b", x)) for t, x in temas), class_="barras")),
                guardadas and h("section", h("h2", "Las que guardaste", h("small", len(guardadas))),
                                h("div", (self._idea(sesion, x) for x in guardadas), class_="ideas")),
                h("details", h("summary", "Descargar o volver a aprender"),
                  h("p", h("a", "Descargar todo el historial", href="/panel/chats/historial.zip", class_="boton", download=True)),
                  h("p", "Trae los chats, las fotos, lo que dicen los documentos y cómo trabajan, sin los nombres ni teléfonos de los contactos. "
                         "Guardalo solo para vos: lo que escribió cada cliente va adentro.", class_="tenue"),
                  self.c.propone() and self._accion(sesion, "Que vuelva a solo aprender", None, que="aprender"), class_="mas")]
        return self.m.pagina("aprendido", "Lo aprendido", *cuerpo, sesion=sesion, aviso=aviso, clase="de-aprendido")

    # -- la conexión -----------------------------------------------------------------------

    def _estado_linea(self, x: dict) -> tuple[str, str]:
        if x["estado"] in ("disconnected", "banned", "sin recibir"):
            return "tarde", {"banned": "WhatsApp bloqueó este número"}.get(x["estado"], "Desconectada: volvé a conectarla en WAIA Connect")
        if x["historial"] == "llegando":
            return "haciendo", "Trayendo los chats viejos" + (f" ({x['progreso']} %)" if x["progreso"] else "")
        return "listo", {"completo": "Recibiendo. Chats viejos completos", "sin permiso": "Recibiendo solo lo nuevo",
                         "perdido": "Recibiendo. Faltó parte de los chats viejos"}.get(x["historial"], "Recibiendo")

    def conexion(self, sesion, aviso=None) -> Html:
        conectado, lineas, cuenta = self.c.conectado(), self.c.lineas(), self.c.ajuste("cuenta")
        sitio = h("a", "waiaconnect.com", href="https://waiaconnect.com", target="_blank", rel="noopener noreferrer")

        def form(que, texto, clase=None, *mas):
            return h("form", csrf(sesion), oculto(que=que), *mas, h("button", texto, class_=clase), method="post",
                     action="/panel/chats/conexion", class_="ficha", data_una_vez=True)
        pasos = h("ol",
                  h("li", h("b", "Guardá una copia de tus chats"), h("p", "En el celular de esa línea: Ajustes, Chats, Copia de seguridad.")),
                  h("li", h("b", "Abrí una cuenta en ", sitio), h("p", "Desde la compu, con Chrome. Son 14 días de prueba, sin tarjeta.")),
                  h("li", h("b", "Conectá una sola línea para empezar"),
                    h("p", "Tocá «Connect your number» y elegí «Coexistence»: así tu WhatsApp sigue funcionando igual en el celular.")),
                  h("li", h("b", "Decí que sí al historial"), h("p", "Es una sola oportunidad, y trae hasta 6 meses de chats.")),
                  h("li", h("b", "Creá una llave (API key) y pegala aquí"), h("p", "Lo demás se arma solo.")), class_="pasos-conexion")
        pegar = form("conectar", "Cambiar la llave" if conectado else "Conectar", "principal",
                     h("label", "Llave de WAIA Connect", h("input", type="password", name="llave", required=True, maxlength=300,
                                                           autocomplete="off", placeholder="wc_live_…"),
                       h("small", "Se guarda en tu servidor y no se vuelve a mostrar.")))
        estado = conectado and [
            h("ul", (h("li", h("span", h("b", x["nombre"] or mostrar_telefono(x["telefono"]) or "Línea"),
                                h("small", f" {x['chats']} chats")), h("span", dice, class_=f"et {clase}"))
                     for x in lineas for clase, dice in [self._estado_linea(x)]), class_="tarifas lineas") if lineas else
            nota("ojo", "La llave sirve, pero en WAIA Connect todavía no hay ningún número conectado."),
            cuenta and nota("ojo", "La prueba de WAIA Connect ya se venció: puede dejar de llegar lo nuevo." if cuenta == "vencida" else
                            f"La prueba de WAIA Connect está por terminar{f' ({cuenta} días)' if cuenta != 'por vencer' else ''}.")]
        return self.m.pagina(
            "conexion", "Conexión de WhatsApp", estado or [h("section", h("h2", "Cómo se conecta"), pasos), h("section", pegar)],
            conectado and h("section", h("h2", "Que salgan los nombres"),
              h("p", "WhatsApp manda los chats viejos solo con el número. Subí tu lista de contactos y el panel les pone el nombre. "
                     "En contacts.google.com: Exportar, CSV de Google. En el celular: app Contactos, Exportar (.vcf)."),
              h("form", csrf(sesion), oculto(que="agenda"),
                h("label", "Archivo de contactos", h("input", type="file", name="archivo", required=True, accept=".vcf,.csv,text/vcard,text/csv"),
                  h("small", "Solo se guardan nombres y teléfonos, en tu servidor. Al agente no le llegan.")),
                h("button", "Poner los nombres"), method="post", action="/panel/chats/conexion", enctype="multipart/form-data",
                class_="ficha", data_una_vez=True), id="nombres"),
            h("section", h("h2", "Qué hace primero"), h("p", "Lee todo el historial y anota cómo trabajan. No propone nada hasta terminar y hasta "
              "que vos le des permiso en Aprendido.")),
            h("section", h("h2", "Quién ve los mensajes"), h("ul",
              h("li", "En este panel, solo vos. Tu equipo no ve esta parte."),
              h("li", "Los mensajes pasan por WAIA Connect, la empresa que hace la conexión con WhatsApp."),
              h("li", "La IA que uses como agente de atención lee los textos, las fotos y los documentos, incluida una cédula si alguien la manda. "
                      "No le llegan el nombre ni el teléfono del contacto, pero sí lo que el cliente escriba y lo que diga el documento. Los números de 9 cifras o más van tapados."),
              h("li", "Las fotos y el texto de los documentos se borran a los 90 días; los mensajes, al año. Las notas de voz no se escuchan."),
              h("li", "Desde aquí no sale ningún mensaje. Contestar sigue siendo en tu WhatsApp."), class_="lista-simple")),
            h("section", h("h2", "Para que WhatsApp no te bloquee"), h("ul",
              h("li", "Empezá con la línea que menos te dolería perder y esperá unas semanas antes de conectar la otra."),
              h("li", "No mandés mensajes masivos ni a gente que no te ha escrito."),
              h("li", "No instalés extensiones que lean WhatsApp Web ni apps como WhatsApp Plus o GB."),
              h("li", "El riesgo así es bajo, pero no es cero: los bloqueos los decide WhatsApp."), class_="lista-simple")),
            conectado and h("details", h("summary", "Cambiar la llave"), pegar, class_="mas"),
            (conectado or lineas) and h(
                "details", h("summary", "Desconectar o borrar"),
                conectado and form("desconectar", "Dejar de recibir mensajes"),
                form("borrar", "Borrar todos los chats de aquí", "peligro",
                     h("label", h("input", type="checkbox", name="seguro", value="1", required=True),
                       "Sí, borrar los chats, las fotos y las ideas del panel. En tu WhatsApp no se borra nada.", class_="opcion")),
                class_="mas"),
            sesion=sesion, aviso=aviso or (self._problema() if self.c.ajuste("falla") else None), clase="angosta")

    # -- para anotar un pedido -------------------------------------------------------------

    def prellenar(self, chat: dict, p: dict | None) -> dict:
        """Lo que ya se sabe, puesto en el formulario de pedidos. Una persona lo revisa y lo guarda."""
        v = {"cliente": chat["nombre"], "telefono": mostrar_telefono(chat["telefono"]) if chat["telefono"] else "", "chat": chat["id"],
             "fotos_chat": self.c.fotos_de(chat["id"], p["mensajes"] if p else [])}
        if not p:  # lo que escribió el cliente desde el último día que habló, para no copiarlo a mano
            suyos = [m for m in chat["mensajes"] if not m["mio"] and not m["borrado"] and m["texto"]]
            v["detalle"] = "\n".join(m["texto"] for m in suyos[-12:] if desde_iso(suyos[-1]["cuando"]) - desde_iso(m["cuando"]) < timedelta(hours=12))[-1900:]
        if p:
            hoy = self.c.reloj().astimezone(self.c.tz).date()
            cuando = {hoy.isoformat(): "hoy", (hoy + timedelta(days=1)).isoformat(): "manana"}.get(p["dia"], "otro" if p["dia"] else "")
            v |= {"propuesta": p["id"], "tipo": p["tipo"], "detalle": p["detalle"], "cuando": cuando, "dia": p["dia"], "hora": p["hora"],
                  **{f"d_{p['tipo']}_{k}": x for k, x in p["datos"].items()}}
        return v
