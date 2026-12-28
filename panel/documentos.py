"""Saca el texto de un documento que mandó un cliente: PDF, Word, Excel, PowerPoint o texto.

Se lee en otro proceso, con límite de memoria y de tiempo: un archivo raro tumba ese proceso, no el servidor. El archivo no
se guarda. De un PDF escaneado, que no trae texto, sale la imagen de la primera página.
"""

from __future__ import annotations

import base64
import html
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from xml.sax.saxutils import escape

SEGUNDOS = 20
MEMORIA = 150 * 1024 * 1024  # el servicio entero tiene 250 MB
MAX_LETRAS, MAX_PAGINAS, MAX_PARTE, MAX_IMAGEN = 12_000, 15, 8 * 1024 * 1024, 10 * 1024 * 1024
LEIBLES = (".pdf", ".docx", ".xlsx", ".pptx", ".txt", ".csv", ".jpg", ".jpeg", ".png", ".webp")


def leer(datos: bytes) -> dict | None:
    """{texto, paginas, foto} o None si no se pudo leer."""
    try:
        r = subprocess.run([sys.executable, "-I", __file__], input=datos, capture_output=True, timeout=SEGUNDOS,
                           env={k: v for k, v in os.environ.items() if k == "SYSTEMROOT"})
        d = json.loads(r.stdout) if r.returncode == 0 else None
    except (subprocess.TimeoutExpired, ValueError):
        return None
    if d is None:
        return None
    return {"texto": d["texto"], "paginas": d["paginas"], "foto": base64.b64decode(d["foto"]) if d["foto"] else None}


def _limpio(texto: str) -> str:
    texto = re.sub(r"[^\S\n]+", " ", "".join(c for c in texto if c == "\n" or c.isprintable() or c.isspace()))
    return re.sub(r"\s*\n\s*", "\n", texto).strip()[:MAX_LETRAS]


def _pdf(datos: bytes) -> dict | None:
    from pypdf import PdfReader
    lector = PdfReader(io.BytesIO(datos))
    if lector.is_encrypted and not lector.decrypt(""):
        return None
    texto = ""
    for pagina in lector.pages[:MAX_PAGINAS]:
        texto += (pagina.extract_text() or "") + "\n"
        if len(texto) > MAX_LETRAS:
            break
    texto, foto = _limpio(texto), None
    if len(texto) < 40 and len(lector.pages):
        foto = _escaneado(lector.pages[0])
    return {"texto": texto, "paginas": len(lector.pages), "foto": foto}


def _escaneado(pagina) -> bytes | None:
    """La imagen más grande de la página. Si ya es JPEG se saca tal cual, sin abrirla: así no gasta memoria."""
    try:
        cosas = [x.get_object() for x in ((pagina.get("/Resources") or {}).get_object().get("/XObject") or {}).get_object().values()]
        fotos = [x for x in cosas if x.get("/Subtype") == "/Image"]
        if not fotos:
            return None
        mayor = max(fotos, key=lambda x: int(x.get("/Width", 0)) * int(x.get("/Height", 0)))
        filtro = mayor.get("/Filter")
        if filtro == "/DCTDecode" or (isinstance(filtro, list) and list(filtro) == ["/DCTDecode"]):
            foto = mayor._data
        else:
            foto = max((x.data for x in pagina.images), key=len)
        return foto if len(foto) <= MAX_IMAGEN else None
    except Exception:  # un PDF raro: queda sin imagen, no sin leer
        return None


def _parte(z: zipfile.ZipFile, nombre: str) -> str:
    with z.open(nombre) as f:
        return f.read(MAX_PARTE).decode("utf-8", "replace")


def _oficina(datos: bytes) -> dict | None:
    """Word, Excel y PowerPoint son un zip con XML. Se quitan las marcas y queda el texto."""
    with zipfile.ZipFile(io.BytesIO(datos)) as z:
        nombres = set(z.namelist())
        partes = (["word/document.xml"] if "word/document.xml" in nombres else
                  ["xl/sharedStrings.xml"] if "xl/sharedStrings.xml" in nombres else
                  sorted((n for n in nombres if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.search(r"\d+", n)[0])))
        if not partes:
            return None
        texto = "\n".join(_parte(z, n) for n in partes[:MAX_PAGINAS])
        cuantas = re.search(r"<(Pages|Slides)>(\d{1,5})</", _parte(z, "docProps/app.xml")) if "docProps/app.xml" in nombres else None
    texto = re.sub(r"</(?:w:p|si|a:p)>|<w:br/>", "\n", texto)
    return {"texto": _limpio(html.unescape(re.sub(r"<[^>]*>", "", re.sub(r"<w:tab/>|</w:tc>", " ", texto)))),
            "paginas": int(cuantas[2]) if cuantas else None, "foto": None}


def _hijo() -> None:
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MEMORIA, MEMORIA))
    except ImportError:  # Windows no lo tiene; allá solo se prueba
        pass
    datos = sys.stdin.buffer.read()
    if b"%PDF-" in datos[:1024]:
        d = _pdf(datos)
    elif datos[:2] == b"PK":
        d = _oficina(datos)
    elif b"\0" in datos[:4096]:
        d = None
    else:
        d = {"texto": _limpio(datos[:MAX_LETRAS * 4].decode("utf-8", "replace")), "paginas": None, "foto": None}
    if d and d["foto"]:
        d["foto"] = base64.b64encode(d["foto"]).decode()
    print(json.dumps(d))


if __name__ == "__main__":
    _hijo()


_CENTRO, _DERECHA, _PAREJO = '<w:jc w:val="center"/>', '<w:jc w:val="right"/>', '<w:jc w:val="both"/>'


def a_word(texto: str) -> bytes:
    """Un .docx en carta y Arial 12 con el formato que trae el texto: # título, ## subtítulo, ^ centrado, > derecha, - viñeta, **negrita** y | tablas |."""
    def letras(t: str, negrita: bool = False, tamano: int = 24) -> str:
        t = "".join(c for c in t if c == "\t" or c >= " " and not 0xD800 <= ord(c) <= 0xDFFF and c not in "\ufffe\uffff")
        return "".join(f'<w:r><w:rPr><w:rFonts w:ascii="Arial" w:hAnsi="Arial" w:cs="Arial"/>{"<w:b/>" if negrita or i % 2 else ""}<w:sz w:val="{tamano}"/></w:rPr>'
                       f'<w:t xml:space="preserve">{escape(p)}</w:t></w:r>' for i, p in enumerate(re.split(r"\*\*(.+?)\*\*", t)) if p)

    def parrafo(dentro: str, estilo: str = "", despues: int = 160, sangria: str = "") -> str:
        return f'<w:p><w:pPr><w:spacing w:after="{despues}" w:line="336" w:lineRule="auto"/>{sangria}{estilo}</w:pPr>{dentro}</w:p>'

    def tabla(filas: list[list[str]]) -> str:
        ancho = max(map(len, filas))
        orillas = "".join(f'<w:{n} w:val="single" w:sz="4" w:space="0" w:color="444444"/>' for n in ("top", "left", "bottom", "right", "insideH", "insideV"))
        return (f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{orillas}</w:tblBorders></w:tblPr><w:tblGrid>{"<w:gridCol/>" * ancho}</w:tblGrid>' + "".join(
            "<w:tr>" + "".join(f'<w:tc><w:tcPr/>{parrafo(letras(c), despues=40)}</w:tc>' for c in f + [""] * (ancho - len(f))) + "</w:tr>" for f in filas) +
            "</w:tbl>" + parrafo(""))
    cuerpo, filas = [], []
    for t in [*texto.strip().splitlines(), ""]:
        t = re.sub(r"^- (?=\d+[.)])", "", t.strip())
        if t.startswith("|") and len(t) > 1:
            celdas = [c.strip() for c in t.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in celdas):  # la raya que separa el encabezado no es una fila
                filas.append(celdas[:20])
            continue
        if filas:
            cuerpo.append(tabla(filas))
            filas = []
        if t.startswith("## "):
            cuerpo.append(parrafo(letras(t[3:], True)))
        elif t.startswith("# "):
            cuerpo.append(parrafo(letras(t[2:], True, 28), _CENTRO, 240))
        elif t.startswith(("^ ", "> ")):
            cuerpo.append(parrafo(letras(t[2:]), _CENTRO if t[0] == "^" else _DERECHA))
        elif t.startswith("- "):
            cuerpo.append(parrafo(letras("•\t" + t[2:]), despues=60, sangria='<w:ind w:left="567" w:hanging="283"/>'))
        elif t:
            cuerpo.append(parrafo(letras(t), _PAREJO if len(t) > 90 else ""))
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        inicio = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        z.writestr("[Content_Types].xml", inicio + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType='
                   '"application/vnd.openxmlformats-package.relationships+xml"/><Override PartName="/word/document.xml" ContentType='
                   '"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", inicio + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type='
                   '"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", inicio + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>' + "".join(cuerpo) +
                   '<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417" w:header="708" w:footer="708" '
                   'w:gutter="0"/></w:sectPr></w:body></w:document>')
    return b.getvalue()
