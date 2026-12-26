"""Lee la lista de contactos que exporta el celular (.vcf) o Google Contactos (.csv o .vcf). Solo nombres y teléfonos."""

from __future__ import annotations

import csv
import io
import quopri
import re

from .datos import Conflicto

MAX_CONTACTOS = 50_000


def normalizar(telefono: str) -> str:
    """Como lo manda WhatsApp: con el código del país y solo números. Uno de 8 es de Honduras."""
    n = re.sub(r"\D", "", telefono)
    n = f"504{n}" if len(n) == 8 else n.removeprefix("00")
    return n if 9 <= len(n) <= 15 else ""


def _lineas(f):
    """Las líneas ya unidas. Las fotos vienen adentro y pesan mucho: se saltan sin guardarlas en memoria."""
    campo, sirve, sigue = b"", False, False
    for cruda in f:
        cruda = cruda.rstrip(b"\r\n")
        if sigue or cruda[:1] in (b" ", b"\t"):
            if sirve and len(campo) < 4000:
                campo += cruda if sigue else cruda[1:]
        else:
            if sirve:
                yield campo
            campo, sirve = cruda[:4000], bool(re.match(rb"(?i)(?:[\w-]+\.)?(?:BEGIN|FN|N|TEL|END)[;:]", cruda))
        sigue = sirve and campo.endswith(b"=") and b"QUOTED-PRINTABLE" in campo.partition(b":")[0].upper()
        campo = campo[:-1] if sigue else campo
    if sirve:
        yield campo


def _texto(b: bytes) -> str:
    try:
        return b.decode()
    except UnicodeDecodeError:
        return b.decode("latin-1")


def _vcf(f):
    fn, n, telefonos = "", "", []
    for linea in _lineas(f):
        clave, _, valor = linea.partition(b":")
        campo, *extras = clave.decode("latin-1").upper().split(";")
        campo = campo.rpartition(".")[2]  # iPhone escribe item1.TEL
        valor = _texto(quopri.decodestring(valor) if any("QUOTED-PRINTABLE" in x for x in extras) else valor)
        if campo == "BEGIN":
            fn, n, telefonos = "", "", []
        elif campo == "FN":
            fn = re.sub(r"\\(.)", r"\1", valor)
        elif campo == "N":
            partes = [re.sub(r"\\(.)", r"\1", x) for x in re.split(r"(?<!\\);", valor)]
            n = " ".join(x for x in (partes[1:3] + partes[:1]) if x)
        elif campo == "TEL":
            telefonos.append(valor)
        elif campo == "END":
            yield fn.strip() or n, telefonos


def _csv(archivo):
    for f in csv.DictReader(io.TextIOWrapper(archivo, "utf-8-sig", errors="replace", newline="")):
        f = {str(k or "").strip().lower(): v for k, v in f.items() if isinstance(v, str)}
        nombre = f.get("name") or f.get("nombre") or " ".join(
            f[k] for k in ("first name", "middle name", "last name") if f.get(k)) or f.get("organization name") or ""
        yield nombre, [t for k, v in f.items() if re.fullmatch(r"phone \d+ - value|phone|tel[eé]fono|mobile phone", k) for t in v.split(":::")]


def leer(archivo) -> dict[str, str]:
    """{teléfono: nombre} de un archivo abierto en binario. Si un número está dos veces, queda el primero."""
    es_vcf = re.match(rb"(?:\xef\xbb\xbf)?\s*BEGIN:VCARD", archivo.read(200), re.I)
    archivo.seek(0)
    r: dict[str, str] = {}
    try:
        for nombre, telefonos in (_vcf if es_vcf else _csv)(archivo):
            nombre = " ".join(nombre.split())[:80]
            for t in telefonos if nombre else ():
                if t := normalizar(t):
                    r.setdefault(t, nombre)
            if len(r) >= MAX_CONTACTOS:
                break
    except csv.Error:
        r = {}
    if not r:
        raise Conflicto("Ahí no encontré contactos. Tiene que ser el archivo .vcf o .csv que sale de Exportar contactos.")
    return r
