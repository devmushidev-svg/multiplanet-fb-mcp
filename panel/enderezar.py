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


def afinar(im: Image.Image, esquinas: list[list[int]]) -> list[list[float]]:
    """Las esquinas que dio la IA son a ojo. Cerca de cada lado busca la orilla de verdad: la raya más de afuera donde el color cambia de golpe."""
    m = im.convert("RGB")
    m.thumbnail((900, 900))
    (w, h), px = m.size, m.load()
    p = [(x * w / 1000, y * h / 1000) for y, x in esquinas]
    cx, cy = (sum(q[i] for q in p) / 4 for i in (0, 1))
    lados = []
    for a, b in zip(p, p[1:] + p[:1]):
        largo = math.dist(a, b)
        if largo < 60:
            return esquinas
        nx, ny = (b[1] - a[1]) / largo, (a[0] - b[0]) / largo
        if nx * ((a[0] + b[0]) / 2 - cx) + ny * ((a[1] + b[1]) / 2 - cy) < 0:  # que apunte hacia afuera
            nx, ny = -nx, -ny
        tope, pasos = largo * .11, [i / 25 for i in range(3, 23)]  # sin las puntas, que en las tarjetas son redondas
        salto = []  # cuánto cambia el color en cada punto, de adentro hacia afuera
        for t in pasos:
            x, y, fila = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, []
            for k in range(-round(tope), round(tope) + 1):
                q = [(round(x + nx * (k + s)), round(y + ny * (k + s))) for s in (-2, 2)]
                dentro = all(0 <= i < w and 0 <= j < h for i, j in q)
                (r, g, b_), (r2, g2, b2) = (px[q[0]], px[q[1]]) if dentro else ((0, 0, 0), (0, 0, 0))
                fila.append((max(-60, min(60, (r2 + g2 + b2 - r - g - b_) / 3)), max(-60, min(60, (r2 - b2 - r + b_) / 2))))
            salto.append(fila)
        n, rayas = len(salto[0]), {}
        for d0 in range(0, n, 2):
            for d1 in range(0, n, 2):
                cambios = [f[round(d0 + (d1 - d0) * t)] for f, t in zip(salto, pasos)]  # con su signo: el ruido se cancela solo
                rayas[d0, d1] = (abs(sum(c[0] for c in cambios)) + abs(sum(c[1] for c in cambios))) / len(pasos)
        # una franja negra o la foto cambian más que la orilla: de las rayas marcadas vale la de más afuera
        minimo = max(7, .5 * max(rayas.values()))
        buenas = [r for r, v in rayas.items() if v >= minimo and all(v >= rayas.get((r[0] + i, r[1] + j), 0) for i in (-2, 0, 2) for j in (-2, 0, 2))]
        d0, d1 = max(buenas, key=sum, default=(n // 2, n // 2))  # papel blanco en mesa blanca: no se ve, y queda como dijo la IA
        d0, d1 = d0 - n // 2, d1 - n // 2
        lados.append(((a[0] + nx * d0, a[1] + ny * d0), (b[0] + nx * d1, b[1] + ny * d1)))
    r = []
    for (a, b), (c, d) in zip(lados[-1:] + lados[:-1], lados):  # donde se cruzan dos lados está la esquina
        u, v = (b[0] - a[0], b[1] - a[1]), (d[0] - c[0], d[1] - c[1])
        cruz = u[0] * v[1] - u[1] * v[0]
        if abs(cruz) < 1e-6:
            return esquinas
        k = ((c[0] - a[0]) * v[1] - (c[1] - a[1]) * v[0]) / cruz
        r.append([(a[1] + u[1] * k) * 1000 / h, (a[0] + u[0] * k) * 1000 / w])
    return r


def aplanar(im: Image.Image, esquinas: list[list[float]], tarjeta: bool) -> Image.Image | None:
    """Como si se hubiera escaneado: de las cuatro esquinas a un rectángulo. None si esas esquinas no tienen sentido."""
    w, h = im.size
    cy, cx = (sum(q[i] for q in esquinas) / 4 for i in (0, 1))
    # un pelito hacia afuera: mejor que se vea una orilla del fondo a que se coma un número
    p = [(min(w, max(0, (cx + (x - cx) * 1.005) * w / 1000)), min(h, max(0, (cy + (y - cy) * 1.005) * h / 1000))) for y, x in esquinas]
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
