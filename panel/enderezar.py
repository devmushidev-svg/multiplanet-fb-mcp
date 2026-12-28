"""Deja la foto de una hoja lista para leerla: derecha y en dos partes, que así se leen bien los números.

El modelo no se da cuenta cuando una hoja está acostada. Eso se sabe midiendo: en un texto derecho, la tinta va en renglones."""

from __future__ import annotations

import io
import math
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


def recortar(im: Image.Image, caja: list[int], orilla: float = .1) -> Image.Image:
    """El pedazo de esa caja (de 0 a 1000: arriba, izquierda, abajo, derecha), con un poco de orilla."""
    w, h = im.size
    dy, dx = (caja[2] - caja[0]) * orilla, (caja[3] - caja[1]) * orilla
    return im.crop((round(max(0, caja[1] - dx) * w / 1000), round(max(0, caja[0] - dy) * h / 1000), round(min(1000, caja[3] + dx) * w / 1000), round(min(1000, caja[2] + dy) * h / 1000)))


def aplanar(im: Image.Image, esquinas: list[list[int]], tarjeta: bool) -> Image.Image | None:
    """Como si se hubiera escaneado: de las cuatro esquinas a un rectángulo. None si esas esquinas no tienen sentido."""
    w, h = im.size
    cy, cx = (sum(q[i] for q in esquinas) / 4 for i in (0, 1))
    # un pelito hacia afuera: mejor que se vea una orilla del fondo a que se coma un número
    p = [(min(w, max(0, (cx + (x - cx) * 1.02) * w / 1000)), min(h, max(0, (cy + (y - cy) * 1.02) * h / 1000))) for y, x in esquinas]
    arriba, abajo, izq, der = (math.dist(p[a], p[b]) for a, b in ((0, 1), (3, 2), (0, 3), (1, 2)))
    if min(arriba, abajo, izq, der) < 60 or max(arriba, abajo) > 1.35 * min(arriba, abajo) or max(izq, der) > 1.35 * min(izq, der):
        return None
    ancho, alto = round((arriba + abajo) / 2), round((izq + der) / 2)
    if ancho * alto < .3 * w * h:
        return None
    if tarjeta:  # las tarjetas miden todas igual
        if not 1.3 < max(ancho, alto) / min(ancho, alto) < 1.9:
            return None
        ancho, alto = (ancho, round(ancho / 1.586)) if ancho > alto else (round(alto / 1.586), alto)
    return im.transform((ancho, alto), Image.Transform.QUAD, (*p[0], *p[3], *p[2], *p[1]), Image.Resampling.BICUBIC)
