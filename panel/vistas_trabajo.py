"""«Lo que pidió»: las fotos, qué hay que hacer y tres opciones. Sale al lado de cada chat y, para quien atiende de frente, en Trabajo nuevo."""

from __future__ import annotations

import json
import secrets

from .archivos import url
from .html import Html, h
from .marco import csrf, icono, oculto

OPCIONES = (("hoja", "impresion", "Solo imprimir"), ("topper", "publicaciones", "Sacar imágenes de una foto"), ("texto", "documento", "Documento"))


def panel(sesion, *arriba, dicho: str = "", lee: dict | None = None, leer: str = "", telefono: str = "", cliente: str = "",
          chat: int | None = None, docs: list[int] = (), que: dict | None = None) -> Html:
    """`lee`: lo que ya se entendió. `leer`: a dónde pedir que se lea. trabajo.js llena lo demás; sin él quedan las opciones."""
    return h(
        "section", h("h2", "Lo que pidió"), h("p", id="pidio", role="status"), arriba,
        h("div", h("label", "Nombre", h("input", id="t-nombre", maxlength=30, autocomplete="off")),
          h("label", "Años", h("input", id="t-edad", maxlength=6, autocomplete="off")), class_="dos", id="t-datos", hidden=True),
        h("div", (h("a", icono(i), n, href=f"/panel/{r}", data_ir=r, class_="boton") for r, i, n in OPCIONES), class_="opciones"),
        h("div", h("button", "Poner lo nuevo", type="button", id="t-otras", hidden=True), h("button", "Cerrar", type="button", id="t-cerrar"), class_="al-abrir"),
        h("div", h("p"), h("div", h("a", "Preguntarle", href="#", target="_blank", rel="noopener noreferrer", class_="boton wa"), class_="botones"),
          class_="pregunta", id="t-falta", hidden=True),
        h("form", csrf(sesion), oculto(llave=secrets.token_urlsafe(16), tipo="", telefono=telefono, **({"chat": chat, "cliente": cliente} if chat else {})),
          h("div", id="t-mas"), not chat and h("label", "Nombre del cliente", h("input", name="cliente", maxlength=80, required=True, autocomplete="off")),
          h("button", "Guardar el pedido"), method="post", action="/panel/pedidos/nuevo", id="t-guardar", class_="ficha", hidden=True, data_una_vez=True),
        h("div", id="t-marco"),
        id="trabajo", class_="trabajo-nuevo", data_hoja=url("hoja.js"), data_pdfjs=url("pdf.js"), data_obrero=url("pdf-obrero.js"), data_docs=",".join(map(str, docs)), data_que=json.dumps(que or {}), data_dicho=dicho, data_leer=leer or None, data_csrf=sesion["csrf"],
        data_lee=json.dumps(lee, ensure_ascii=False) if lee else None, data_telefono=telefono)
