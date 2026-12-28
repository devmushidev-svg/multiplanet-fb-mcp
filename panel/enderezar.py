"""Deja la foto de una hoja lista para leerla: derecha y en dos partes, que así se leen bien los números.

El modelo no se da cuenta cuando una hoja está acostada. Eso se sabe midiendo: en un texto derecho, la tinta va en renglones."""

from __future__ import annotations

import io
from statistics import median

from PIL import Image, ImageFilter, ImageOps

LADO, CUADROS = 2200, 6


def abrir(foto: bytes) -> Image.Image:
    im = Image.open(io.BytesIO(foto), formats=["JPEG"])
    im.draft("RGB", (LADO, LADO))
    im = ImageOps.exif_transpose(im).convert("RGB")
    im.thumbnail((LADO, LADO))
    return im


def jpg(im: Image.Image, lado: int = 0) -> bytes:
    if lado:
        im = im.copy()
        im.thumbnail((lado, lado))
    b = io.BytesIO()
    im.save(b, "JPEG", quality=88)
    return b.getvalue()


def acostada(im: Image.Image) -> bool:
    """Si los renglones van de arriba abajo. Se mide por cuadritos, para que no estorben la mesa, la sombra ni la hoja algo torcida."""
    g = im.convert("L")
    g.thumbnail((1000, 1000))
    w, h = g.size
    tinta, fondo, r = g.tobytes(), g.filter(ImageFilter.GaussianBlur(10)).tobytes(), []
    tw, th = w // CUADROS, h // CUADROS
    for c in range(CUADROS * CUADROS):
        filas, cols, x0, y0 = [0] * th, [0] * tw, c % CUADROS * tw, c // CUADROS * th
        for y in range(th):
            o = (y0 + y) * w + x0
            for x in range(tw):
                d = fondo[o + x] - tinta[o + x]
                if d > 14:
                    filas[y] += d
                    cols[x] += d
        total = sum(filas)
        if total < tw * th * 1.2:  # casi en blanco
            continue
        mf, mc = total / th, total / tw
        r.append((sum((v - mf) ** 2 for v in filas) / th / tw ** 2 + 1e-9) / (sum((v - mc) ** 2 for v in cols) / tw / th ** 2 + 1e-9))
    return len(r) >= 6 and median(r) < 1


def dos_posibles(foto: bytes) -> tuple[Image.Image, list[bytes]]:
    """La hoja con los renglones ya acostados, y dos copias chicas: una así y otra de cabeza, para preguntar cuál va derecha."""
    im = abrir(foto)
    im = im.rotate(90, expand=True) if acostada(im) else im
    return im, [jpg(im, 900), jpg(im.rotate(180), 900)]


def partes(im: Image.Image, de_cabeza: bool) -> list[bytes]:
    im = im.rotate(180) if de_cabeza else im
    w, h = im.size
    return [jpg(im)] if h < 700 else [jpg(im.crop((0, 0, w, round(h * .55)))), jpg(im.crop((0, round(h * .45), w, h)))]
