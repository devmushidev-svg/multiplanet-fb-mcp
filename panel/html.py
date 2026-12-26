"""HTML con escape automático: todo texto se escapa salvo lo que ya es Html."""

from __future__ import annotations

from html import escape


class Html(str):
    __slots__ = ()


SOLAS = {"img", "input", "meta", "link", "br", "path", "circle", "rect"}


def nodo(x) -> Html:
    if x is None or x is False:
        return Html("")
    if isinstance(x, Html):
        return x
    if isinstance(x, (list, tuple)) or hasattr(x, "__next__"):
        return Html("".join(nodo(i) for i in x))
    return Html(escape(str(x)))


def h(etiqueta: str, *hijos, **attrs) -> Html:
    """h("a", "Hola", href="/x", class_="boton") → <a href="/x" class="boton">Hola</a>"""
    partes = [etiqueta]
    for k, v in attrs.items():
        if v is None or v is False:
            continue
        k = k.rstrip("_").replace("_", "-")
        partes.append(k if v is True else f'{k}="{escape(str(v))}"')
    abre = f"<{' '.join(partes)}>"
    return Html(abre if etiqueta in SOLAS else f"{abre}{nodo(hijos)}</{etiqueta}>")
