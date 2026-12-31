"""Las pantallas de publicaciones, agentes y productos (HTML). Solo muestran: las reglas están en datos.py."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from statistics import median

from . import oficina
from .cola import NOMBRE_TIPO, OPCIONALES, ROLES, Cola, se_puede_reintentar
from .cola import nombre as nombre_agente
from .datos import CORREGIBLES, DIAS_LARGOS, ESTADOS, MAX_TEXTO, MESES, PAGINAS, Almacen, desde_iso, hora_12
from .html import Html, h
from .ia import saludar
from .marco import DIAS, Marco, csrf, dibujo, icono, nota, oculto, vacio
from .pedidos import Pedidos
from .precios import mostrar
from .vistas_chats import VistasChats
from .vistas_pedidos import VistasPedidos

NOMBRE_ESTADO = {
    "borrador": "Lo están haciendo", "pendiente": "Por aprobar", "aprobado": "Aprobada", "publicando": "Publicando",
    "publicado": "Publicada", "fallido": "No salió", "desconocido": "Revisá si salió", "rechazado": "Rechazada",
}
NOMBRE_TAREA = {"lista": "Esperando", "reservada": "En eso", "hecha": "Hecho", "fallida": "Falló",
                "cancelada": "Ya no hacía falta"}
RAZONES = ("Precio", "Foto", "Texto", "No es el momento")


class Vistas:
    def __init__(self, almacen: Almacen, cola: Cola, pedidos: Pedidos, marco: Marco, chats: VistasChats | None = None):
        self.chats = chats
        self.a, self.cola, self.p, self.m = almacen, cola, pedidos, marco
        self.fecha, self.pagina, self.boletos = marco.fecha, marco.pagina, VistasPedidos(pedidos, marco)

    # -- piezas ----------------------------------------------------------------------------

    @staticmethod
    def estado(e: str) -> Html:
        return h("span", NOMBRE_ESTADO[e], class_=f"estado e-{e}")

    @staticmethod
    def etiqueta_pagina(p: str) -> Html:
        return h("span", PAGINAS[p].removeprefix("Multiplanet "), class_=f"pag p-{p}", title=PAGINAS[p])

    @staticmethod
    def ejemplo(x: dict) -> Html:
        return h("span", "Ejemplo", class_="ejemplo") if x.get("es_ejemplo") else Html("")

    @staticmethod
    def foto(sha: str, chica: bool = True, alt: str = "") -> Html:
        return h("img", src=f"/panel/foto/{sha}" + ("?m=1" if chica else ""), alt=alt, loading="lazy")

    def cuando(self, b: dict) -> str:
        pub = b["publicacion"]
        if b["estado"] == "publicado":
            return f"Salió {self.fecha(pub['terminado'])}"
        if b["estado"] == "aprobado":
            return f"Sale {self.fecha(pub['sale'])}"
        if b["estado"] in ("fallido", "desconocido"):
            return f"Se intentó {self.fecha(pub['iniciado'])}"
        if b["estado"] == "rechazado":
            return "No se publica"
        return f"Para {self.fecha(b['programado_para'])}" if b["programado_para"] else "Sale al aprobar"

    @staticmethod
    def titulo(b: dict) -> str:
        """Las primeras palabras: «Borrador 11» no dice nada."""
        plano = " ".join((b["texto"] or "Sin texto").removeprefix("[EJEMPLO] ").split())
        return plano if len(plano) <= 48 else plano[:48].rsplit(" ", 1)[0] + "…"

    def tarjeta(self, b: dict, con_estado: bool = True) -> Html:
        marcado = b["estado"] in ("pendiente", "borrador") and not b["revision"].ok
        error = b["estado"] in ("fallido", "desconocido") and b["publicacion"]["error"]
        return h("a",
                 h("div", self.foto(b["fotos"][0]) if b["fotos"] else h("span", "Sin foto", class_="sinfoto"),
                   b["video"] and h("span", "Video", class_="es-video"), class_="marco"),
                 h("div",
                   h("div", con_estado and self.estado(b["estado"]), self.etiqueta_pagina(b["pagina"]), self.ejemplo(b),
                     class_="marcas"),
                   h("p", (b["texto"] or "(sin texto)").removeprefix("[EJEMPLO] "), class_="extracto"),
                   (marcado or error) and h("p", b["revision"].problemas[0] if marcado else error, class_="malo"),
                   h("p", self.cuando(b), class_="tenue")),
                 href=f"/panel/borradores/{b['id']}", class_="tarjeta")

    def aviso_decidido(self, sesion, aviso: tuple, b: dict) -> tuple:
        """Después de decidir ya se ve la siguiente: decir qué pasó con la anterior y dejar arrepentirse."""
        if b["estado"] == "aprobado":
            sale = b["publicacion"]["sale"]
            pronto = desde_iso(sale) - self.a.reloj() < timedelta(minutes=2)
            return aviso[0], f"{aviso[1]} Sale {'en un minuto.' if pronto else self.fecha(sale)} ", h(
                "form", csrf(sesion), oculto(version=b["version"]), h("button", "Deshacer", class_="enlace"), method="post",
                action=f"/panel/borradores/{b['id']}/deshacer")
        return aviso[0], f"{aviso[1]} ", h("a", "Verla", href=f"/panel/borradores/{b['id']}")

    # -- Hoy -------------------------------------------------------------------------------

    def oficina(self) -> dict:
        return oficina.estado(self.a, self.cola, self.p)

    def _por_aprobar(self, ids: list[int]) -> Html | None:
        """La decisión que solo puede tomar el dueño."""
        fotos = [self.foto(b["fotos"][0]) for b in self.a.listar(("pendiente",)) if b["fotos"]][:3]
        return h("section", h("h2", "Por aprobar", h("small", len(ids))), h("a", fotos and h("div", fotos, class_="muestras"), h("span", "Revisar las publicaciones"),
                                                                           href="/panel/revisar", class_="por-aprobar")) if ids else None

    def _dia(self, pedidos: list[dict], ahora: datetime) -> Html | None:
        """El día en una línea: qué se entrega y a qué hora. Cada columna son 15 minutos; la hoja de estilos pone cada cosa en su lugar."""
        con_hora = [p for p in pedidos if p["hora"] and p["dia"] == ahora.date().isoformat()]
        if not con_hora:
            return None
        empieza, ancho = max(7, min(ahora.hour - 2, 11)), 5
        en = max(0, min((ahora.hour - empieza) * 4 + ahora.minute // 15, 36))
        libres, puestos = [], []
        for p in con_hora:
            horas, minutos = map(int, p["hora"].split(":"))
            columna = max(0, min((horas - empieza) * 4 + minutos // 15, 36 - ancho))
            fila = next((i for i, hasta in enumerate(libres) if hasta <= columna), len(libres))
            if fila == 3:  # lo que no cabe está en la lista de abajo
                continue
            if fila == len(libres):
                libres.append(0)
            libres[fila] = columna + ancho
            puestos.append((p, columna, fila))
        return h("div", h("div",
                          h("div", class_=f"ya-paso n{en}"), (h("span", hora_12(f"{empieza + i:02d}:00"), class_=f"hora q{i * 4}") for i in range(9) if not -1 <= i * 4 - en <= 2 or i * 4 == en == 0),
                          (h("a", self.boletos.muestra(p), h("b", p["cliente"]), h("small", self.boletos._tarde(p) if p["cuando"] == "atrasado" else self.boletos._corto(p)),
                             href=f"/panel/pedidos/{p['id']}", class_=f"cita q{c} f{f}" + (" tarde" if p["cuando"] == "atrasado" else "")) for p, c, f in puestos),
                          h("div", h("span", hora_12(f"{ahora:%H:%M}").split(" ")[0]), class_=f"ahora n{en}"), class_=f"rejilla de{max(len(libres), 1)}"),
                 class_="dia-linea", tabindex="0", role="region", aria_label="Entregas de hoy por hora")

    def _sigue(self, sesion, p: dict) -> Html:
        return h("div", h("a", self.boletos.muestra(p), h("b", p["cliente"]), h("span", self.boletos._corto(p)), href=f"/panel/pedidos/{p['id']}"),
                 self.boletos.para(p), self.boletos.paso(sesion, p, "hoy"), class_="sigue")

    def hoy(self, sesion, aviso=None) -> Html:
        """El día en una línea, lo que sigue por hacer y, a la derecha, quién espera, qué hay que aprobar y qué salió mal."""
        malos, pedidos = self.a.listar(("fallido", "desconocido")), self.p.abiertos()
        atrasados, de_hoy = (sum(p["cuando"] == c for p in pedidos) for c in ("atrasado", "hoy"))
        ahora = self.a.reloj().astimezone(self.a.tz)
        medianoche = ahora.replace(hour=0, minute=0, second=0, microsecond=0)
        sale = [b for b in self.a.calendario(medianoche, medianoche + timedelta(days=1)) if b["estado"] in ("aprobado", "publicando", "publicado")]
        esperan = self.chats.cuantos_esperan() if self.chats else 0
        dice = ". ".join(filter(None, (
            f"{DIAS_LARGOS[ahora.weekday()].capitalize()} {ahora.day} de {MESES[ahora.month - 1]}",
            (de_hoy or atrasados) and " y ".join(filter(None, (
                de_hoy and f"{'Queda' if de_hoy == 1 else 'Quedan'} {de_hoy} {'entrega' if de_hoy == 1 else 'entregas'}",
                atrasados and f"{'hay' if de_hoy else 'Hay'} {atrasados} {'atrasado' if atrasados == 1 else 'atrasados'}"))),
            esperan and f"{esperan} {'cliente espera' if esperan == 1 else 'clientes esperan'} respuesta"))) + "."
        return self.pagina(
            "hoy", f"{saludar(ahora.hour)}, {sesion['usuario'].capitalize()}", self._dia(pedidos, ahora), h("div", h("div", h(
                "section", h("h2", "Lo que sigue", h("small", len(pedidos) or None)),
                h("div", (self._sigue(sesion, p) for p in pedidos[:8]), class_="siguen") if pedidos else
                h("p", "No hay pedidos pendientes.", class_="tenue"),
                len(pedidos) > 8 and h("a", f"Ver los {len(pedidos)}", href="/panel/pedidos", class_="boton")), class_="col"), h(
                "div", self.chats and self.chats.esperando(), self._por_aprobar(self.a.por_revisar()),
                malos and h("section", h("h2", "Esto no salió bien", h("small", len(malos))), h("div", map(self.tarjeta, malos), class_="lista")),
                sale and h("section", h("h2", "Hoy en Facebook"), h("div", map(self.tarjeta, sale), class_="lista")), class_="col"),
                class_="columnas"),
            sesion=sesion, aviso=aviso, clase="hoy", junto=h("p", dice))

    # -- Agentes ---------------------------------------------------------------------------

    def _tareas(self, sesion, tareas: list[dict]) -> Html:
        """Agrupadas por publicación, no por agente: así se ve qué pasó con cada una."""
        def fila(t: dict) -> Html:
            clase = {"hecha": "bien", "fallida": "mal"}.get(t["estado"], "")
            return h("li", h("div", h("b", NOMBRE_TIPO[t["tipo"]] + (f" ({'parte' if t['tipo'] == 'atender' else 'corrección'} "
                                                                             f"{t['vuelta'] + (t['tipo'] == 'atender')})" if t["vuelta"] else "")),
                             h("span", NOMBRE_TAREA[t["estado"]], class_=f"paso {clase}"), class_="marcas"),
                     t["error"] and h("p", t["error"], class_="malo" if t["estado"] == "fallida" else "tenue"),
                     t["estado"] in ("lista", "reservada") and h("p", "Se espera hasta ", self.fecha(t["limite"]), class_="tenue"),
                     se_puede_reintentar(t, self.cola.hoy()) and
                     self._boton_agentes(sesion, "Volver a intentar", "reintentar", tarea=t["id"]))

        grupos: dict[str, list] = {}
        for t in tareas:
            clave = {"video": "Video del día", "atender": "WhatsApp"}.get(t["tipo"]) or (
                PAGINAS[t["pagina"]] if t["pagina"] else "Para las dos páginas")
            grupos.setdefault(clave, []).append(t)
        return h("div", (h("div", h("h3", n, (b := next((t["borrador_id"] for t in g if t["borrador_id"]), None)) and
                                    h("a", "ver", href=f"/panel/borradores/{b}")), h("ol", map(fila, g), class_="pasos"))
                         for n, g in grupos.items()), class_="cadenas")

    def _boton_agentes(self, sesion, texto: str, que: str, clase: str = "", **campos) -> Html:
        return h("form", csrf(sesion), oculto(que=que, **campos), h("button", texto, class_=clase or None), method="post",
                 action="/panel/agentes", data_una_vez=True)

    def agentes(self, sesion, aviso=None, nueva: tuple[str, str] | None = None) -> Html:
        encendida, direcciones, tareas = self.cola.encendida(), self.cola.direcciones(), self.cola.tareas()
        reglas = self.a.aprendizajes()

        oficina_hoy = self.oficina()
        estados = oficina_hoy["agentes"]

        def ficha(rol: str) -> Html:
            titulo, _, hace = ROLES[rol]
            d, es_nueva, e = direcciones.get(rol), nueva and nueva[0] == rol, estados[rol]
            entro = ("Todavía no puede entrar" + (" (es opcional)." if rol in OPCIONALES else ".") if not d else
                     f"Entró por última vez {self.fecha(d['visto'])}." if d["visto"] else "Listo, pero todavía no ha entrado.")
            return h("li", h("div", h("h3", titulo), h("p", hace),
                                                   h("p", h("b", e["dice"]), e["detalle"] and f" · {e['detalle']}",
                                                     class_=f"animo {e['estado']}")),
                     h("details", h("summary", "Conectarlo" if not d else "Su conexión"), h("p", entro, class_="tenue"),
                       es_nueva and h("div", h("label", "Su dirección", h("small", "Copiala ahora: no se vuelve a mostrar. "
                                                                            "Quien la tenga puede entrar como este agente."),
                                               h("input", value=nueva[1], readonly=True)),
                                      h("button", "Copiar dirección", type="button", data_copiar=nueva[1], class_="solo-js"),
                                      class_="nota ojo"),
                       h("p", como_conectar(rol)),
                       rol != "video" and h("div", h("p", encargo(rol), class_="globo-wa"),
                                            h("button", "Copiar encargo", type="button", data_copiar=encargo(rol),
                                              class_="solo-js")),
                       h("div", self._boton_agentes(sesion, "Cambiar dirección" if d else "Crear dirección", "direccion",
                                                    "" if d or es_nueva else "principal", rol=rol),
                         d and self._boton_agentes(sesion, "Quitar", "quitar", rol=rol), class_="botones"),
                       open=bool(es_nueva)), id=rol, class_="agente")

        interruptor = h("form", csrf(sesion), oculto(que="apagar" if encendida else "encender"),
                        h("button", h("span", class_="perilla"), h("span", "Apagar" if encendida else "Encender", class_="oculto"),
                          class_="interruptor", role="switch", aria_checked="true" if encendida else "false",
                          aria_label="Trabajo diario"), method="post", action="/panel/agentes")
        return self.pagina(
            "agentes", "Agentes", oficina.escena(oficina_hoy),
            h("section", h("div", h("h2", "Trabajo diario"), h("p", "Está encendido: a las 4:50 a. m. se reparten las tareas y el "
                                                               "resultado te llega por aprobar." if encendida else
                                                               "Está apagado: nadie recibe tareas nuevas.")), interruptor,
              not tareas and h("div", self._boton_agentes(sesion, "Crear las de hoy ahora", "crear"), class_="abajo"),
              class_="diario" + (" si" if encendida else "")),
            h("ul", map(ficha, ROLES), class_="agentes"),
            h("p", "Cada uno entra por su propia dirección y solo ve lo suyo. Ninguno puede publicar, aprobar ni cambiar precios.",
              class_="tenue"),
            tareas and h("section", h("h2", "El trabajo de hoy"), self._tareas(sesion, tareas)),
            h("section", h("h2", "Lo que ya saben"),
              h("p", "El redactor lee estas reglas antes de escribir. Vos podés agregar o quitar; el analista propone las suyas "
                     "según lo que aprobás y rechazás.", class_="tenue"),
              reglas and h("ul", (h("li", h("span", x["texto"], h("small", " ", " · ".join(filter(None, (
                  x["pagina"] and PAGINAS[x["pagina"]], x["autor"], x["evidencia"] and "se basa en " + ", ".join(
                      str(i) for i in x["evidencia"])))))), self._boton_agentes(sesion, "Quitar", "olvidar", "enlace",
                                                                                regla=x["id"])) for x in reglas), class_="tarifas"),
              h("form", csrf(sesion), oculto(que="regla"),
                h("label", "Nueva regla", h("input", name="texto", required=True, minlength=5, maxlength=300,
                                            placeholder="Ej.: no usar la palabra «increíble»")),
                h("label", "Vale para", h("select", h("option", "Las dos páginas", value=""),
                                          (h("option", n, value=k) for k, n in PAGINAS.items()), name="pagina")),
                h("button", "Agregar regla"), method="post", action="/panel/agentes", class_="ficha", data_una_vez=True),
              id="regla"),
            oficina.hojas(oficina_hoy), sesion=sesion, aviso=aviso, clase="de-agentes", guiones=("oficina.js",))

    # -- Borradores ------------------------------------------------------------------------

    def borradores(self, sesion, estado: str | None, aviso=None) -> Html:
        conteos = self.a.conteos()
        filtros = h("div", h("a", "Todas", href="/panel/borradores", aria_current=None if estado else "true"),
                    (h("a", f"{NOMBRE_ESTADO[e]} {conteos[e]}", href=f"/panel/borradores?estado={e}",
                       aria_current="true" if e == estado else None)
                     for e in ESTADOS if conteos.get(e)), class_="filtros", aria_label="Estado")
        filas = self.a.listar((estado,) if estado else ())
        return self.pagina("publicaciones", "Publicaciones", filtros,
                           h("div", (self.tarjeta(b, not estado) for b in filas), class_="galeria") if filas
                           else vacio("No hay publicaciones aquí.", h("p", "Los agentes las dejan cada mañana. También podés "
                                                                      "pedirle una a Claude o ChatGPT."), dibujo="publicaciones"),
                           sesion=sesion, aviso=aviso,
                           junto=conteos.get("pendiente", 0) > 0 and h("a", f"Revisar {conteos['pendiente']}", href="/panel/revisar",
                                                               class_="boton principal"))

    def hay_que_mirar(self, id: int, version: int) -> bool:
        """El crítico encontró algo o no la vio: antes de aprobar, la persona marca que lo revisó."""
        c = self.cola.critica(id)
        return bool(c and c["version"] == version and (c["estado"] == "fallida" or c["fallas"]))

    def _critica(self, b: dict) -> Html:
        c = self.cola.critica(b["id"])
        if not c or c["version"] != b["version"]:
            return Html("")
        if c["estado"] == "fallida":
            dice = h("p", "No la pude revisar: mirala con más cuidado.")
        elif c["fallas"]:
            dice = [h("b", "Encontré esto:"), h("ul", (h("li", f) for f in c["fallas"]))]
        else:
            dice = h("p", "La revisé y no encontré errores.")
        return h("div", h("small", "El crítico"), h("div", dice),
                 class_="opina" + ("" if c["estado"] == "hecha" and not c["fallas"] else " ojo"))

    def _comprobado(self, b: dict) -> Html:
        """Lo que está bien va debajo y en chico: un aviso que siempre sale deja de verse."""
        r = b["revision"]
        bien = [f"{mostrar(x)} es el precio de la tabla." for x in r.precios_ok]
        return h("ul", (h("li", icono("bien"), x) for x in bien), (h("li", icono("ojo"), x) for x in r.avisos),
                 class_="comprobado") if bien or r.avisos else Html("")

    def detalle(self, sesion, b: dict, aviso=None, revisando: bool = False) -> Html:
        id, v, estado, pub = b["id"], b["version"], b["estado"], b["publicacion"]
        cola_ = self.a.por_revisar() if estado == "pendiente" else []
        medios = h("video", src=f"/panel/video/{b['video']['sha']}", controls=True, playsinline=True, preload="metadata",
                   poster=f"/panel/foto/{b['fotos'][0]}" if b["fotos"] else None) if b["video"] else b["fotos"] and h(
            "div", (self.foto(s, chica=False, alt=f"Foto {i} de {len(b['fotos'])}") for i, s in enumerate(b["fotos"], 1)),
            class_="fotos" + (" varias" if len(b["fotos"]) > 1 else ""))
        previa = h("article",
                   h("div", h("span", PAGINAS[b["pagina"]].split()[-1][0], class_=f"avatar p-{b['pagina']}"),
                     h("div", h("b", PAGINAS[b["pagina"]]), h("p", self.cuando(b), class_="tenue")), class_="quien"),
                   h("p", b["texto"], class_="texto"), class_="previa")
        datos = h("dl",
                  b["productos"] and h("div", h("dt", "Productos"), h("dd", [
                      h("div", f"{p['nombre']}: {mostrar(p['precio_centavos'])}",
                        p["vigente_hasta"] and h("span", f" hasta {_dmy(p['vigente_hasta'])}", class_="tenue"))
                      for p in b["productos"]])),
                  h("div", h("dt", "La hizo"), h("dd", b["autor"])),
                  pub and pub["post_id"] and h("div", h("dt", "ID en Facebook (de prueba)" if pub["simulado"] else "Ya salió"),
                                               h("dd", pub["post_id"] if pub["simulado"] else
                                                 h("a", "Ver en Facebook", href=f"https://www.facebook.com/{pub['post_id']}",
                                                   target="_blank", rel="noopener noreferrer"))), class_="datos")
        versiones, decisiones = self.a.historial(id)
        historia = h("details", h("summary", f"Historial (borrador {id}, versión {v})"), h("ul",
                     (h("li", h("b", d["decision"].capitalize()), f" la versión {d['version']} · {d['usuario']} · "
                        f"{self.fecha(d['creado'])}", d["motivo"] and h("p", f"Motivo: {d['motivo']}"))
                      for d in decisiones),
                     (h("li", h("b", f"Versión {x['version']}"), f" · {x['autor']} · {self.fecha(x['creado'])}",
                        x["nota"] and h("p", x["nota"]), x["version"] != v and h("p", x["texto"], class_="texto tenue"))
                      for x in versiones)), class_="historia")
        de_video = b["video"] and versiones[-1]["nota"].rsplit(" ", 1)[-1]
        puesto = id in cola_ and len(cola_) > 1 and h(
            "p", f"{cola_.index(id) + 1} de {len(cola_)} por revisar",
            cola_.index(id) + 1 < len(cola_) and h("a", "Saltar", href=f"/panel/revisar?despues={id}"), class_="puesto")
        return self.pagina(
            "publicaciones", self.titulo(b),
            de_video and h("p", f"Es el video de la publicación {de_video}, que también te llega con foto. Podés aprobar "
                                "una o las dos.", class_="tenue"),
            pub and pub["error"] and nota("error", pub["error"]),
            estado in ("borrador", "pendiente", "aprobado") and [nota("error", x) for x in b["revision"].problemas],
            previa, self._critica(b), self._comprobado(b), datos, historia,
            sesion=sesion, aviso=aviso, clase="publicacion" + (" en-pila" if puesto else ""),
            cabeza=h("div", h("div", not revisando and h("a", icono("atras"), "Volver", href="/panel/borradores", class_="volver"),
                             puesto, class_="sobre"), h("h1", self.titulo(b), class_="oculto"),
                    h("div", medios or h("div", dibujo("publicaciones"), h("p", "Sin foto"), class_="sin-medios"),
                      h("div", self.estado(estado), b["video"] and h("span", "Video", class_="et"), self.ejemplo(b), self.m.prueba(), class_="marcas"),
                      class_="escenario" + (" con-video" if b["video"] else "")), class_="cabecera"),
            barra=self._acciones(sesion, b, revisando),
            refrescar=estado == "publicando")

    def _acciones(self, sesion, b: dict, revisando: bool = False) -> list | None:
        id, estado = b["id"], b["estado"]

        def form(accion: str, *cuerpo, clase=None, **campos) -> Html:
            return h("form", csrf(sesion), oculto(version=b["version"], **({"revisar": 1} if revisando else {}), **campos), *cuerpo,
                     method="post", action=f"/panel/borradores/{id}/{accion}", data_una_vez=True, class_=clase)

        corregir = estado in CORREGIBLES and h("a", "Corregir", href=f"/panel/borradores/{id}/corregir", class_="boton")
        rechazar = estado in ("borrador", "pendiente", "aprobado", "fallido") and h(
            "details", h("summary", "No publicar" if estado == "aprobado" else "Rechazar", class_="boton"),
            form("rechazar", h("fieldset", h("legend", "¿Qué le falla? Así aprende el redactor."), h("div", (
                h("label", h("input", type="radio", name="razon", value=x), h("span", x)) for x in RAZONES), class_="elegibles")),
                h("label", "Contale más (opcional)", h("input", name="motivo", maxlength=400)),
                h("button", "Rechazar", class_="peligro"), clase="arriba-de-barra ficha"), class_="rechazar")
        if estado == "pendiente":
            if not b["revision"].ok:
                return [h("a", "Corregir para poder aprobar", href=f"/panel/borradores/{id}/corregir", class_="boton principal"),
                        rechazar]
            futuro = b["programado_para"] and b["programado_para"] > self.a.ahora()
            texto = f"Aprobar para {self.fecha(b['programado_para'])}" if futuro else "Aprobar y publicar"
            mirar = self.hay_que_mirar(id, b["version"]) and h(
                "label", h("input", type="checkbox", name="visto", value="1", required=True), "Ya revisé lo del crítico",
                class_="opcion")
            return [form("aprobar", mirar, h("button", texto, class_="principal"), clase="ancho deslizar"), corregir, rechazar]
        if estado == "aprobado":
            return [form("deshacer", h("button", "Deshacer la aprobación"), clase="ancho"), corregir, rechazar]
        if estado == "borrador":
            return [h("p", "Los agentes todavía la están haciendo. Si no querés esperar, guardala desde Corregir.",
                      class_="tenue ancho"), corregir, rechazar]
        if estado == "fallido":
            return [form("reintentar", h("button", "Volver a intentar", class_="principal"), clase="ancho"), corregir, rechazar]
        if estado == "desconocido":
            return [h("p", "Abrí la página en Facebook y fijate si salió.", class_="ancho"),
                    form("aclarar", h("button", "Sí salió", class_="principal"), salio="si"),
                    form("aclarar", h("button", "No salió"), salio="no")]
        return [h("a", "Corregir y volver a proponer", href=f"/panel/borradores/{id}/corregir", class_="boton")] \
            if estado == "rechazado" else None

    def corregir(self, sesion, b: dict, aviso=None) -> Html:
        productos = [p for p in self.a.productos() if p["activo"] or p["id"] in {x["id"] for x in b["productos"]}]
        ligados = {p["id"] for p in b["productos"]}
        local = (desde_iso(b["programado_para"]).astimezone(self.a.tz).strftime("%Y-%m-%dT%H:%M")
                 if b["programado_para"] else "")
        return self.pagina(
            "publicaciones", "¿Qué le cambiarías?", [nota("error", x) for x in b["revision"].problemas],
            h("form", csrf(sesion), h("input", type="hidden", name="version", value=b["version"]),
              h("label", "Texto", h("textarea", b["texto"], name="texto", rows=9, maxlength=MAX_TEXTO)),
              h("fieldset", h("legend", "Página"),
                h("div", (h("label", h("input", type="radio", name="pagina", value=k, checked=k == b["pagina"]), h("span", n))
                          for k, n in PAGINAS.items()), class_="elegibles")),
              h("fieldset", h("legend", "Productos que menciona"),
                [h("label", h("input", type="checkbox", name="productos", value=p["id"], checked=p["id"] in ligados),
                   f"{p['nombre']} · {mostrar(p['precio_centavos'])}", class_="opcion") for p in productos]
                or h("p", "No hay productos todavía.", class_="tenue")),
              b["video"] and h("fieldset", h("legend", "Video"),
                               h("p", "En el video se lee: ", " / ".join(b["video"]["frases"]), class_="tenue"),
                               h("label", h("input", type="checkbox", name="video", value="1", checked=True),
                                 "Usar el video (si lo quitás, sale con la foto)", class_="opcion")),
              h("fieldset", h("legend", "Fotos"),
                h("div", (h("label", self.foto(s, alt=f"Foto {i}"),
                            h("span", h("input", type="checkbox", name="fotos", value=s, checked=True), "Usar"))
                          for i, s in enumerate(b["fotos"], 1)), class_="elegir") if b["fotos"] else None,
                h("label", "Agregar fotos", h("input", type="file", name="nuevas", accept="image/*", multiple=True))),
              h("label", "Fecha y hora (Honduras)", h("input", type="datetime-local", name="fecha", value=local),
                h("small", "Vacía: sale apenas la aprobés.")),
              h("div", h("button", "Guardar y dejar por aprobar", class_="principal"),
                h("a", "Cancelar", href=f"/panel/borradores/{b['id']}", class_="boton"), class_="pie-form botones"),
              method="post", enctype="multipart/form-data", class_="ficha", data_una_vez=True),
            sesion=sesion, aviso=aviso, volver=f"/panel/borradores/{b['id']}", clase="angosta")

    # -- Calendario ------------------------------------------------------------------------

    def calendario(self, sesion, anio: int, mes: int) -> Html:
        primero = date(anio, mes, 1)
        siguiente = (primero + timedelta(days=32)).replace(day=1)
        anterior = (primero - timedelta(days=1)).replace(day=1)
        hoy = self.a.reloj().astimezone(self.a.tz).date()

        def medianoche(d: date) -> datetime:
            return datetime(d.year, d.month, d.day, tzinfo=self.a.tz)

        por_dia: dict[date, list] = {}
        for b in self.a.calendario(medianoche(primero), medianoche(siguiente)):
            local = desde_iso(b["cuando"]).astimezone(self.a.tz)
            por_dia.setdefault(local.date(), []).append((local, b))
        celdas = [h("div", class_="relleno") for _ in range(primero.weekday())]
        dia = primero
        while dia < siguiente:
            eventos = por_dia.get(dia, [])
            # En el celular es una agenda: de hoy en adelante, y avisa los huecos de los próximos días.
            cerca = hoy <= dia < hoy + timedelta(days=7)
            celdas.append(h(
                "div", h("time", h("b", dia.day), h("span", "hoy" if dia == hoy else DIAS[dia.weekday()], class_="solo-cel"),
                         datetime=dia),
                h("div", (h("a", b["fotos"] and self.foto(b["fotos"][0]),
                            h("span", h("b", hora_12(f"{t:%H:%M}")), h("span", self.titulo(b), class_="extracto"),
                              b["estado"] not in ("aprobado", "publicado") and self.estado(b["estado"])),
                            href=f"/panel/borradores/{b['id']}", class_=f"evento p-{b['pagina']} ev-{b['estado']}")
                          for t, b in eventos) if eventos else cerca and h("p", "Nada programado", class_="tenue solo-cel")),
                class_=" ".join(filter(None, ("dia", dia == hoy and "hoy", dia < hoy and "pasado",
                                              not eventos and not cerca and "libre")))))
            dia += timedelta(days=1)
        celdas += [h("div", class_="relleno") for _ in range(-len(celdas) % 7)]
        sin_fecha = [b for b in self.a.listar(("borrador", "pendiente")) if not b["programado_para"]]
        return self.pagina(
            "calendario", f"{MESES[mes - 1].capitalize()} {anio}",
            h("nav", h("a", icono("atras"), MESES[anterior.month - 1], href=f"/panel/calendario?mes={anterior:%Y-%m}",
                       class_="boton"),
              h("a", "Hoy", href="/panel/calendario", class_="boton"),
              h("a", MESES[siguiente.month - 1], icono("sigue"), href=f"/panel/calendario?mes={siguiente:%Y-%m}",
                class_="boton"), class_="meses", aria_label="Mes"),
            h("p", (h("span", n.removeprefix("Multiplanet "), class_=f"pag p-{k}") for k, n in PAGINAS.items()), class_="marcas leyenda"),
            h("div", (h("div", d, class_="cab") for d in DIAS), celdas,
              class_="mes" + (" actual" if (anio, mes) == (hoy.year, hoy.month) else "")),
            sin_fecha and h("section", h("h2", "Sin fecha", h("small", len(sin_fecha))),
                            h("div", map(self.tarjeta, sin_fecha), class_="lista")),
            sesion=sesion)

    # -- Resultados ------------------------------------------------------------------------

    def _medicion(self, sesion, midiendo: bool):
        """Cuándo se leyó Facebook, qué falló y el botón para leerlo ya. No aparece en modo de prueba."""
        if self.a.simulado:
            return None
        m = self.a.medicion()
        return [m and m["falla"] and nota("error", "No pude traer todo de Facebook. " + m["falla"]),
                h("form", csrf(sesion),
                  h("p", "Leyendo Facebook. Tarda más o menos un minuto." if midiendo else
                    f"Se actualiza solo cada 3 horas. Última vez: {self.fecha(m['cuando'])}" if m else
                    "Todavía no se ha leído Facebook.", class_="tenue"),
                  not midiendo and h("button", "Actualizar ahora"), method="post", action="/panel/resultados")]

    def resultados(self, sesion, midiendo: bool = False, aviso=None) -> Html:
        filas = self.a.resultados()
        medidas = [f for f in filas if f["medido"]]
        campos = (("alcance", "Personas alcanzadas"), ("reacciones", "Reacciones"), ("comentarios", "Comentarios"),
                  ("compartidos", "Compartidos"))
        alcances = [f["alcance"] for f in medidas if f["alcance"] is not None]
        mayor = max(alcances, default=0) or 1
        ejemplo = any(f["es_ejemplo"] for f in medidas)
        return self.pagina(
            "resultados", "Resultados",
            ejemplo and nota("ojo", "Los números de abajo son inventados, solo para mostrar cómo se verá."),
            self._medicion(sesion, midiendo),
            medidas and h("dl", h("div", h("dd", len(medidas)), h("dt", "publicaciones medidas")),
                          h("div", h("dd", f"{int(median(alcances)):,}" if alcances else "—"),
                            h("dt", "personas ve una típica")),
                          h("div", h("dd", sum((f["comentarios"] or 0) + (f["compartidos"] or 0) for f in medidas)),
                            h("dt", "comentarios y compartidos")), class_="cifras"),
            h("div", (h("article",
                        self.foto(f["foto"]) if f["foto"] else h("span", "Sin foto", class_="sinfoto"),
                        h("div", h("div", self.etiqueta_pagina(f["pagina"]), self.ejemplo(f), class_="marcas"),
                          h("a", (f["texto"] or "(sin texto)").removeprefix("[EJEMPLO] "), class_="extracto",
                            **({"href": f"/panel/borradores/{f['borrador_id']}"} if f["borrador_id"] else
                               {"href": f["enlace"], "target": "_blank", "rel": "noopener noreferrer"})),
                          f["medido"] and f["alcance"] is not None and h("meter", min=0, max=mayor, value=f["alcance"] or 0, aria_label="Alcance"),
                          h("dl", (h("div", h("dd", f"{f[c]:,}" if f[c] is not None else "—"), h("dt", n))
                                   for c, n in campos), class_="metricas") if f["medido"] else
                          h("p", "Fue una publicación simulada: no tiene resultados." if f["simulado"]
                            else "Todavía sin medir.", class_="tenue"),
                          h("p", f"Salió {self.fecha(f['terminado'])}", class_="tenue")), class_="tarjeta")
                      for f in filas), class_="lista") if filas else vacio("Todavía no se ha publicado nada.",
                                                                                      dibujo="resultados"),
            sesion=sesion, aviso=aviso, refrescar=midiendo)

    # -- Actividad -------------------------------------------------------------------------

    @staticmethod
    def _ref(x: dict):
        return x["ref_tipo"] == "borrador" and [" · ", h("a", f"borrador {x['ref_id']}", href=f"/panel/borradores/{x['ref_id']}")]

    def actividad(self, sesion, actor: str | None) -> Html:
        filas = self.a.actividad(actor=actor)
        return self.pagina(
            "ajustes", "Actividad",
            h("div", h("a", "Todos", href="/panel/actividad", aria_current=None if actor else "true"),
              (h("a", n, href="/panel/actividad?quien=" + _url(n), aria_current="true" if n == actor else None)
               for n in self.a.actores()), class_="filtros"),
            h("ol", (h("li", h("span", x["actor"][:1].upper(), class_="carita"),
                       h("div", h("b", x["actor"]),
                               h("span", {"agente": "agente", "persona": "persona", "sistema": "servidor"}[x["tipo"]],
                                 class_="tenue"),
                               x["estado"] != "terminada" and h("span", x["estado"].replace("_", " "),
                                                                class_=f"estado a-{x['estado']}"),
                               self.ejemplo(x), class_="marcas"),
                       h("p", x["tarea"], self._ref(x)), x["detalle"] and h("p", x["detalle"], class_="tenue"),
                       h("p", self.fecha(x["creado"]), class_="tenue hora"), class_=f"t-{x['tipo']}") for x in filas),
              class_="linea") if filas else vacio("Sin actividad.", dibujo="actividad"),
            sesion=sesion, volver="/panel/ajustes", clase="angosta")

    # -- Productos -------------------------------------------------------------------------

    def productos(self, sesion, aviso=None) -> Html:
        return self.pagina(
            "ajustes", "Productos y precios",
            h("p", "De aquí salen los precios. Si un texto trae otro precio, no se puede aprobar.", class_="tenue"),
            h("div", (h("a", self.foto(p["foto"]) if p["foto"] else h("span", "Sin foto", class_="sinfoto"),
                        h("div", h("div", self.ejemplo(p), not p["activo"] and h("span", "Desactivado", class_="estado"),
                                   class_="marcas"),
                          h("b", p["nombre"]), h("p", mostrar(p["precio_centavos"]), class_="precio"),
                          h("p", self._vigencia(p), class_="tenue")),
                        href=f"/panel/productos/{p['id']}", class_="tarjeta") for p in self.a.productos()),
              class_="galeria"),
            h("section", h("h2", "Agregar producto"), self._ficha_producto(sesion, None), id="nuevo"),
            sesion=sesion, aviso=aviso, volver="/panel/ajustes")

    def producto(self, sesion, p: dict, aviso=None) -> Html:
        return self.pagina("ajustes", p["nombre"], self._ficha_producto(sesion, p), sesion=sesion, aviso=aviso,
                           volver="/panel/productos", clase="angosta")

    def _vigencia(self, p: dict) -> str:
        hoy = self.a.reloj().astimezone(self.a.tz).date().isoformat()
        if p["vigente_hasta"] and p["vigente_hasta"] < hoy:
            return f"Venció el {_dmy(p['vigente_hasta'])}"
        partes = [f"{t} {_dmy(p[c])}" for t, c in (("desde", "vigente_desde"), ("hasta", "vigente_hasta")) if p[c]]
        return ("Vigente " + " ".join(partes)) if partes else "Sin fecha de vencimiento"

    def _ficha_producto(self, sesion, p: dict | None) -> Html:
        p = p or {}
        return h("form", csrf(sesion),
                 h("label", "Nombre", h("input", name="nombre", value=p.get("nombre", ""), required=True, maxlength=120)),
                 h("label", "Precio en lempiras",
                   h("input", name="precio", inputmode="decimal", required=True, placeholder="0.00",
                     value=f"{p['precio_centavos'] / 100:.2f}" if p else "")),
                 h("label", "Vigente desde (opcional)",
                   h("input", type="date", name="desde", value=p.get("vigente_desde") or "")),
                 h("label", "Vigente hasta (opcional)",
                   h("input", type="date", name="hasta", value=p.get("vigente_hasta") or "")),
                 p.get("foto") and self.foto(p["foto"], alt=p["nombre"]),
                 h("label", "Foto" if not p.get("foto") else "Cambiar foto",
                   h("input", type="file", name="foto", accept="image/*")),
                 bool(p) and h("label", h("input", type="checkbox", name="activo", value="1", checked=bool(p["activo"])),
                         "Activo", class_="opcion"),
                 h("button", "Guardar" if p else "Agregar", class_="principal"), method="post",
                 action=f"/panel/productos/{p['id']}" if p else "/panel/productos",
                 enctype="multipart/form-data", class_="ficha", data_una_vez=True)


HORARIO = {"investigador": "5:00 a. m.", "redactor": "5:40 a. m.", "imagenes": "6:20 a. m.", "critico": "7:00 a. m.",
           "analista": "los lunes a las 5:20 a. m.", "atencion": "tres veces al día: 8:10 a. m., 12:10 p. m. y 4:40 p. m."}


def como_conectar(rol: str) -> str:
    if rol == "video":
        return ("Guardá la dirección como AGENTE_VIDEO donde corra el programa de la carpeta «video» (GitHub Actions o tu "
                "computadora). El programa pregunta si hay trabajo, arma el video y lo entrega.")
    app = "ChatGPT, que es quien hace las imágenes" if rol == "imagenes" else "Claude o ChatGPT"
    cuando = HORARIO[rol] if rol in ("analista", "atencion") else f"cada día a las {HORARIO[rol]}"
    return f"Agregá la dirección como conector en {app}, y programá una tarea {cuando} con este encargo:"


def encargo(rol: str) -> str:
    return (f"Sos el {nombre_agente(rol).lower()} de Multiplanet. Usá solo el conector multiplanet-{rol}. Llamá tomar_tarea, hacé "
            "lo que pide siguiendo las instrucciones del conector y entregalo. Repetí hasta que diga que no hay más tareas. "
            "No me hagás preguntas: si algo no se puede, usá fallar_tarea y explicá por qué.")


def _dmy(iso: str) -> str:
    return "/".join(reversed(iso.split("-")))


def _url(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")
