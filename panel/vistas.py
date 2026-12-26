"""Las pantallas del panel (HTML). Solo muestran: las reglas están en datos.py."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from .cola import NOMBRE_TIPO, ROLES, Cola, se_puede_reintentar
from .datos import CORREGIBLES, ESTADOS, MAX_TEXTO, PAGINAS, Almacen, desde_iso
from .html import Html, h, nodo
from .precios import mostrar

DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")
NOMBRE_ESTADO = {
    "borrador": "Borrador", "pendiente": "Por aprobar", "aprobado": "Aprobado", "publicando": "Publicando",
    "publicado": "Publicado", "fallido": "Falló", "desconocido": "En duda", "rechazado": "Rechazado",
}
NOMBRE_TAREA = {"lista": "Esperando", "reservada": "En curso", "hecha": "Hecha", "fallida": "Falló",
                "cancelada": "Ya no hace falta"}
CLASE_TAREA = {"reservada": "a-en_curso", "hecha": "e-publicado", "fallida": "a-fallida"}
_TRAZOS = {
    "hoy": '<path d="M4 11.5 12 5l8 6.5V19a1 1 0 0 1-1 1h-4.5v-5h-5v5H5a1 1 0 0 1-1-1z"/>',
    "borradores": '<path d="M5 20h14M6 16l1-4 8.5-8.5 3 3L10 15z"/>',
    "calendario": '<rect x="4" y="5.5" width="16" height="14.5" rx="2"/><path d="M4 10h16M8.5 3v4M15.5 3v4"/>',
    "resultados": '<path d="M5 20V12M12 20V5M19 20v-5"/>',
    "actividad": '<path d="M3 12h4l3-7 4 14 3-7h4"/>',
}
SECCIONES = (("hoy", "Hoy", "/panel"), ("borradores", "Borradores", "/panel/borradores"),
             ("calendario", "Calendario", "/panel/calendario"), ("resultados", "Resultados", "/panel/resultados"),
             ("actividad", "Actividad", "/panel/actividad"))


def documento(titulo: str, cuerpo, refrescar: bool = False) -> Html:
    return Html("<!doctype html>" + h(
        "html",
        h("head", h("meta", charset="utf-8"),
          h("meta", name="viewport", content="width=device-width,initial-scale=1"),
          h("meta", name="robots", content="noindex"),
          refrescar and h("meta", http_equiv="refresh", content="3"),
          h("title", f"{titulo} · Panel Multiplanet"),
          h("link", rel="icon", href="data:,"),
          h("link", rel="stylesheet", href="/panel/estatico/panel.css"),
          h("script", src="/panel/estatico/panel.js", defer=True)),
        h("body", cuerpo), lang="es"))


class Vistas:
    def __init__(self, almacen: Almacen, cola: Cola):
        self.a, self.cola = almacen, cola

    # -- piezas ----------------------------------------------------------------------------

    def fecha(self, momento: str | None, vacio: str = "Al aprobar") -> str:
        if not momento:
            return vacio
        d = desde_iso(momento).astimezone(self.a.tz)
        hoy = self.a.reloj().astimezone(self.a.tz).date()
        dia = {0: "hoy", 1: "mañana", -1: "ayer"}.get(
            (d.date() - hoy).days, f"{DIAS[d.weekday()]} {d.day} {MESES[d.month - 1][:3]}"
            + (f" {d.year}" if d.year != hoy.year else ""))
        return f"{dia}, {d.hour % 12 or 12}:{d:%M} {'a. m.' if d.hour < 12 else 'p. m.'}"

    def pagina(self, seccion: str, titulo: str, *cuerpo, sesion: dict, aviso: tuple[str, str] | None = None,
               refrescar: bool = False, volver: str | None = None) -> Html:
        pendientes = self.a.conteos().get("pendiente", 0)
        nav = h("nav", *(h("a", Html(f'<svg viewBox="0 0 24 24" aria-hidden="true">{_TRAZOS[clave]}</svg>'),
                           h("span", nombre),
                           clave == "borradores" and pendientes and h("b", pendientes, class_="globo",
                                                                      title="por aprobar"),
                           href=ruta, aria_current="page" if clave == seccion else None)
                         for clave, nombre, ruta in SECCIONES), class_="tabs", aria_label="Secciones")
        arriba = h("header",
                   h("a", "Multiplanet", href="/panel", class_="marca"),
                   h("div", (h("a", n, href=f"/panel/{n.lower()}", aria_current="page" if seccion == n.lower() else None)
                             for n in ("Productos", "Agentes")),
                     h("form", self._csrf(sesion), h("button", "Salir"), method="post", action="/panel/salir"),
                     class_="cuenta"), class_="arriba")
        return documento(titulo, [
            arriba,
            self.a.simulado and h("p", h("b", "Modo simulado."), " Nada de lo que apruebes sale en Facebook.",
                                  class_="simulado"),
            nav,
            h("main", volver and h("a", "‹ Volver", href=volver, class_="volver"), h("h1", titulo),
              aviso and h("p", aviso[1], class_=f"nota {aviso[0]}", role="status"), *cuerpo)], refrescar)

    @staticmethod
    def _csrf(sesion: dict) -> Html:
        return h("input", type="hidden", name="csrf", value=sesion["csrf"])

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

    @staticmethod
    def vacio(texto: str) -> Html:
        return h("p", texto, class_="vacio")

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

    def tarjeta(self, b: dict) -> Html:
        marcado = b["estado"] in ("pendiente", "borrador") and not b["revision"].ok
        error = b["estado"] in ("fallido", "desconocido") and b["publicacion"]["error"]
        return h("a",
                 self.foto(b["fotos"][0]) if b["fotos"] else h("span", "Sin foto", class_="sinfoto"),
                 h("div",
                   h("div", self.estado(b["estado"]), self.etiqueta_pagina(b["pagina"]), self.ejemplo(b),
                     class_="chapas"),
                   h("p", b["texto"] or "(sin texto)", class_="extracto"),
                   marcado and h("p", b["revision"].problemas[0], class_="malo"),
                   error and h("p", error, class_="malo"),
                   h("p", f"{self.cuando(b)} · por {b['autor']}", class_="tenue")),
                 href=f"/panel/borradores/{b['id']}", class_="tarjeta")

    # -- Hoy -------------------------------------------------------------------------------

    def hoy(self, sesion, aviso=None) -> Html:
        pendientes = self.a.listar(("pendiente",))
        malos = self.a.listar(("fallido", "desconocido"))
        agentes = self.a.ultima_por_agente()
        tareas = self.cola.tareas()
        return self.pagina(
            "hoy", "Hoy",
            h("section", h("h2", "Por aprobar", h("small", len(pendientes))),
              h("div", map(self.tarjeta, pendientes), class_="lista") if pendientes
              else self.vacio("No hay nada esperando tu aprobación.")),
            h("section", h("h2", "Falló o quedó en duda", h("small", len(malos))),
              h("div", map(self.tarjeta, malos), class_="lista") if malos else self.vacio("Todo bien por aquí.")),
            tareas and h("section", h("h2", "El trabajo de hoy"), self._tareas(sesion, tareas)),
            h("section", h("h2", "Lo último que terminó cada agente"),
              h("ul", (h("li", h("b", x["actor"]), " ", self.ejemplo(x), h("p", x["tarea"], self._ref(x)),
                         h("p", self.fecha(x["creado"]), class_="tenue")) for x in agentes), class_="agentes")
              if agentes else self.vacio("Ningún agente ha registrado tareas todavía.")),
            sesion=sesion, aviso=aviso)

    @staticmethod
    def _ref(x: dict) -> Html:
        if x["ref_tipo"] != "borrador":
            return Html("")
        return nodo([" · ", h("a", f"borrador {x['ref_id']}", href=f"/panel/borradores/{x['ref_id']}")])

    # -- Agentes ---------------------------------------------------------------------------

    def _tareas(self, sesion, tareas: list[dict]) -> Html:
        def fila(t: dict) -> Html:
            return h("li",
                     h("div", h("b", NOMBRE_TIPO[t["tipo"]]), t["pagina"] and self.etiqueta_pagina(t["pagina"]),
                       h("span", NOMBRE_TAREA[t["estado"]], class_=f"estado {CLASE_TAREA.get(t['estado'], '')}"),
                       t["vuelta"] > 0 and h("span", f"corrección {t['vuelta']}", class_="tenue"),
                       t["borrador_id"] and h("a", f"borrador {t['borrador_id']}",
                                              href=f"/panel/borradores/{t['borrador_id']}", class_="tenue"),
                       class_="chapas"),
                     t["error"] and h("p", t["error"], class_="malo" if t["estado"] == "fallida" else "tenue"),
                     t["estado"] in ("lista", "reservada") and h("p", "Se espera hasta ", self.fecha(t["limite"]),
                                                                 class_="tenue"),
                     se_puede_reintentar(t, self.cola.hoy()) and
                     self._boton_agentes(sesion, "Volver a intentar", "reintentar", tarea=t["id"]))
        return h("ol", map(fila, tareas), class_="linea")

    def _boton_agentes(self, sesion, texto: str, que: str, clase: str = "", **campos) -> Html:
        return h("form", self._csrf(sesion), h("input", type="hidden", name="que", value=que),
                 (h("input", type="hidden", name=k, value=v) for k, v in campos.items()),
                 h("button", texto, class_=f"boton {clase}".strip()), method="post", action="/panel/agentes",
                 data_una_vez=True)

    def agentes(self, sesion, aviso=None, nueva: tuple[str, str] | None = None) -> Html:
        encendida, direcciones, tareas = self.cola.encendida(), self.cola.direcciones(), self.cola.tareas()

        def ficha(rol: str) -> Html:
            titulo, _, hace = ROLES[rol]
            d = direcciones.get(rol)
            return h("li", h("b", titulo), h("p", hace),
                     h("p", "Sin dirección: no puede entrar." if not d else
                       f"Entró por última vez {self.fecha(d['visto'])}" if d["visto"] else
                       "Tiene dirección, pero todavía no ha entrado.", class_="tenue"),
                     nueva and nueva[0] == rol and h(
                         "label", "Su dirección", h("small", "Copiala ahora: no se vuelve a mostrar. Quien la tenga "
                                                             "puede entrar como este agente."),
                         h("input", value=nueva[1], readonly=True, autofocus=True)),
                     h("div", self._boton_agentes(sesion, "Cambiar dirección" if d else "Crear dirección", "direccion",
                                                  "" if d else "principal", rol=rol),
                       d and self._boton_agentes(sesion, "Quitar", "quitar", rol=rol), class_="acciones"))

        return self.pagina(
            "agentes", "Agentes",
            h("section", h("h2", "Trabajo diario", h("small", "encendido" if encendida else "apagado")),
              h("p", "Cada día a las 4:50 a. m. el servidor crea las tareas. Los agentes las toman por turno y el resultado "
                     "llega a Por aprobar.", class_="tenue"),
              h("div", self._boton_agentes(sesion, "Apagar", "apagar") if encendida else
                self._boton_agentes(sesion, "Encender", "encender", "principal"),
                not tareas and self._boton_agentes(sesion, "Crear las de hoy ahora", "crear"), class_="acciones pares")),
            tareas and h("section", h("h2", "Hoy"), self._tareas(sesion, tareas)),
            h("section", h("h2", "Quién puede entrar"),
              h("p", "Cada agente tiene su propia dirección y solo ve sus herramientas. Ninguno puede publicar, aprobar ni "
                     "cambiar precios.", class_="tenue"),
              h("ul", map(ficha, ROLES), class_="agentes")),
            sesion=sesion, aviso=aviso)

    # -- Borradores ------------------------------------------------------------------------

    def borradores(self, sesion, estado: str | None, aviso=None) -> Html:
        conteos = self.a.conteos()
        filtros = h("div", h("a", "Todos", href="/panel/borradores", aria_current=None if estado else "true"),
                    (h("a", f"{NOMBRE_ESTADO[e]} {conteos[e]}", href=f"/panel/borradores?estado={e}",
                       aria_current="true" if e == estado else None)
                     for e in ESTADOS if conteos.get(e)), class_="filtros")
        filas = self.a.listar((estado,) if estado else ())
        return self.pagina("borradores", "Borradores", filtros,
                           h("div", map(self.tarjeta, filas), class_="lista") if filas
                           else self.vacio("No hay borradores aquí. Pedile a Claude o ChatGPT que proponga uno."),
                           sesion=sesion, aviso=aviso)

    def _revision(self, b: dict) -> Html:
        r = b["revision"]
        return h("section",
                 [h("p", x, class_="nota error") for x in r.problemas],
                 [h("p", f"{mostrar(x)} coincide con la tabla de productos.", class_="nota bien") for x in r.precios_ok],
                 [h("p", x, class_="nota ojo") for x in r.avisos], class_="revision", aria_label="Revisión")

    def _critica(self, b: dict) -> Html:
        c = self.cola.critica(b["id"])
        if not c or c["version"] != b["version"]:
            return Html("")
        if c["estado"] == "fallida":
            return h("p", "El crítico no la revisó: miralo con más cuidado.", class_="nota ojo")
        if not c["fallas"]:
            return h("p", "El crítico no encontró errores.", class_="nota bien")
        return h("div", h("b", "El crítico encontró:"), h("ul", (h("li", f) for f in c["fallas"])), class_="nota ojo")

    def detalle(self, sesion, b: dict, aviso=None) -> Html:
        id, v, estado, pub = b["id"], b["version"], b["estado"], b["publicacion"]
        previa = h("article",
                   h("div", h("span", "M", class_=f"avatar p-{b['pagina']}"),
                     h("div", h("b", PAGINAS[b["pagina"]]), h("p", self.cuando(b), class_="tenue")), class_="quien"),
                   h("p", b["texto"], class_="texto"),
                   b["fotos"] and h("div", (self.foto(s, chica=False, alt=f"Foto {i} de {len(b['fotos'])}")
                                            for i, s in enumerate(b["fotos"], 1)),
                                    class_="fotos" + (" varias" if len(b["fotos"]) > 1 else "")),
                   class_="previa")
        datos = h("dl",
                  h("dt", "Versión"), h("dd", v), h("dt", "Escrita por"), h("dd", b["autor"]),
                  h("dt", "Productos"),
                  h("dd", [h("div", f"{p['nombre']}: {mostrar(p['precio_centavos'])}",
                             p["vigente_hasta"] and h("span", f" hasta {_dmy(p['vigente_hasta'])}", class_="tenue"))
                           for p in b["productos"]] or "Ninguno ligado"),
                  pub and pub["post_id"] and [h("dt", "ID del post" + (" (simulado)" if pub["simulado"] else "")),
                                              h("dd", pub["post_id"])], class_="datos")
        versiones, decisiones = self.a.historial(id)
        historia = h("details", h("summary", "Historial"), h("ul",
                     (h("li", h("b", d["decision"].capitalize()), f" la versión {d['version']} · {d['usuario']} · "
                        f"{self.fecha(d['creado'])}", d["motivo"] and h("p", f"Motivo: {d['motivo']}"))
                      for d in decisiones),
                     (h("li", h("b", f"Versión {x['version']}"), f" · {x['autor']} · {self.fecha(x['creado'])}",
                        x["nota"] and h("p", x["nota"]), x["version"] != v and h("p", x["texto"], class_="texto tenue"))
                      for x in versiones)), class_="historia")
        return self.pagina(
            "borradores", f"Borrador {id}",
            h("div", self.estado(estado), self.etiqueta_pagina(b["pagina"]), self.ejemplo(b), class_="chapas"),
            versiones[0]["nota"] and h("p", versiones[0]["nota"], class_="nota ojo"),
            pub and pub["error"] and h("p", pub["error"], class_="nota error"),
            estado in ("borrador", "pendiente", "aprobado") and self._revision(b), self._critica(b),
            previa, self._acciones(sesion, b), datos, historia,
            sesion=sesion, aviso=aviso, volver="/panel/borradores",
            refrescar=estado == "publicando" or (estado == "aprobado" and pub["sale"] <= self.a.ahora()))

    def _acciones(self, sesion, b: dict) -> Html:
        id, estado = b["id"], b["estado"]

        def boton(accion: str, texto: str, clase: str = "", apagado: bool = False, **campos) -> Html:
            return h("form", self._csrf(sesion), h("input", type="hidden", name="version", value=b["version"]),
                     (h("input", type="hidden", name=k, value=v) for k, v in campos.items()),
                     h("button", texto, class_=clase, disabled=apagado), method="post",
                     action=f"/panel/borradores/{id}/{accion}", data_una_vez=True)

        corregir = estado in CORREGIBLES and h("a", "Corregir", href=f"/panel/borradores/{id}/corregir", class_="boton")
        rechazar = estado in ("borrador", "pendiente", "aprobado", "fallido") and h(
            "details", h("summary", "No publicar" if estado == "aprobado" else "Rechazar", class_="boton"),
            h("form", self._csrf(sesion), h("input", type="hidden", name="version", value=b["version"]),
              h("label", "¿Por qué? (opcional)",
                h("input", name="motivo", maxlength=500)),
              h("button", "Confirmar rechazo", class_="peligro"), method="post",
              action=f"/panel/borradores/{id}/rechazar", data_una_vez=True), class_="rechazar")
        principal = Html("")
        if estado == "pendiente":
            futuro = b["programado_para"] and b["programado_para"] > self.a.ahora()
            texto = f"Aprobar para {self.fecha(b['programado_para'])}" if futuro else "Aprobar y publicar ahora"
            principal = boton("aprobar", texto if b["revision"].ok else "Corregí antes de aprobar", "principal",
                              apagado=not b["revision"].ok)
        elif estado == "borrador":
            principal = h("p", "Todavía no está listo. Si no querés esperar, guardalo desde Corregir y pasa a Por aprobar.", class_="tenue")
        elif estado == "fallido":
            principal = boton("reintentar", "Volver a intentar", "principal")
        elif estado == "desconocido":
            principal = nodo([h("p", "Abrí la página en Facebook y fijate si salió:"),
                              boton("aclarar", "Sí salió", "principal", salio="si"),
                              boton("aclarar", "No salió", salio="no")])
        return h("div", principal, corregir, rechazar, class_="acciones")

    def corregir(self, sesion, b: dict, aviso=None) -> Html:
        productos = [p for p in self.a.productos() if p["activo"] or p["id"] in {x["id"] for x in b["productos"]}]
        ligados = {p["id"] for p in b["productos"]}
        local = (desde_iso(b["programado_para"]).astimezone(self.a.tz).strftime("%Y-%m-%dT%H:%M")
                 if b["programado_para"] else "")
        return self.pagina(
            "borradores", f"Corregir borrador {b['id']}",
            b["revision"].problemas and h("div", (h("p", x, class_="nota error") for x in b["revision"].problemas)),
            h("form", self._csrf(sesion), h("input", type="hidden", name="version", value=b["version"]),
              h("label", "Texto", h("textarea", b["texto"], name="texto", rows=9, maxlength=MAX_TEXTO)),
              h("fieldset", h("legend", "Página"),
                (h("label", h("input", type="radio", name="pagina", value=k, checked=k == b["pagina"]), n,
                   class_="opcion") for k, n in PAGINAS.items())),
              h("fieldset", h("legend", "Productos que menciona"),
                [h("label", h("input", type="checkbox", name="productos", value=p["id"], checked=p["id"] in ligados),
                   f"{p['nombre']} · {mostrar(p['precio_centavos'])}", class_="opcion") for p in productos]
                or h("p", "No hay productos todavía.", class_="tenue")),
              h("fieldset", h("legend", "Fotos"),
                h("div", (h("label", self.foto(s, alt=f"Foto {i}"),
                            h("span", h("input", type="checkbox", name="fotos", value=s, checked=True), "Usar"))
                          for i, s in enumerate(b["fotos"], 1)), class_="elegir") if b["fotos"] else None,
                h("label", "Agregar fotos", h("input", type="file", name="nuevas", accept="image/*", multiple=True))),
              h("label", "Fecha y hora (Honduras)", h("input", type="datetime-local", name="fecha", value=local),
                h("small", "Vacía: sale apenas la aprobés.")),
              h("div", h("button", "Guardar y dejar por aprobar", class_="principal"),
                h("a", "Cancelar", href=f"/panel/borradores/{b['id']}", class_="boton"), class_="acciones"),
              method="post", enctype="multipart/form-data", class_="ficha", data_una_vez=True),
            sesion=sesion, aviso=aviso, volver=f"/panel/borradores/{b['id']}")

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
            celdas.append(h(
                "div", h("time", h("span", DIAS[dia.weekday()], class_="solo-cel"), f" {dia.day}", datetime=dia),
                (h("a", h("b", f"{t.hour % 12 or 12}:{t:%M} {'a' if t.hour < 12 else 'p'}m"),
                   h("span", b["texto"] or "(sin texto)"), self.estado(b["estado"]), href=f"/panel/borradores/{b['id']}",
                   class_=f"evento p-{b['pagina']}") for t, b in eventos),
                class_="dia" + (" hoy" if dia == hoy else "") + ("" if eventos else " libre")))
            dia += timedelta(days=1)
        sin_fecha = [b for b in self.a.listar(("borrador", "pendiente")) if not b["programado_para"]]
        return self.pagina(
            "calendario", f"{MESES[mes - 1].capitalize()} {anio}",
            h("div", h("a", f"‹ {MESES[anterior.month - 1]}", href=f"/panel/calendario?mes={anterior:%Y-%m}",
                       class_="boton"),
              h("a", "Hoy", href="/panel/calendario", class_="boton"),
              h("a", f"{MESES[siguiente.month - 1]} ›", href=f"/panel/calendario?mes={siguiente:%Y-%m}",
                class_="boton"), class_="meses"),
            h("div", (h("div", d, class_="cab") for d in DIAS), celdas, class_="mes"),
            not por_dia and h("div", self.vacio("No hay publicaciones con fecha en este mes."), class_="solo-cel"),
            sin_fecha and h("section", h("h2", "Sin fecha", h("small", len(sin_fecha))),
                            h("div", map(self.tarjeta, sin_fecha), class_="lista")),
            sesion=sesion)

    # -- Resultados ------------------------------------------------------------------------

    def resultados(self, sesion) -> Html:
        filas = self.a.resultados()
        medidas = [f for f in filas if f["medido"]]
        campos = (("alcance", "Personas alcanzadas"), ("reacciones", "Reacciones"), ("comentarios", "Comentarios"),
                  ("compartidos", "Compartidos"))
        ejemplo = any(f["es_ejemplo"] for f in medidas)
        return self.pagina(
            "resultados", "Resultados",
            ejemplo and h("p", "Los números de abajo son inventados, solo para mostrar cómo se verá.", class_="nota ojo"),
            medidas and h("dl", (h("div", h("dt", n), h("dd", f"{sum(f[c] or 0 for f in medidas):,}"))
                                 for c, n in campos), class_="totales"),
            h("div", (h("article",
                        self.foto(f["foto"]) if f["foto"] else h("span", "Sin foto", class_="sinfoto"),
                        h("div", h("div", self.etiqueta_pagina(f["pagina"]), self.ejemplo(f), class_="chapas"),
                          h("a", f["texto"] or "(sin texto)", href=f"/panel/borradores/{f['borrador_id']}",
                            class_="extracto"),
                          h("dl", (h("div", h("dd", f"{f[c]:,}" if f[c] is not None else "—"), h("dt", n))
                                   for c, n in campos), class_="metricas") if f["medido"] else
                          h("p", "Fue una publicación simulada: no tiene resultados." if f["simulado"]
                            else "Todavía sin medir.", class_="tenue"),
                          h("p", f"Salió {self.fecha(f['terminado'])}", class_="tenue")), class_="tarjeta")
                      for f in filas), class_="lista") if filas else self.vacio("Todavía no se ha publicado nada."),
            sesion=sesion)

    # -- Actividad -------------------------------------------------------------------------

    def actividad(self, sesion, actor: str | None) -> Html:
        filas = self.a.actividad(actor=actor)
        return self.pagina(
            "actividad", "Actividad",
            h("div", h("a", "Todos", href="/panel/actividad", aria_current=None if actor else "true"),
              (h("a", n, href="/panel/actividad?quien=" + _url(n), aria_current="true" if n == actor else None)
               for n in self.a.actores()), class_="filtros"),
            h("ol", (h("li", h("div", h("b", x["actor"]),
                               h("span", {"agente": "agente", "persona": "persona", "sistema": "servidor"}[x["tipo"]],
                                 class_="tenue"),
                               x["estado"] != "terminada" and h("span", x["estado"].replace("_", " "),
                                                                class_=f"estado a-{x['estado']}"),
                               self.ejemplo(x), class_="chapas"),
                       h("p", x["tarea"], self._ref(x)), x["detalle"] and h("p", x["detalle"], class_="tenue"),
                       h("p", self.fecha(x["creado"]), class_="tenue hora"), class_=f"t-{x['tipo']}") for x in filas),
              class_="linea") if filas else self.vacio("Sin actividad."),
            sesion=sesion)

    # -- Productos -------------------------------------------------------------------------

    def productos(self, sesion, aviso=None) -> Html:
        return self.pagina(
            "productos", "Productos",
            h("p", "De aquí salen los precios. Si un texto trae otro precio, no se puede aprobar.", class_="tenue"),
            h("div", (h("a", self.foto(p["foto"]) if p["foto"] else h("span", "Sin foto", class_="sinfoto"),
                        h("div", h("div", self.ejemplo(p), not p["activo"] and h("span", "Desactivado", class_="estado"),
                                   class_="chapas"),
                          h("b", p["nombre"]), h("p", mostrar(p["precio_centavos"]), class_="precio"),
                          h("p", self._vigencia(p), class_="tenue")),
                        href=f"/panel/productos/{p['id']}", class_="tarjeta") for p in self.a.productos()),
              class_="lista"),
            h("section", h("h2", "Agregar producto"), self._ficha_producto(sesion, None)),
            sesion=sesion, aviso=aviso)

    def producto(self, sesion, p: dict, aviso=None) -> Html:
        return self.pagina("productos", p["nombre"], self._ficha_producto(sesion, p), sesion=sesion, aviso=aviso,
                           volver="/panel/productos")

    def _vigencia(self, p: dict) -> str:
        hoy = self.a.reloj().astimezone(self.a.tz).date().isoformat()
        if p["vigente_hasta"] and p["vigente_hasta"] < hoy:
            return f"Venció el {_dmy(p['vigente_hasta'])}"
        partes = [f"{t} {_dmy(p[c])}" for t, c in (("desde", "vigente_desde"), ("hasta", "vigente_hasta")) if p[c]]
        return ("Vigente " + " ".join(partes)) if partes else "Sin fecha de vencimiento"

    def _ficha_producto(self, sesion, p: dict | None) -> Html:
        p = p or {}
        return h("form", self._csrf(sesion),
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
                 p and h("label", h("input", type="checkbox", name="activo", value="1", checked=bool(p["activo"])),
                         "Activo", class_="opcion"),
                 h("button", "Guardar" if p else "Agregar", class_="principal"), method="post",
                 action=f"/panel/productos/{p['id']}" if p else "/panel/productos",
                 enctype="multipart/form-data", class_="ficha", data_una_vez=True)


def entrar(csrf: str, simulado: bool, error: str = "") -> Html:
    return documento("Entrar", h(
        "main", h("h1", "Panel de publicaciones"), h("p", "Multiplanet", class_="tenue"),
        error and h("p", error, class_="nota error", role="alert"),
        h("form", h("input", type="hidden", name="csrf", value=csrf),
          h("label", "Usuario", h("input", name="usuario", autocomplete="username", autocapitalize="none", required=True,
                                  autofocus=True)),
          h("label", "Contraseña", h("input", type="password", name="clave", autocomplete="current-password",
                                     required=True)),
          h("button", "Entrar", class_="principal"), method="post", action="/panel/entrar", class_="ficha"),
        simulado and h("p", "Modo simulado: nada sale en Facebook.", class_="tenue"), class_="entrada"))


def mensaje(titulo: str, texto: str) -> Html:
    return documento(titulo, h("main", h("h1", titulo), h("p", texto),
                               h("a", "Ir al panel", href="/panel", class_="boton"), class_="entrada"))


def _dmy(iso: str) -> str:
    return "/".join(reversed(iso.split("-")))


def _url(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")
