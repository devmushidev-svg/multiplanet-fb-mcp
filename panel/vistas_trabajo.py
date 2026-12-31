"""El trabajo al lado del chat: qué pidió, la hoja lista para imprimir y los tres pasos (preparar, avisar, entregar). También las piezas
que comparten las herramientas de imprimir. Sale al lado de cada chat y, para quien atiende de frente, en Trabajo."""

from __future__ import annotations

import json
import secrets

from .archivos import url
from .html import Html, h
from .marco import csrf, icono, oculto

OPCIONES = (("hoja", "impresion", "Imprimir"), ("topper", "imagen", "Imágenes"), ("texto", "documento", "Documento"))
PAPELES = (("carta", "Carta"), ("oficio", "Oficio"), ("a4", "A4"), ("legal", "Legal"), ("tabloide", "Tabloide"))


def panel(sesion, *arriba, dicho: str = "", lee: dict | None = None, leer: str = "", telefono: str = "", cliente: str = "",
          chat: int | None = None, docs: list[int] = (), que: dict | None = None) -> Html:
    """`lee`: lo que ya se entendió. `leer`: a dónde pedir que se lea. trabajo.js llena lo demás; sin él quedan las opciones."""
    bien = Html('<svg class="palomon" viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.5 4.5 4.500L19 7.500"/></svg>')
    return h(
        "section",
        h("a", icono("atras"), "Volver al chat" if chat else "Volver", href="#chat", class_="volver"),
        h("div", h("div", h("h2", id="pidio", role="status"), h("p", id="t-cuando")),
          h("form", csrf(sesion), oculto(llave=secrets.token_urlsafe(16), tipo="", telefono=telefono, **({"chat": chat, "cliente": cliente} if chat else {})),
            h("div", id="t-mas"), not chat and h("input", name="cliente", maxlength=80, required=True, autocomplete="off", placeholder="Nombre del cliente", aria_label="Nombre del cliente"),
            h("button", "Guardar pedido"), method="post", action="/panel/pedidos/nuevo", id="t-guardar", hidden=True, data_una_vez=True), class_="tit"),
        chat and h("nav", (h("button", n, type="button", data_paso=k) for k, n in enumerate(("Preparar", "Avisar", "Entregar"))), class_="pasos-t", id="t-pasos",
                   aria_label="Pasos del trabajo", hidden=True),
        h("div", h("p"), h("a", "Preguntarle", href="#", target="_blank", rel="noopener noreferrer", class_="boton wa"), class_="pregunta", id="t-falta", hidden=True),
        h("div", (h("a", icono(i), n, href=f"/panel/{r}", data_ir=r) for r, i, n in OPCIONES), class_="seg opciones", id="t-opciones"),
        h("div", h("div", id="t-marco"), h("button", "Poner lo nuevo", type="button", id="t-otras", class_="principal", hidden=True), class_="t-hoja"),
        h("div", h("p", "Cuando mande una foto o un documento, aparece aquí listo para imprimir." if chat else "Poné las fotos o el PDF y aparecen aquí listos para imprimir."),
          h("button", icono("buscar"), "Buscar una imagen", type="button", data_ir="topper"),
          h("button", icono("documento"), "Escribir un documento", type="button", data_ir="texto"),
          h("a", icono("pedidos"), "Anotar un pedido", href="/panel/pedidos/nuevo" + (f"?chat={chat}" if chat else ""), class_="boton"), class_="t-nada", id="t-nada", hidden=True),
        chat and [
            h("div", h("div", bien, h("b", id="t-hechas", role="status"), h("p", "Revisá que salieran bien."), h("button", "Imprimir otra vez", type="button", data_paso=0), class_="t-listo"),
              h("div", h("textarea", id="t-mensaje", rows=3, maxlength=1500, aria_label="Mensaje para el cliente"), h("p", id="t-malo", class_="malo", role="alert"),
                h("button", icono("publicar"), h("span", "Avisarle"), type="button", id="t-avisar", class_="principal"), class_="aj"), class_="t-paso", data_es=1, hidden=True),
            h("div", h("div", bien, h("b", "Listo para entregar"), h("p", id="t-supo"), class_="t-listo"),
              h("div", h("button", icono("bien"), h("span", "Entregado"), h("span", id="t-precio", class_="l"), type="button", id="t-entregado", class_="principal"), class_="aj"),
              class_="t-paso", data_es=2, hidden=True)],
        h("div", arriba, class_="t-suyo"),
        id="trabajo", class_="trabajo-nuevo", aria_label="Lo que pidió", data_hoja=url("hoja.js"), data_pdfjs=url("pdf.js"), data_obrero=url("pdf-obrero.js"), data_docs=",".join(map(str, docs)),
        data_que=json.dumps(que or {}), data_dicho=dicho, data_leer=leer or None, data_csrf=sesion["csrf"], data_chat=chat,
        data_lee=json.dumps(lee, ensure_ascii=False) if lee else None, data_telefono=telefono)


# -- la mesa de imprimir: la misma en todas las herramientas ---------------------------------

def seg(nombre: str, opciones, elegida: str, **attrs) -> Html:
    """Dos o tres opciones a la vista, con la escogida resaltada."""
    return h("div", (h("label", h("input", type="radio", name=nombre, value=v, checked=v == elegida), h("span", n)) for v, n in opciones), class_="seg", **attrs)


def papel(elegido: str = "carta") -> Html:
    return seg("papel", PAPELES[:3], elegido, role="group", aria_label="Papel")


def papel_grande() -> Html:
    return h("fieldset", h("legend", "Papel más grande"), seg("papel", PAPELES[3:], ""))


def copias(nombre: str = "juegos", dice: str = "copias") -> Html:
    return h("div", h("button", icono("menos"), type="button", data_suma=-1, aria_label=f"Menos {dice}"),
             h("input", type="number", name=nombre, value=1, min=1, max=99, inputmode="numeric", aria_label=dice.capitalize()),
             h("button", icono("mas"), type="button", data_suma=1, aria_label=f"Más {dice}"), class_="cop")


def tinta() -> Html:
    return seg("tinta", (("color", "Color"), ("negro", "Negro")), "color", role="group", aria_label="Tinta")


def mas(*cosas) -> Html:
    return h("details", h("summary", icono("ajustes"), h("span", "Más opciones", class_="oculto"), title="Más opciones"), h("div", cosas, class_="ficha"), class_="mas-cosas")


def imprimir() -> Html:
    return h("button", icono("impresion"), h("span", "Imprimir"), h("span", class_="l", hidden=True), type="button", id="imprimir", class_="principal", disabled=True)


def taller(id: str, tira, escena, abajo, *fuera, **attrs) -> Html:
    """La mesa: a la izquierda lo que se puede poner, en medio la hoja como va a salir y abajo lo que se escoge antes de imprimir."""
    return h("form", h("div", tira, class_="tira"), h("div", escena, class_="esc"), h("div", abajo, class_="aj"), fuera, class_="taller", id=id, **attrs)


def agregar(texto: str, acepta: str, id: str | None = "archivos", clase: str = "") -> Html:
    return h("label", h("span", icono("mas"), class_="mi"), h("span", texto), h("input", type="file", id=id, accept=acepta, multiple=True, class_="archivos"), class_=f"soltar pon {clase}".strip())


def tarifas(filas: list[dict]) -> list:
    """[nombre, desde cuántas, centavos]: con esto la hoja dice cuánto cobrar. Las pone el dueño en Calcular."""
    return [[f["nombre"], f["desde"], f["centavos"]] for f in filas]
