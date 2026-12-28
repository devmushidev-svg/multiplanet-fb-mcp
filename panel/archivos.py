"""Los archivos fijos del panel: estilos, letras, el logo y la oficina en 3D. Cada enlace lleva la huella del archivo,
así el celular lo guarda para siempre y baja uno nuevo solo cuando cambió."""

from __future__ import annotations

import gzip
import hashlib
import re
from functools import cache
from pathlib import Path

from .cola import ROLES

CARPETA = Path(__file__).parent / "estaticos"
LETRAS = ("pacifico", "lobster", "luckiest-guy", "great-vibes", "fredoka", "chewy")  # para los toppers; solo se bajan en esa pantalla
_LUGAR = {"panel.css": "panel.css", "panel.js": "panel.js", "hoja.js": "hoja.js", "topper.js": "topper.js", "texto.js": "texto.js", "armado.js": "armado.js", "pedido.js": "pedido.js", "trabajo.js": "trabajo.js", "conversa.js": "conversa.js", "papeles.js": "papeles.js", "visor.js": "visor.js",
          "pdf.js": "pdf.js.gz", "pdf-obrero.js": "pdf-obrero.js.gz",  # PDF.js de Mozilla (Apache 2.0)
          "oficina.js": "oficina.js.gz", "logo.svg": "logo.svg", "geist.woff2": "fuentes/geist.woff2",
          **{f"{n}.woff2": f"fuentes/{n}.woff2" for n in LETRAS},
          **{f"{n}.webp": f"dibujos/{n}.webp" for n in (*ROLES, "oficina-dia", "oficina-noche")}}
_TIPO = {".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".woff2": "font/woff2", ".webp": "image/webp",
         ".svg": "image/svg+xml"}


@cache
def leer(nombre: str) -> tuple[bytes, str, bool] | None:
    """(contenido, tipo, si va comprimido). None si no es un archivo del panel."""
    if nombre not in _LUGAR:
        return None
    contenido = (CARPETA / _LUGAR[nombre]).read_bytes()
    if nombre == "panel.css":  # las letras y dibujos que pide la hoja de estilos también llevan su huella
        contenido = re.sub(rb"url\(([\w-]+\.\w+)\)", lambda m: f"url({url(m[1].decode())})".encode(), contenido)
    return contenido, _TIPO[Path(nombre).suffix], _LUGAR[nombre].endswith(".gz")


def abrir(nombre: str, acepta_gzip: bool) -> tuple[bytes, str, bool] | None:
    archivo = leer(nombre)
    if archivo and archivo[2] and not acepta_gzip:
        return gzip.decompress(archivo[0]), archivo[1], False
    return archivo


@cache
def url(nombre: str) -> str:
    return f"/panel/estatico/{nombre}?v={hashlib.sha256(leer(nombre)[0]).hexdigest()[:10]}"
