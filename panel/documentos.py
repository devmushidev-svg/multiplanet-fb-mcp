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


LETRAS_DOC = ("Arial", "Times New Roman", "Calibri", "Cambria", "Georgia", "Verdana", "Century Gothic", "Comic Sans MS", "Courier New")
PAPELES_DOC = {"carta": (21.59, 27.94), "a4": (21.0, 29.7), "oficio": (21.59, 33.02), "legal": (21.59, 35.56)}  # cm, igual que en hoja.js
BASICO = {"letra": "Arial", "tamano": 12, "titulo": 14, "papel": "carta", "acostada": False, "interlineado": 1.5, "margen": 2.5, "color": "#000000"}


def estilo(d) -> dict:
    """El estilo completo y con sentido, venga de la IA o del navegador. Lo que no sirve queda en lo básico."""
    d, r = d if isinstance(d, dict) else {}, dict(BASICO)
    r["letra"] = next((x for x in LETRAS_DOC if x.lower() == str(d.get("letra", "")).strip().lower()), r["letra"])
    r["papel"] = next((x for x in PAPELES_DOC if x == str(d.get("papel", "")).strip().lower()), r["papel"])
    for k, a, b in (("tamano", 8, 40), ("titulo", 10, 60), ("interlineado", 1, 3), ("margen", 1, 6)):
        try:
            n = float(d.get(k, r[k]))
            if n == n:  # no es «nan»
                n = min(b, max(a, round(n, 2)))
                r[k] = int(n) if n == int(n) else n
        except (TypeError, ValueError, OverflowError):
            pass
    r["acostada"] = d.get("acostada") is True
    if isinstance(d.get("color"), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", d["color"]):
        r["color"] = d["color"].lower()
    return r


_CENTRO, _DERECHA, _PAREJO = '<w:jc w:val="center"/>', '<w:jc w:val="right"/>', '<w:jc w:val="both"/>'


def a_word(texto: str, como: dict | None = None) -> bytes:
    """Un .docx con ese estilo y el formato que trae el texto: # título, ## subtítulo, ^ centrado, > derecha, - viñeta, **negrita**, | tablas | y [firma]."""
    e = estilo(como)
    normal, grande, color = round(e["tamano"] * 2), round(e["titulo"] * 2), "" if e["color"] == "#000000" else f'<w:color w:val="{e["color"][1:]}"/>'
    ancho_hoja, alto_hoja = (round(x * 567) for x in (reversed(PAPELES_DOC[e["papel"]]) if e["acostada"] else PAPELES_DOC[e["papel"]]))
    margen = round(e["margen"] * 567)

    def letras(t: str, negrita: bool = False, tamano: int = normal, tinte: str = "") -> str:
        t = "".join(c for c in t if c == "\t" or c >= " " and not 0xD800 <= ord(c) <= 0xDFFF and c not in "\ufffe\uffff")
        return "".join(f'<w:r><w:rPr><w:rFonts w:ascii="{e["letra"]}" w:hAnsi="{e["letra"]}" w:cs="{e["letra"]}"/>{"<w:b/>" if negrita or i % 2 else ""}{tinte}<w:sz w:val="{tamano}"/></w:rPr>'
                       f'<w:t xml:space="preserve">{escape(p)}</w:t></w:r>' for i, p in enumerate(re.split(r"\*\*(.+?)\*\*", t)) if p)

    def parrafo(dentro: str, lado: str = "", despues: int = normal * 7, sangria: str = "", antes: int = 0, linea: int = round(e["interlineado"] * 240), junto: bool = False) -> str:
        return (f'<w:p><w:pPr>{"<w:keepNext/>" if junto else ""}<w:spacing w:before="{antes}" w:after="{despues}" w:line="{linea}" w:lineRule="auto"/>{sangria}{lado}</w:pPr>'
                f'{dentro}</w:p>')

    def firmas(gente: list[list[str]]) -> str:
        """Cada quien con su raya, de dos en dos."""
        util, r = ancho_hoja - 2 * margen, parrafo("", despues=normal * 30, junto=True)
        for i in range(0, len(gente), 2):
            fila, n = gente[i:i + 2], len(gente[i:i + 2])
            hueco, raya = round(util * .1), round(util * .42)
            orilla = (util - raya * n - hueco * (n - 1)) // 2
            anchos = [orilla] + ([raya] if n == 1 else [raya, hueco, raya]) + [orilla]
            celdas = ["", *([fila[0]] if n == 1 else [fila[0], "", fila[1]]), ""]
            r += (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(anchos)}" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{a}"/>' for a in anchos) +
                  '</w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>' + "".join(
                      f'<w:tc><w:tcPr><w:tcW w:w="{a}" w:type="dxa"/>' + ('<w:tcBorders><w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/></w:tcBorders>' if c else "") + "</w:tcPr>" +
                      ("".join(parrafo(letras(x, not k), _CENTRO, 0, antes=0 if k else 60, linea=260) for k, x in enumerate(c)) if c else parrafo("", despues=0)) + "</w:tc>"
                      for a, c in zip(anchos, celdas)) + "</w:tr></w:tbl>" + parrafo("", despues=normal * 24 if i + 2 < len(gente) else 0))
        return r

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
        if t.lower().startswith("[firma]"):
            gente = [[x.strip() for x in g.replace("**", "").split(" / ") if x.strip()] for g in t[7:].split("|")]
            cuerpo.append(firmas([g or ["\u00a0"] for g in gente][:8]))
        elif t.startswith("## "):
            cuerpo.append(parrafo(letras(t[3:].replace("**", ""), True, tinte=color), junto=True))
        elif t.startswith("# "):
            cuerpo.append(parrafo(letras(t[2:].replace("**", ""), True, grande, color), _CENTRO, normal * 10, junto=True))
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
                   '<w:sectPr>' + f'<w:pgSz w:w="{ancho_hoja}" w:h="{alto_hoja}"{" w:orient=" + chr(34) + "landscape" + chr(34) if e["acostada"] else ""}/>' +
                   f'<w:pgMar w:top="{margen}" w:right="{margen}" w:bottom="{margen}" w:left="{margen}" w:header="567" w:footer="567" '
                   'w:gutter="0"/></w:sectPr></w:body></w:document>')
    return b.getvalue()
