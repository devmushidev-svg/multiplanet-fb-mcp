"""Busca precios dentro de un texto y los compara con la tabla de productos.

Regla general: ante la duda, el borrador se marca. Es preferible corregir un texto de más
que publicar un precio equivocado.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

_NUM = (r"(?:\d{1,3}(?:[.,]\d{3})+(?:[.,]\d{1,2})?(?!\d)"
        r"|\d+(?:[.,]\d{1,2})?(?!\d))(?:\s*mil\b)?")
# Lo que sigue a un número y demuestra que no es un precio (fechas, medidas, teléfonos…).
_NO_PRECIO = (r"(?!\s*(?:%|d[ií]as?\b|horas?\b|hrs?\b|min(?:utos?)?\b|a\.?\s?m\b|p\.?\s?m\b|semanas?\b|mes(?:es)?\b"
              r"|años?\b|cuadras?\b|km\b|metros?\b|mts?\b|cm\b|mm\b|m\b|kg\b|g\b|lbs?\b|ml\b|litros?\b|oz\b"
              r"|unidades\b|piezas\b|pasos\b|personas\b|de\s+(?:enero|febrero|marzo|abril|mayo|junio|julio"
              r"|agosto|septiembre|setiembre|octubre|noviembre|diciembre)))(?![-\s/:]?\d)")

_CON_MONEDA = re.compile(
    rf"(?<![^\W\d_])(?P<l>lps?|hnl|l)\s*[.:]?\s*(?P<n1>{_NUM})"
    rf"(?:\s*(?:a|-|–|—|hasta)\s*(?P<n2>\d{{2,}}(?:[.,]\d+)*){_NO_PRECIO})?"
    rf"|(?P<n3>{_NUM})\s*(?:lps?\b|hnl\b|lempiras?\b)",
    re.IGNORECASE)
_EXTRANJERA = re.compile(
    rf"(?:us\$|\$|€|\busd\b)\s*(?:{_NUM})|(?:{_NUM})\s*(?:\$|€|usd\b|d[oó]lares\b|euros\b)", re.IGNORECASE)
_SIN_MONEDA = [
    re.compile(rf"\b(?:precios?|cuestan?|valen?)\b(?!\s+la\s+pena)[^\d\n]{{0,15}}(?P<n>{_NUM}){_NO_PRECIO}", re.I),
    re.compile(rf"\b(?:a|por|desde|ahora|en)\s+(?:tan\s+)?(?:solo|sólo|solamente|apenas)\s+(?P<n>{_NUM}){_NO_PRECIO}"
               r"(?!\s+[^\W\d_]{3,})", re.I),
    re.compile(rf"(?P<n>{_NUM})\s*(?:c/u|cada\s+un[oa]|la\s+docena|la\s+unidad)", re.I),
    re.compile(rf"(?<![\d.,])(?P<n>\d+(?:,\d{{3}})*\.\d{{2}}){_NO_PRECIO}", re.I),
]
_EN_LETRAS = re.compile(
    r"\b(?:cien(?:to)?|\w*cientos|quinientos|mil|(?:dieci|veinti)\w+|diez|once|doce|trece|catorce|quince|veinte|\w+enta"
    r"|uno?|dos|tres|cuatro|cinco|seis|siete|ocho|nueve)\s+(?:lempiras|lps)\b", re.I)
_DESCUENTO = re.compile(r"\d+\s*%|\b\d\s?x\s?\d\b|\bdescuentos?\b|\brebajas?\b", re.I)
_AMBIGUO = re.compile(r"\b\d{2,}(?:[.,]\d+)?\s?L\b")
_TALLAS = re.compile(r"\b(?:xs|s|m)\s*(?:,|/|y|o|-|\s)\s*$", re.I)


def normalizar(texto: str) -> str:
    """Convierte 𝟯𝟱𝟬 o ３５０ en 350 y quita caracteres invisibles, que ocultarían un precio."""
    plano = unicodedata.normalize("NFKC", texto)
    return "".join(c for c in plano if unicodedata.category(c) != "Cf" and c not in "*_\ufe0f")


def a_centavos(crudo: str) -> int:
    s = crudo.strip().lower()
    factor = 1
    if s.endswith("mil"):
        factor, s = 1000, s[:-3].strip()
    m = re.fullmatch(r"(.*?)(?:[.,](\d{1,2}))?", s)
    entero = re.sub(r"[.,]", "", m.group(1)) or "0"
    return int((Decimal(f"{entero}.{m.group(2) or '0'}") * factor * 100).to_integral_value())


def mostrar(centavos: int) -> str:
    return f"L {centavos / 100:,.2f}"


@dataclass
class Hallazgos:
    precios: list[int] = field(default_factory=list)  # centavos
    problemas: list[str] = field(default_factory=list)
    avisos: list[str] = field(default_factory=list)


def buscar(texto: str) -> Hallazgos:
    plano = normalizar(texto)
    h = Hallazgos()
    tapado = list(plano)

    def tapar(m: re.Match) -> None:
        tapado[m.start():m.end()] = " " * (m.end() - m.start())

    for m in _EXTRANJERA.finditer(plano):
        h.problemas.append(f"«{m.group(0).strip()}» está en otra moneda y la tabla de productos está en lempiras.")
        tapar(m)
    for m in _CON_MONEDA.finditer("".join(tapado)):
        if (m.group("l") or "").lower() == "l" and _TALLAS.search(plano[max(0, m.start() - 6):m.start()]):
            continue  # «tallas S, M, L 3 colores»
        h.precios += [a_centavos(n) for n in (m.group("n1"), m.group("n2"), m.group("n3")) if n]
        tapar(m)
    for patron in _SIN_MONEDA:
        for m in patron.finditer("".join(tapado)):
            h.precios.append(a_centavos(m.group("n")))
            tapar(m)
    resto = "".join(tapado)
    for m in _EN_LETRAS.finditer(resto):
        h.problemas.append(f"«{m.group(0)}» es un precio en letras: escribilo con números para poder revisarlo.")
    for m in _AMBIGUO.finditer(resto):
        h.avisos.append(f"«{m.group(0)}»: ¿es un precio o son litros? Revisalo.")
    if _DESCUENTO.search(plano):
        h.avisos.append("El texto habla de un descuento o promoción que el panel no puede comprobar.")
    h.precios = list(dict.fromkeys(h.precios))
    return h


@dataclass
class Revision:
    problemas: list[str]          # impiden aprobar
    avisos: list[str]             # solo informan
    precios_ok: list[int]

    @property
    def ok(self) -> bool:
        return not self.problemas


def revisar(texto: str, productos: list[dict], dia: date, con_foto: bool = False) -> Revision:
    """Compara el texto con los productos ligados, para el día en que saldría la publicación."""
    h = buscar(texto)
    problemas, bien = list(h.problemas), []
    tabla = {p["precio_centavos"] for p in productos}
    if h.precios and not productos:
        problemas.append(f"El texto trae un precio ({', '.join(map(mostrar, h.precios))}) "
                         "pero no hay ningún producto ligado para compararlo.")
    elif h.precios:
        segun = "; ".join(f"{p['nombre']}: {mostrar(p['precio_centavos'])}" for p in productos)
        for precio in h.precios:
            if precio in tabla:
                bien.append(precio)
            else:
                problemas.append(f"El texto dice {mostrar(precio)} y no coincide con la tabla ({segun}).")
    for p in productos:
        if not p["activo"]:
            problemas.append(f"«{p['nombre']}» está desactivado en la tabla de productos.")
        if p["vigente_hasta"] and p["vigente_hasta"] < dia.isoformat():
            problemas.append(f"La oferta de «{p['nombre']}» venció el {_dmy(p['vigente_hasta'])}.")
        if p["vigente_desde"] and p["vigente_desde"] > dia.isoformat():
            problemas.append(f"La oferta de «{p['nombre']}» empieza hasta el {_dmy(p['vigente_desde'])}.")
    avisos = list(h.avisos)
    if con_foto:
        avisos.append("El panel no lee lo que está escrito dentro de la foto: revisá vos si trae un precio.")
    return Revision(problemas, avisos, bien)


def _dmy(iso: str) -> str:
    return "/".join(reversed(iso.split("-")))
