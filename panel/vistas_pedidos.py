"""Las pantallas de pedidos, la calculadora y el equipo. Solo muestran: las reglas están en pedidos.py."""

from __future__ import annotations

import secrets
from datetime import date, timedelta
from urllib.parse import quote

from . import pedidos as reglas
from .archivos import url
from .datos import DIAS_LARGOS, MESES, hora_12
from .html import Html, h
from .marco import DIAS, Marco, csrf, dibujo, enlace_hoja, icono, nota, oculto, vacio
from .pedidos import ANTERIOR, CERRADOS, ENTREGAS, METODOS, NOMBRE_ESTADO, TIPOS, Pedidos, mostrar_telefono
from .precios import mostrar

GRUPOS = (("atrasado", "Atrasados"), ("hoy", "Hoy"), ("sin_fecha", "Sin fecha"), ("manana", "Mañana"),
          ("despues", "Después"))
COLUMNAS = (("falta", "Falta un dato"), ("nuevo", "Por hacer"), ("haciendo", "Haciéndose"), ("listo", "Listo"))
HORAS = [f"{h:02d}:{m}" for h in range(7, 21) for m in ("00", "30")]


class VistasPedidos:
    def __init__(self, pedidos: Pedidos, marco: Marco):
        self.p, self.m = pedidos, marco

    # -- piezas ----------------------------------------------------------------------------

    def _dia(self, iso: str) -> str:
        d, hoy = date.fromisoformat(iso), self.p.local().date()
        return {0: "Hoy", 1: "Mañana", -1: "Ayer"}.get((d - hoy).days, f"{DIAS[d.weekday()].capitalize()} {d.day} "
                                                       f"{MESES[d.month - 1][:3]}")

    def _tarde(self, p: dict) -> str:
        """Cuánto lleva atrasado, en palabras."""
        ahora = self.p.local()
        dias = (ahora.date() - date.fromisoformat(p["dia"])).days
        if dias:
            return "1 día tarde" if dias == 1 else f"{dias} días tarde"
        horas, minutos = map(int, p["hora"].split(":"))
        m = ahora.hour * 60 + ahora.minute - horas * 60 - minutos
        return f"{m} min tarde" if m < 60 else f"{m // 60} h {m % 60} min tarde"

    @staticmethod
    def _corto(p: dict) -> str:
        datos = [v for c in TIPOS[p["tipo"]][2] if (v := p["datos"].get(c.clave))]
        return " · ".join([TIPOS[p["tipo"]][0], *([p["detalle"]] if p["detalle"] else datos[:3])])

    def boleto(self, p: dict, elegido: int | None = None) -> Html:
        """Un pedido en una fila: cuándo, qué es, de quién, cómo va y cuánto debe."""
        cerrado = p["estado"] in CERRADOS
        tarde = p["cuando"] == "atrasado" and not cerrado
        dia = p["dia"] and self._dia(p["dia"])
        if cerrado:
            talon = [h("b", NOMBRE_ESTADO[p["estado"]], class_="corto"), dia and h("small", dia)]
        elif p["hora"]:
            numero, sufijo = hora_12(p["hora"]).split(" ", 1)
            talon = [h("span", h("b", numero), h("small", " ", sufijo)), h("small", dia)]
        else:
            talon = [h("b", dia, class_="corto"), h("small", "sin hora")] if dia else [h("b", "Sin fecha", class_="corto")]
        debe = p["saldo"] and h("span", "Debe ", h("b", mostrar(p["saldo"]))) or (
            p["pagado"] and h("span", "Pagado", class_="et listo")) or (
            p["precio_centavos"] is None and not cerrado and "Sin precio") or ""
        return h("a",
                 h("div", talon, class_="talon"),
                 self.muestra(p),
                 h("div", h("b", p["cliente"], class_="cliente"), h("p", self._corto(p), class_="que")),
                 h("p", tarde and h("span", self._tarde(p), class_="et tarde"),
                       p["estado"] in ("haciendo", "listo") and h(
                           "span", NOMBRE_ESTADO[p["estado"]] + (f" · {p['responsable']}" if p["responsable"] and
                                                                 p["estado"] == "haciendo" else ""), class_=f"et {p['estado']}"),
                       p["falta"] and not cerrado and h("span", f"Falta: {p['falta'][0][0].lower()}"
                                                        + (f" y {len(p['falta']) - 1} más" if len(p["falta"]) > 1 else ""),
                                                        class_="et falta"), class_="marcas"),
                 h("span", debe, class_="debe"),
                 href=f"/panel/pedidos/{p['id']}", class_="boleto" + (" atrasado" if tarde else " es-hoy" if p["cuando"] == "hoy"
                                                                     and not cerrado else ""),
                 aria_current="true" if p["id"] == elegido else None)

    def _grupos(self, filas: list[dict], elegido: int | None = None) -> list[Html]:
        r = []
        for clave, nombre in GRUPOS:
            suyas = [p for p in filas if p["cuando"] == clave]
            if suyas:
                r.append(h("section", h("h2", nombre, h("small", len(suyas))),
                           h("div", (self.boleto(p, elegido) for p in suyas), class_="boletos"), class_=f"grupo g-{clave}"))
        return r

    def _form(self, sesion, p: dict, que: str, texto, clase: str = "", *mas, **campos) -> Html:
        return h("form", csrf(sesion), oculto(que=que, version=p["version"], **campos), *mas,
                 h("button", texto, class_=clase or None), method="post", action=f"/panel/pedidos/{p['id']}/hacer",
                 data_una_vez=True)

    # -- el tablero ------------------------------------------------------------------------

    @staticmethod
    def muestra(p: dict) -> Html:
        """La foto del trabajo o, si no hay, su ícono en el color de ese tipo."""
        return h("img", src=f"/panel/pedidos/foto/{p['fotos'][0]['sha']}?m=1", alt="", loading="lazy", class_="muestra") if p["fotos"] else \
            h("span", icono(p["tipo"]), class_=f"muestra k-{p['tipo']}", aria_hidden="true")

    def para(self, p: dict) -> Html:
        """Para cuándo es, o cuánto lleva tarde."""
        if p["cuando"] == "atrasado":
            return h("span", self._tarde(p), class_="ficha-et tarde")
        dia = p["dia"] and self._dia(p["dia"])
        hora = p["hora"] and hora_12(p["hora"])
        return h("span", hora if hora and dia == "Hoy" else ", ".join(filter(None, (dia, hora))) or "Sin fecha", class_=f"ficha-et {p['estado']}")

    def paso(self, sesion, p: dict, volver: str = "pedidos") -> Html:
        """El siguiente paso, en un toque. Lo que lleva dinero o hay que pensar se hace en la ficha."""
        def avanzar(texto, clase="", **c):
            return self._form(sesion, p, "avanzar", texto, clase, volver=volver, **c)
        ficha = f"/panel/pedidos/{p['id']}"
        if p["estado"] == "nuevo" and p["falta"]:
            return self._whatsapp(p, reglas.mensaje_falta(p), "Preguntarle") if p["telefono"] else h("a", "Completar", href=f"{ficha}/editar", class_="boton")
        if p["estado"] == "nuevo":
            return avanzar("Empezar igual", igual=1) if p["reparo"] else avanzar("Empezar")
        if p["estado"] == "haciendo":
            return avanzar("Marcar listo")
        return h("div", p["telefono"] and self._whatsapp(p, reglas.mensaje_listo(p), "Avisarle"),
                 avanzar("Entregar", "principal") if not p["reparo"] else
                 h("a", f"Cobrar {mostrar(p['saldo'])}" if p["saldo"] else "Entregar", href=ficha, class_="boton principal"), class_="botones")

    def _tarjeta(self, sesion, p: dict) -> Html:
        falta = p["estado"] == "nuevo" and p["reparo"]
        return h("article",
                 h("a", self.muestra(p), h("h3", p["cliente"]), h("p", self._corto(p)), href=f"/panel/pedidos/{p['id']}"),
                 falta and h("p", falta.rstrip("."), class_="le-falta"),
                 h("p", self.para(p), p["estado"] == "haciendo" and p["responsable"] and h("small", p["responsable"]),
                   h("b", mostrar(p["precio_centavos"])) if p["precio_centavos"] is not None else None, class_="al-pie"),
                 self.paso(sesion, p), class_="trabajo", data_id=p["id"])

    def lista(self, sesion, q: str = "", quien: str = "", aviso=None, seccion: str = "pedidos") -> Html:
        filas, gente, hoy = self.p.buscar(q) if q else self.p.abiertos(quien or None), self.p.gente(), self.p.local()
        buscador = h("form", h("button", icono("buscar"), aria_label="Buscar"),
                     h("input", type="search", name="q", value=q, placeholder="Nombre, teléfono o detalle", aria_label="Buscar pedidos"),
                     method="get", action="/panel/pedidos", class_="buscador", role="search")
        filtros = not q and len(gente) > 1 and h(
            "nav", h("a", "Todos", href="/panel/pedidos", aria_current=None if quien else "true"),
            (h("a", n, href=f"/panel/pedidos?quien={_url(n)}", aria_current="true" if n == quien else None) for n in gente),
            class_="filtros", aria_label="Quién lo lleva")
        tarde, de_hoy = (sum(p["cuando"] == c for p in filas) for c in ("atrasado", "hoy"))
        dice = f"{DIAS_LARGOS[hoy.weekday()].capitalize()} {hoy.day} de {MESES[hoy.month - 1]}"
        if q:
            cuerpo = [h("p", f"{len(filas)} con «{q}». ", h("a", "Ver los de ahora", href="/panel/pedidos"), class_="tenue"),
                      h("div", map(self.boleto, filas), class_="boletos") if filas else vacio("No encontré ninguno. Probá con el teléfono.", dibujo="buscar")]
        elif filas:
            dice += "".join((f". {de_hoy} para hoy" if de_hoy else "", f"{' y' if de_hoy else '.'} {tarde} {'atrasado' if tarde == 1 else 'atrasados'}" if tarde else "")) + "."
            grupos = {k: [] for k, _ in COLUMNAS}
            for p in filas:
                grupos["falta" if p["estado"] == "nuevo" and p["falta"] else p["estado"]].append(p)
            cuerpo = [h("div", (h("section", h("h2", n, h("small", len(grupos[k]))), [self._tarjeta(sesion, p) for p in grupos[k][:40]],
                                  len(grupos[k]) > 40 and h("p", f"Y {len(grupos[k]) - 40} más. Buscalos por nombre.", class_="tenue"), class_=f"c-{k}")
                                for k, n in COLUMNAS), class_="tablero")]
        else:
            cuerpo = [vacio("No hay pedidos pendientes.", h("p", "Cuando alguien pida algo, anotalo y aparece aquí."), dibujo="detalle")]
        return self.m.pagina(seccion, "Pedidos", filtros, *cuerpo, sesion=sesion, aviso=aviso, clase="de-pedidos", refrescar_cada=0 if q else 60,
                             junto=[h("p", dice), buscador])

    # -- anotar y editar -------------------------------------------------------------------

    def cuando_de(self, form) -> tuple[str, str]:
        hoy = self.p.local().date()
        cuando = str(form.get("cuando", ""))
        dia = {"hoy": hoy.isoformat(), "manana": (hoy + timedelta(days=1)).isoformat()}.get(cuando) or (
            str(form.get("dia", "")) if cuando == "otro" else "")
        return dia, str(form.get("hora", "")) if dia else ""

    @staticmethod
    def _opciones(nombre: str, opciones, elegida: str | None, con_icono: bool = False, exigido: bool = False) -> Html:
        """Botones grandes en vez de un menú desplegable: se ve todo y se elige de un toque."""
        return h("div", (h("label", h("input", type="radio", name=nombre, value=v, checked=v == elegida, required=exigido),
                           h("span", con_icono and icono(v), n)) for v, n in opciones), class_="elegibles" + (" con-dibujo" if con_icono else ""))

    def _campos_del_tipo(self, tipo: str, valor) -> Html:
        def campo(c: reglas.Campo) -> Html:
            nombre, v = f"d_{tipo}_{c.clave}", valor(tipo, c.clave)
            etiqueta = [c.nombre, not c.exigido and h("small", " (opcional)")]
            if c.opciones:
                return h("fieldset", h("legend", etiqueta), self._opciones(nombre, [(o, o) for o in c.opciones], v))
            return h("label", etiqueta, h("input", name=nombre, value=v, maxlength=300, autocomplete="off",
                                          inputmode="numeric" if c.numero else None))
        return h("div", map(campo, TIPOS[tipo][2]), class_=f"del-tipo t-{tipo}")

    def _selector_hora(self, hora: str | None) -> Html:
        horas = sorted({*HORAS, *([hora] if hora and hora[:2].isdigit() and len(hora) == 5 else [])})
        return h("label", "Hora", h("select", h("option", "Sin hora", value=""),
                                    (h("option", hora_12(x), value=x, selected=x == hora) for x in horas), name="hora"))

    def _gente(self, elegido: str) -> Html:
        return h("label", "Quién lo hace", h("small", " (opcional)"),
                 h("input", name="responsable", value=elegido, list="gente", maxlength=40, autocomplete="off"),
                 h("datalist", (h("option", value=n) for n in self.p.gente()), id="gente"))

    def nuevo(self, sesion, v: dict, llave: str, aviso=None) -> Html:
        g = lambda k: str(v.get(k) or "")  # noqa: E731
        tipos = [(t, TIPOS[t][0]) for t in TIPOS]
        con_ia = bool(self.p.ajuste("ia_cuenta") and self.p.ajuste("ia_llave"))
        return self.m.pagina(
            "pedidos", "Anotar pedido",
            h("form", csrf(sesion), h("input", type="hidden", name="llave", value=llave),
              oculto(**{k: v[k] for k in ("chat", "propuesta") if v.get(k)}),
              v.get("fotos_chat") and h("fieldset", h("legend", "Fotos del chat que van con el pedido"), h("div", (
                  h("label", h("input", type="checkbox", name="foto_chat", value=s, checked=True),
                    h("span", h("img", src=f"/panel/chats/foto/{s}?m=1", alt=f"Foto {i} del chat"))) for i, s in enumerate(v["fotos_chat"], 1)),
                  class_="elegir-fotos")),
              h("label", "¿Qué quiere?", h("textarea", g("detalle"), name="detalle", rows=4, maxlength=2000,
                                           placeholder="Pegá aquí lo que escribió, o anotá lo que dice en el mostrador")),
              con_ia and h("div", h("button", "Llenar el pedido con esto", type="button", id="llenar", class_="solo-js"),
                           h("button", "Volver a lo que escribió", type="button", id="antes", class_="enlace", hidden=True),
                           h("p", id="llenado", role="status", class_="tenue"), class_="botones llenar"),
              h("fieldset", h("legend", "¿Qué es?"), self._opciones("tipo", tipos, g("tipo"), True, True)),
              h("div", h("label", "Nombre del cliente", h("input", name="cliente", value=g("cliente"), maxlength=80,
                                                          autocomplete="off")),
                h("label", "WhatsApp", h("input", type="tel", name="telefono", value=g("telefono"), maxlength=30,
                                         autocomplete="off")), class_="dos"),
              h("fieldset", h("legend", "¿Para cuándo?"),
                self._opciones("cuando", (("hoy", "Hoy"), ("manana", "Mañana"), ("otro", "Otro día"), ("", "No dijo")),
                               g("cuando")),
                h("div", h("label", "Día", h("input", type="date", name="dia", value=g("dia"),
                                             min=self.p.local().date()), class_="otro-dia"),
                  self._selector_hora(g("hora")), class_="dos con-cuando")),
              h("details", h("summary", h("span", "Más datos ", h("small", "(si ya los tenés)"))),
                h("div", (self._campos_del_tipo(t, lambda t, c: g(f"d_{t}_{c}")) for t in TIPOS), class_="tipos"),
                h("fieldset", h("legend", "¿Cómo se entrega?"), self._opciones("entrega", ENTREGAS.items(), g("entrega")),
                  h("label", "Dirección", h("input", name="direccion", value=g("direccion"), maxlength=300), class_="envio")),
                h("div", h("label", "Precio en lempiras", h("input", name="precio", value=g("precio"), inputmode="decimal",
                                                            placeholder="0.00", autocomplete="off")),
                  self._gente(g("responsable")), class_="dos"),
                h("label", "Enlace de Pinterest o de la foto", h("input", type="url", name="enlace", value=g("enlace"),
                                                                 maxlength=500)),
                h("label", "Fotos de referencia", h("input", type="file", name="fotos", accept="image/*", multiple=True)),
                h("label", "¿Qué le gusta de la foto?", h("input", name="gusta", value=g("gusta"), maxlength=500)),
                open=bool(aviso or g("precio")), class_="mas"),
              h("div", h("button", "Guardar pedido", class_="principal"),
                h("p", "Si falta algo, te digo qué preguntarle.", class_="tenue"), class_="pie-form"),
              method="post", enctype="multipart/form-data", action="/panel/pedidos/nuevo", class_="ficha pedido", data_hoja=url("hoja.js"),
              data_una_vez=True),
            sesion=sesion, aviso=aviso, volver=f"/panel/chats/{v['chat']}" if v.get("fotos_chat") is not None else "/panel/pedidos",
            clase="angosta", guiones=("pedido.js",) if con_ia else ())

    def editar(self, sesion, p: dict, aviso=None, precio: str | None = None) -> Html:
        g = lambda k: str(p.get(k) or "")  # noqa: E731
        if precio is None:
            precio = f"{p['precio_centavos'] / 100:.2f}" if p["precio_centavos"] is not None else ""
        datos = p.get("datos") or {}
        return self.m.pagina(
            "pedidos", f"Cambiar el pedido de {p['cliente'] or 'cliente'}",
            h("form", csrf(sesion), h("input", type="hidden", name="version", value=p["version"]),
              h("div", h("label", "Precio en lempiras", h("input", name="precio", value=precio, inputmode="decimal",
                                                          placeholder="0.00", autocomplete="off")),
                self._gente(g("responsable")), class_="dos"),
              h("div", h("label", "Día", h("input", type="date", name="dia", value=g("dia"))), self._selector_hora(g("hora")),
                class_="dos"),
              h("fieldset", h("legend", "¿Cómo se entrega?"), self._opciones("entrega", ENTREGAS.items(), g("entrega")),
                h("label", "Dirección", h("input", name="direccion", value=g("direccion"), maxlength=300), class_="envio")),
              h("div", (self._campos_del_tipo(t, lambda t, c: datos.get(c, "") if t == p["tipo"] else "") for t in TIPOS),
                class_="tipos"),
              h("label", "Lo que pidió, con sus palabras", h("textarea", g("detalle"), name="detalle", rows=3, maxlength=2000)),
              h("label", "Enlace de Pinterest o de la foto", h("input", type="url", name="enlace", value=g("enlace"),
                                                               maxlength=500)),
              h("label", "¿Qué le gusta de la foto?", h("input", name="gusta", value=g("gusta"), maxlength=500)),
              h("div", h("label", "Nombre del cliente", h("input", name="cliente", value=g("cliente"), maxlength=80)),
                h("label", "WhatsApp", h("input", type="tel", name="telefono", value=mostrar_telefono(g("telefono"))
                                         if g("telefono").isdigit() else g("telefono"), maxlength=30)), class_="dos"),
              h("details", h("summary", "Cambiar qué es: ", TIPOS[p["tipo"]][0] if p["tipo"] in TIPOS else "elegí"),
                self._opciones("tipo", [(t, TIPOS[t][0]) for t in TIPOS], p["tipo"], True), class_="mas"),
              h("div", h("button", "Guardar cambios", class_="principal"), class_="pie-form"),
              method="post", action=f"/panel/pedidos/{p['id']}/editar", class_="ficha pedido", data_una_vez=True),
            sesion=sesion, aviso=aviso, volver=f"/panel/pedidos/{p['id']}", clase="angosta")

    # -- ficha -----------------------------------------------------------------------------

    @staticmethod
    def _whatsapp(p: dict, texto: str, boton: str, clase: str = "boton") -> Html:
        return h("a", boton, href=reglas.whatsapp(p["telefono"], texto), target="_blank", rel="noopener noreferrer",
                 class_=f"{clase} wa")

    def _siguiente(self, sesion, p: dict) -> list:
        """Un botón principal que dice qué toca ahora, y al lado la otra salida."""
        def avanzar(texto, clase="principal", **c):
            return self._form(sesion, p, "avanzar", texto, clase, **c)
        if p["estado"] == "nuevo":
            if p["falta"]:
                return [self._whatsapp(p, reglas.mensaje_falta(p), "Preguntarle por WhatsApp", "boton principal"),
                        avanzar("Empezar igual", "", igual=1)]
            if p["precio_centavos"] is None:
                return [h("a", "Poner el precio", href=f"/panel/pedidos/{p['id']}/editar", class_="boton principal"),
                        avanzar("Empezar igual", "", igual=1)]
            if p["reparo"]:
                return [self._whatsapp(p, reglas.mensaje_resumen(p), "Mandarle el resumen", "boton principal"),
                        self._form(sesion, p, "confirmar", "Ya confirmó")]
            return [avanzar("Empezar a hacerlo")]
        if p["estado"] == "haciendo":
            return [avanzar("Marcar listo")]
        if p["estado"] == "listo":
            if p["saldo"]:
                return [h("details", h("summary", f"Cobrar {mostrar(p['saldo'])} y entregar", class_="boton principal"),
                          h("div", h("p", "¿Cómo pagó?"),
                            (self._form(sesion, p, "cobrar", m, "", metodo=m, saldo=p["saldo"], llave=secrets.token_urlsafe(16))
                             for m in METODOS), class_="arriba-de-barra"), class_="cobrar"),
                        avanzar("Entregar debiendo", "", igual=1)]
            return [avanzar("Entregar", igual=1) if p["reparo"] else avanzar("Entregar")]
        return []

    def _dinero(self, sesion, p: dict) -> Html:
        abierto = p["estado"] != "cancelado"
        return h("section", h("h2", "Dinero"),
                 h("dl", h("div", h("dt", "Total"), h("dd", mostrar(p["precio_centavos"]) if p["precio_centavos"] is not None
                                                      else h("a", "Poner precio", href=f"/panel/pedidos/{p['id']}/editar"))),
                   (h("div", h("dt", f"{x['metodo']} · {self.m.fecha(x['creado'])} · {x['usuario']}"),
                      h("dd", h("s", mostrar(x["centavos"])) if x["anulado_por"] else mostrar(x["centavos"]),
                        not x["anulado_por"] and abierto and h("details", h("summary", "Anular", class_="enlace"),
                                                               self._form(sesion, p, "anular", "Sí, anular este pago",
                                                                          "peligro", pago=x["id"]))))
                    for x in p["pagos"]),
                   p["precio_centavos"] is not None and h("div", h("dt", "Debe"), h("dd", mostrar(p["saldo"])), class_="total"),
                   class_="cuenta"),
                 p["saldo"] > 0 and abierto and h(
                     "details", h("summary", "Anotar un pago", class_="boton"),
                     h("form", csrf(sesion), oculto(que="pagar", llave=secrets.token_urlsafe(16)),
                       h("label", "¿Cuánto?", h("input", name="monto", inputmode="decimal", required=True, autocomplete="off",
                                                value=f"{p['saldo'] / 100:.2f}")),
                       self._opciones("metodo", [(m, m) for m in METODOS], None, exigido=True),
                       h("button", "Guardar pago", class_="principal"),
                       h("p", "Una transferencia se anota cuando el dinero ya está en la cuenta, no con la foto del recibo.",
                         class_="tenue"), method="post", action=f"/panel/pedidos/{p['id']}/hacer", class_="ficha",
                       data_una_vez=True), class_="desplegar"), class_="dinero")

    def _mensajes(self, p: dict) -> Html:
        """Lo que se le puede mandar, a la vista antes de abrir WhatsApp."""
        lista = []
        if p["falta"] and p["estado"] != "listo":
            lista.append(("Lo que falta preguntar", reglas.mensaje_falta(p)))
        elif p["estado"] in ("nuevo", "haciendo") and p["precio_centavos"] is not None:
            lista.append(("Resumen para confirmar", reglas.mensaje_resumen(p)))
        if p["estado"] == "listo":
            lista.append(("Avisar que está listo", reglas.mensaje_listo(p)))
        return h("section", h("h2", "Mensajes"), [
            h("div", h("h3", t), h("p", m.replace("*", ""), class_="globo-wa"),
              h("div", self._whatsapp(p, m, "Abrir en WhatsApp"),
                h("button", "Copiar", type="button", data_copiar=m, class_="solo-js"), class_="botones"), class_="mensaje")
            for t, m in lista], class_="mensajes") if lista else Html("")

    def ficha(self, sesion, p: dict, aviso=None) -> Html:
        cerrado = p["estado"] in CERRADOS
        tarde = p["cuando"] == "atrasado" and not cerrado
        campos = [(c, p["datos"][c.clave]) for c in TIPOS[p["tipo"]][2] if p["datos"].get(c.clave)]
        cuando = f"{self._dia(p['dia'])}{', ' + hora_12(p['hora']) if p['hora'] else ''}" if p["dia"] else "Sin fecha"
        cabeza = h("div",
                   h("p", TIPOS[p["tipo"]][0], class_="que"),
                   h("p", cuando.replace(" a. m.", "\u00a0a.\u00a0m.").replace(" p. m.", "\u00a0p.\u00a0m."), class_="cuando" + (" atrasada" if tarde else "")),
                   h("p", tarde and h("span", self._tarde(p), class_="et tarde"),
                     p["estado"] == "cancelado" and h("span", "Cancelado", class_="et tarde"),
                     p["confirmado_ok"] and h("span", "Confirmado por el cliente", class_="et listo"),
                     p["responsable"] and h("span", f"Lo hace {p['responsable']}", class_="et"), class_="marcas"), class_="cabeza")
        orden = ("nuevo", "haciendo", "listo", "entregado")
        camino = p["estado"] in orden and h("ol", (
            h("li", NOMBRE_ESTADO[e], class_="ya" if i < orden.index(p["estado"]) or p["estado"] == "entregado" else None,
              aria_current="step" if e == p["estado"] else None) for i, e in enumerate(orden)), class_="camino")
        falta = p["falta"] and not cerrado and h(
            "section", h("h2", "Falta preguntar", h("small", len(p["falta"]))),
            h("ul", (h("li", q) for _, q in p["falta"])),
            h("a", "Anotar lo que contestó", href=f"/panel/pedidos/{p['id']}/editar", class_="boton"), class_="por-preguntar")
        detalle = h("section", h("h2", "Pedido"),
                    p["detalle"] and h("p", p["detalle"], class_="dicho"),
                    h("dl", (h("div", h("dt", c.nombre), h("dd", v, class_="grande" if c.grande else None)) for c, v in campos),
                      p["entrega"] and h("div", h("dt", "Entrega"), h("dd", ENTREGAS[p["entrega"]],
                                                                      p["direccion"] and h("p", p["direccion"]))),
                      p["gusta"] and h("div", h("dt", "Le gusta de la foto"), h("dd", p["gusta"])),
                      p["enlace"] and h("div", h("dt", "Referencia"), h("dd", h("a", "Abrir el enlace", href=p["enlace"],
                                                                                target="_blank", rel="noopener noreferrer"))),
                      p["telefono"] and h("div", h("dt", "WhatsApp"), h("dd", h("a", mostrar_telefono(p["telefono"]),
                                                                                href=f"https://wa.me/{p['telefono']}",
                                                                                target="_blank", rel="noopener noreferrer"))),
                      class_="datos"),
                    not cerrado and h("a", "Cambiar", href=f"/panel/pedidos/{p['id']}/editar", class_="boton"))
        idea = "" if cerrado else reglas.ideas(p)
        fotos = h("section", h("h2", "Fotos"),
                  idea and h("div", (h("a", icono("buscar"), n, href=u + quote(idea), target="_blank", rel="noopener noreferrer", class_="boton") for n, u in (
                      ("Ideas en Pinterest", "https://www.pinterest.com/search/pins/?q="), ("Ideas en Google", "https://www.google.com/search?udm=2&q="))), class_="botones"),
                  idea and p["fotos"] and h("p", "Para buscar una igual: abrí la foto, clic derecho y «Buscar con Google Lens».", class_="tenue"),
                  p["fotos"] and h("div", (h("a", h("img", src=f"/panel/pedidos/foto/{f['sha']}?m=1", loading="lazy",
                                                    alt="Diseño" if f["clase"] == "diseno" else "Referencia del cliente"),
                                             h("small", "Diseño" if f["clase"] == "diseno" else "Referencia"),
                                             href=f"/panel/pedidos/foto/{f['sha']}", target="_blank") for f in p["fotos"]),
                                   class_="miniaturas"),
                  p["fotos"] and h("a", icono("impresion"), "Armar hoja", href=enlace_hoja(
                      [f"/panel/pedidos/foto/{f['sha']}" for f in p["fotos"]], p["detalle"]), class_="boton"),
                  p["fotos"] and p["tipo"] == "topper" and h("a", icono("topper"), "Hacer el topper", href=enlace_hoja(
                      [f"/panel/pedidos/foto/{p['fotos'][0]['sha']}"], a="topper", nombre=p["datos"].get("nombre", ""), edad=p["datos"].get("edad", "")), class_="boton"),
                  not cerrado and h("details", h("summary", "Agregar foto", class_="boton"), h(
                      "form", csrf(sesion), oculto(que="foto"),
                      h("label", "Foto", h("input", type="file", name="fotos", accept="image/*", multiple=True, required=True)),
                      self._opciones("clase", (("referencia", "Lo que quiere"), ("diseno", "Nuestro diseño")), "referencia"),
                      h("button", "Subir", class_="principal"), method="post", enctype="multipart/form-data",
                      action=f"/panel/pedidos/{p['id']}/hacer", class_="ficha", data_una_vez=True), class_="desplegar"),
                  class_="fotos-pedido") if p["fotos"] or not cerrado else None
        historia = h("details", h("summary", "Historial"), h("ul", (
            h("li", h("b", x["que"]), h("span", f" · {x['usuario']} · {self.m.fecha(x['creado'])}", class_="tenue"),
              x["detalle"] and h("p", x["detalle"])) for x in self.p.historia(p["id"]))), class_="historia")
        otros = h("div",
                  p["estado"] in ANTERIOR and self._form(sesion, p, "devolver",
                                                         f"Devolver a «{NOMBRE_ESTADO[ANTERIOR[p['estado']]].lower()}»"),
                  not cerrado and h("details", h("summary", "Cancelar pedido", class_="boton"), self._form(
                      sesion, p, "cancelar", "Sí, cancelarlo", "peligro",
                      h("label", "¿Por qué? (opcional)", h("input", name="motivo", maxlength=300))), class_="desplegar"),
                  cerrado and h("a", "Repetir este pedido", href="/panel/pedidos/nuevo?" + _consulta(p), class_="boton"),
                  class_="botones otros")
        reparo = p["reparo"] and not p["falta"] and not cerrado and p["estado"] == "nuevo" and nota("ojo", p["reparo"])
        abiertos = self.p.abiertos()[:60]
        return self.m.pagina(
            "pedidos", p["cliente"], camino, h("div", h("div", reparo, falta, detalle, fotos, class_="col"),
                                       h("div", self._dinero(sesion, p), self._mensajes(p), otros, historia, class_="col"),
                                       class_="columnas"),
            sesion=sesion, aviso=aviso, volver="/panel/pedidos", clase="ficha-pedido",
            barra=self._siguiente(sesion, p) or None,
            junto=[cabeza, h("aside", h("h2", "Pendientes"), self._grupos(abiertos, p["id"]), class_="al-lado")])

    # -- calculadora -----------------------------------------------------------------------

    def calcular(self, sesion, v: dict | None = None, r: dict | None = None, aviso=None) -> Html:
        v = v or {}
        tarifas = self.p.tarifas()
        nombres = list(dict.fromkeys(t["nombre"] for t in tarifas))
        form = h("form", csrf(sesion), h("fieldset", h("legend", "¿Qué es?"),
                                         self._opciones("nombre", [(n, n) for n in nombres], str(v.get("nombre") or "")
                                                        or (nombres[0] if len(nombres) == 1 else None), exigido=True)),
                 h("label", "Subí el PDF para contar las páginas",
                   h("input", type="file", name="pdf", accept="application/pdf,.pdf"),
                   h("small", "Se cuenta y se borra: el documento del cliente no se guarda.")),
                 h("div", h("label", "O escribí las páginas", h("input", name="paginas", inputmode="numeric",
                                                                value=(r or {}).get("paginas") or v.get("paginas") or "")),
                   h("label", "Copias", h("input", name="copias", inputmode="numeric", value=v.get("copias") or 1,
                                          required=True)), class_="dos"),
                 h("button", "Calcular", class_="principal"), method="post", enctype="multipart/form-data",
                 action="/panel/calcular", class_="ficha", data_una_vez=True)
        resultado = r and h(
            "section", h("p", mostrar(r["centavos"]), class_="cifra"),
            h("p", f"{r['paginas']} {'página' if r['paginas'] == 1 else 'páginas'} × {r['copias']} "
                   f"{'copia' if r['copias'] == 1 else 'copias'} = {r['impresiones']} a {mostrar(r['centavos_cada_una'])} "
                   f"cada una ({r['tarifa']})."),
            h("a", "Anotar el pedido con esto", href="/panel/pedidos/nuevo?" + _consulta_impresion(r), class_="boton"),
            class_="resultado", role="status")
        editar = sesion["dueno"] and h(
            "section", h("h2", "Tus tarifas"),
            tarifas and h("ul", (h("li", h("span", t["nombre"], h("small", f" desde {t['desde']}")), h("b", mostrar(t["centavos"])),
                                   h("form", csrf(sesion), oculto(que="quitar", tarifa=t["id"]),
                                     h("button", "Quitar", class_="enlace"), method="post", action="/panel/calcular"))
                                 for t in tarifas), class_="tarifas"),
            h("form", csrf(sesion), oculto(que="tarifa"),
              h("label", "Nombre", h("input", name="nombre", required=True, maxlength=60, placeholder="Carta, blanco y negro",
                                     list="tarifas"), h("datalist", (h("option", value=n) for n in nombres), id="tarifas")),
              h("div", h("label", "Precio por página", h("input", name="precio", inputmode="decimal", required=True,
                                                         placeholder="0.00")),
                h("label", "Desde cuántas", h("input", name="desde", inputmode="numeric", required=True, value=1)), class_="dos"),
              h("p", "Para precio por mayor, agregá la misma con otro «desde».", class_="tenue"),
              h("button", "Guardar tarifa"), method="post", action="/panel/calcular", class_="ficha", data_una_vez=True))
        return self.m.pagina(
            "calcular", "Calcular impresión", resultado,
            form if tarifas else vacio("Todavía no hay tarifas.", h("p", "Agregá abajo cuánto cobran por página." if
                                                                    sesion["dueno"] else "Pedile al dueño que las ponga."),
                                       dibujo="calcular"),
            editar, sesion=sesion, aviso=aviso, clase="angosta",
            volver="/panel/trabajo")

    # -- del dueño -------------------------------------------------------------------------

    def ajustes(self, sesion) -> Html:
        dueno, todo = sesion["dueno"], self.m._todo(sesion)
        enlaces = [todo and ("agentes", "Agentes", "Quién trabaja, sus reglas y su conexión", "/panel/agentes"),
                   todo and ("productos", "Productos y precios", "De aquí salen los precios que se publican", "/panel/productos"),
                   ("calcular", "Calcular impresión", "Contar páginas y cobrar bien" + (". Tus tarifas" if dueno else ""),
                    "/panel/calcular"),
                   dueno and ("respuestas", "Respuestas listas", "Los mensajes que copian para contestar", "/panel/respuestas"),
                   dueno and ("publicaciones", "IA para toppers", "La ayuda gratis de Cloudflare: conectarla y ver cuánto queda", "/panel/ia"),
                   dueno and ("chats", "WhatsApp", "Conectar las líneas y ver los chats", "/panel/chats/conexion"),
                   dueno and ("gente", "Equipo", "Quién puede entrar a los pedidos", "/panel/equipo"),
                   dueno and ("resultados", "Cómo van los pedidos", "Atrasos y qué piden más", "/panel/pedidos/numeros"),
                   todo and ("actividad", "Actividad", "Todo lo que hicieron los agentes y vos", "/panel/actividad")]
        return self.m.pagina(
            "ajustes", "Ajustes",
            h("ul", (h("li", h("a", dibujo(i), h("div", h("b", n), h("p", d, class_="tenue")), icono("sigue"), href=r))
                     for i, n, d, r in filter(None, enlaces)), class_="menu"),
            not dueno and h("a", icono("gente"), "Cambiar de persona", href=f"/panel/turno/{self.p.enlace()}", class_="boton"),
            h("form", csrf(sesion), h("button", icono("salir"), f"Salir ({sesion['usuario']})"), method="post",
              action="/panel/salir"), sesion=sesion, clase="angosta")

    def equipo(self, sesion, enlace: str, aviso=None) -> Html:
        gente = [u for u in self.p.equipo() if u["activo"]]

        def form(que, texto, *mas, clase=None, **campos):
            return h("form", csrf(sesion), oculto(que=que, **campos), *mas, h("button", texto, class_=clase), method="post", action="/panel/equipo",
                     data_una_vez=True, class_="ficha" if mas else None)
        return self.m.pagina(
            "ajustes", "Equipo",
            h("section", h("h2", "El enlace para entrar"),
              h("p", "Es siempre el mismo para todos. Lo abren, tocan su nombre y ya: sin contraseña. Guardalo en favoritos en la compu de la tienda."),
              h("label", "Enlace", h("input", value=enlace, readonly=True)),
              h("div", h("button", "Copiar enlace", type="button", data_copiar=enlace, class_="principal solo-js"), h("a", "Abrirlo", href=enlace, class_="boton"),
                class_="botones"),
              h("p", "Mandalo solo a tu gente: quien lo tenga ve los chats, los pedidos y los teléfonos de los clientes, y puede contestar. No pueden publicar ni cambiar precios.", class_="tenue")),
            h("section", h("h2", "Quiénes trabajan"),
              gente and h("ul", (h("li", h("span", u["nombre"]), form("sacar", "Quitar", clase="enlace", nombre=u["nombre"])) for u in gente), class_="tarifas"),
              form("agregar", "Agregar", h("label", "Nombre", h("input", name="nombre", required=True, minlength=2, maxlength=30, autocomplete="off")), clase="principal")),
            h("details", h("summary", "Cambiar el enlace"), h("p", "Si alguien ya no trabaja con ustedes o el enlace se regó. El de ahora deja de servir y todos entran con el nuevo.", class_="tenue"),
              form("enlace", "Hacer un enlace nuevo"), class_="mas"),
            sesion=sesion, aviso=aviso, clase="angosta", volver="/panel/ajustes")

    def numeros(self, sesion) -> Html:
        n = self.p.numeros()
        mayor = max((c for _, c in n["por_tipo"]), default=1)
        cuerpo = [vacio("Todavía no hay pedidos anotados.", dibujo="resultados")] if not (n["anotados"] or n["entregados"]) else [
            h("dl", h("div", h("dd", n["anotados"]), h("dt", "anotados")), h("div", h("dd", n["entregados"]), h("dt", "entregados")),
              h("div", h("dd", f"{n['tarde']} de {n['con_fecha']}"), h("dt", "entregados tarde")),
              h("div", h("dd", n["con_reparo"]), h("dt", "empezados o entregados con algo pendiente")),
              h("div", h("dd", n["cancelados"]), h("dt", "cancelados")), class_="cifras"),
            h("section", h("h2", "Qué piden"), h("ul", (
                h("li", h("span", nombre), h("meter", str(c), min=0, max=mayor, value=c), h("b", c))
                for nombre, c in n["por_tipo"]), class_="barras"))]
        return self.m.pagina("ajustes", "Cómo van los pedidos", h("p", f"Últimos {n['dias']} días.", class_="tenue"), *cuerpo,
                             sesion=sesion, clase="angosta", volver="/panel/ajustes")


def _url(s: str) -> str:
    from urllib.parse import quote
    return quote(s, safe="")


def _consulta(p: dict) -> str:
    """Para repetir un pedido: todo menos la fecha, el pago y la confirmación."""
    from urllib.parse import urlencode
    q = {k: p[k] for k in ("tipo", "cliente", "detalle", "entrega", "direccion", "enlace", "gusta") if p[k]}
    if p["telefono"]:
        q["telefono"] = mostrar_telefono(p["telefono"])
    if p["precio_centavos"] is not None:
        q["precio"] = f"{p['precio_centavos'] / 100:.2f}"
    return urlencode(q | {f"d_{p['tipo']}_{k}": v for k, v in p["datos"].items()})


def _consulta_impresion(r: dict) -> str:
    from urllib.parse import urlencode
    return urlencode({"tipo": "impresion", "d_impresion_paginas": r["paginas"], "d_impresion_copias": r["copias"],
                      "detalle": r["tarifa"], "precio": f"{r['centavos'] / 100:.2f}"})
