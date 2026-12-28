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
BASICO = {"letra": "Arial", "tamano": 12, "titulo": 16, "papel": "carta", "acostada": False, "interlineado": 1.5, "margen": 3, "color": "#000000", "subrayado": True, "bandas": False}
POR_TIPO = {  # lo que se acostumbra en la tienda
    "recomendacion": {"letra": "Times New Roman", "tamano": 14, "titulo": 18}, "renuncia": {"titulo": 15},
    "curriculum": {"titulo": 18, "margen": 2.5, "interlineado": 1.4, "subrayado": False, "bandas": True, "color": "#1f4e79"}, "cotizacion": {"margen": 2.5, "subrayado": False}, "otro": {"margen": 2.5, "subrayado": False}}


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
    for k in ("acostada", "subrayado", "bandas"):
        r[k] = d[k] if isinstance(d.get(k), bool) else r[k]
    if isinstance(d.get("color"), str) and re.fullmatch(r"#[0-9a-fA-F]{6}", d["color"]):
        r["color"] = d["color"].lower()
    return r


_CENTRO, _DERECHA, _PAREJO = '<w:jc w:val="center"/>', '<w:jc w:val="right"/>', '<w:jc w:val="both"/>'


def _claro(color: str) -> str:
    """Un fondo suave del mismo color, para las bandas de las secciones."""
    return "".join(f"{round(255 - (255 - int(color[i:i + 2], 16)) * .18):02x}" for i in (1, 3, 5))


def a_word(texto: str, como: dict | None = None, hojas: list[list[tuple[bytes, float]]] = (), retrato: bytes | None = None) -> bytes:
    """Un .docx con ese estilo y el formato que trae el texto: # título, ## subtítulo, ^ centrado, > derecha, - viñeta, **negrita**, | tablas |, [dato], [membrete], [portada], [hoja] y [firma].
    `hojas`: fotos que van aparte, cada una en su hoja o varias juntas, con su ancho en cm. `retrato`: la foto de la persona, arriba a la derecha."""
    from PIL import Image  # solo aquí: el proceso que lee archivos raros no la ocupa
    imagenes: list[bytes] = []
    e = estilo(como)
    if retrato:  # para que con la foto siga cabiendo en una hoja
        e["interlineado"] = max(1, e["interlineado"] - .15)
    normal, grande, color = round(e["tamano"] * 2), round(e["titulo"] * 2), "" if e["color"] == "#000000" else f'<w:color w:val="{e["color"][1:]}"/>'
    ancho_hoja, alto_hoja = (round(x * 567) for x in (reversed(PAPELES_DOC[e["papel"]]) if e["acostada"] else PAPELES_DOC[e["papel"]]))
    margen, subraya, tenue = round(e["margen"] * 567), '<w:u w:val="single"/>', _claro(e["color"])

    def letras(t: str, negrita: bool = False, tamano: int = normal, tinte: str = "", raya: bool = False) -> str:
        t = "".join(c for c in t if c == "\t" or c >= " " and not 0xD800 <= ord(c) <= 0xDFFF and c not in "\ufffe\uffff")
        return "".join(f'<w:r><w:rPr><w:rFonts w:ascii="{e["letra"]}" w:hAnsi="{e["letra"]}" w:cs="{e["letra"]}"/>{"<w:b/>" if negrita or i % 2 else ""}{tinte}<w:sz w:val="{tamano}"/>{subraya if raya else ""}</w:rPr>'
                       f'<w:t xml:space="preserve">{escape(p)}</w:t></w:r>' for i, p in enumerate(re.split(r"\*\*(.+?)\*\*", t)) if p)

    def parrafo(dentro: str, lado: str = "", despues: int = normal * 8, sangria: str = "", antes: int = 0, linea: int = round(e["interlineado"] * 240), junto: bool = False) -> str:
        return (f'<w:p><w:pPr>{"<w:keepNext/>" if junto else ""}{"" if "<w:ind" in sangria else sangria}<w:spacing w:before="{antes}" w:after="{despues}" w:line="{linea}" w:lineRule="auto"/>'
                f'{sangria if "<w:ind" in sangria else ""}{lado}</w:pPr>'
                f'{dentro}</w:p>')

    def firmas(gente: list[list[str]]) -> str:
        """Cada quien con su raya, de dos en dos."""
        util, r = ancho_hoja - 2 * margen, parrafo("", despues=normal * 42, junto=True)
        for i in range(0, len(gente), 2):
            fila, n = gente[i:i + 2], len(gente[i:i + 2])
            hueco, raya = round(util * .1), round(util * (.6 if n == 1 else .42))
            orilla = (util - raya * n - hueco * (n - 1)) // 2
            anchos = [orilla] + ([raya] if n == 1 else [raya, hueco, raya]) + [orilla]
            celdas = ["", *([fila[0]] if n == 1 else [fila[0], "", fila[1]]), ""]
            r += (f'<w:tbl><w:tblPr><w:tblW w:w="{sum(anchos)}" w:type="dxa"/><w:tblLayout w:type="fixed"/></w:tblPr><w:tblGrid>' + "".join(f'<w:gridCol w:w="{a}"/>' for a in anchos) +
                  '</w:tblGrid><w:tr><w:trPr><w:cantSplit/></w:trPr>' + "".join(
                      f'<w:tc><w:tcPr><w:tcW w:w="{a}" w:type="dxa"/>' + ('<w:tcBorders><w:top w:val="single" w:sz="8" w:space="0" w:color="000000"/></w:tcBorders>' if c else "") + "</w:tcPr>" +
                      ("".join(parrafo(letras(x, True), _CENTRO, 0, antes=0 if k else 60, linea=260) for k, x in enumerate(c)) if c else parrafo("", despues=0)) + "</w:tc>"
                      for a, c in zip(anchos, celdas)) + "</w:tr></w:tbl>" + parrafo("", despues=normal * 24 if i + 2 < len(gente) else 0))
        return r

    def tabla(filas: list[list[str]]) -> str:
        ancho, fondo = max(map(len, filas)), '<w:shd w:val="clear" w:color="auto" w:fill="ececec"/>'
        largos = [min(40, max(8, *(len(f[k]) if k < len(f) else 0 for f in filas))) for k in range(ancho)]
        anchos = [round((ancho_hoja - 2 * margen) * n / sum(largos)) for n in largos]
        orillas = "".join(f'<w:{n} w:val="single" w:sz="4" w:space="0" w:color="444444"/>' for n in ("top", "left", "bottom", "right", "insideH", "insideV"))
        return (f'<w:tbl><w:tblPr><w:tblW w:w="5000" w:type="pct"/><w:tblBorders>{orillas}</w:tblBorders></w:tblPr><w:tblGrid>{"".join(f'<w:gridCol w:w="{x}"/>' for x in anchos)}</w:tblGrid>' + "".join(
            "<w:tr>" + "".join(f'<w:tc><w:tcPr><w:tcW w:w="{x}" w:type="dxa"/>{"" if i else fondo}</w:tcPr>{parrafo(letras(c.replace("**", "") if not i else c, not i), "" if i else _CENTRO, 40, antes=40, linea=260)}</w:tc>'
                               for c, x in zip(f + [""] * (ancho - len(f)), anchos)) + "</w:tr>" for i, f in enumerate(filas)) +
            "</w:tbl>" + parrafo(""))
    salto = '<w:p><w:r><w:br w:type="page"/></w:r></w:p>'

    def foto(datos: bytes, ancho: float, lado: str = _CENTRO, despues: int = 0) -> str:
        with Image.open(io.BytesIO(datos), formats=["JPEG"]) as im:
            ancho = min(ancho, ancho_hoja / 567 - 2 * e["margen"], (alto_hoja / 567 - 2 * e["margen"] - .6) * im.width / im.height)
            x, y = round(ancho * 360000), round(ancho * im.height / im.width * 360000)
        imagenes.append(datos)
        n = len(imagenes)
        return parrafo(f'<w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="{x}" cy="{y}"/><wp:docPr id="{n}" name="Foto {n}"/><a:graphic><a:graphicData '
                       f'uri="http://schemas.openxmlformats.org/drawingml/2006/picture"><pic:pic><pic:nvPicPr><pic:cNvPr id="{n}" name="Foto {n}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill>'
                       f'<a:blip r:embed="foto{n}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="{x}" cy="{y}"/></a:xfrm><a:prstGeom prst="rect">'
                       '<a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r>', lado, despues, linea=240)
    cuerpo, filas = [], []
    renglones = [*texto.strip().splitlines(), ""]
    for n, t in enumerate(renglones):
        sigue = renglones[n + 1].strip() if n + 1 < len(renglones) else ""
        t = re.sub(r"^- (?=\d+[.)])", "", t.strip())
        if t.startswith("|") and len(t) > 1:
            celdas = [c.strip() for c in t.strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", c) for c in celdas):  # la raya que separa el encabezado no es una fila
                filas.append(celdas[:20])
            continue
        if filas:
            cuerpo.append(tabla(filas))
            filas = []
        marca, _, resto = t.partition("]")
        if marca.lower() in ("[membrete", "[portada"):
            nombre, *otros = [x.strip() for x in resto.replace("**", "").split("|") if x.strip()] or [""]
            if marca.lower() == "[membrete":
                orilla = '<w:pBdr><w:bottom w:val="single" w:sz="12" w:space="6" w:color="000000"/></w:pBdr>'
                cuerpo.append(parrafo(letras(nombre, True, grande + 8, color), _CENTRO, 0 if otros else normal * 16, linea=240, sangria="" if otros else orilla))
                cuerpo += [parrafo(letras(x, tamano=max(18, normal - 4)), _CENTRO, 0 if k < len(otros) - 1 else normal * 16, linea=240, sangria="" if k < len(otros) - 1 else orilla)
                           for k, x in enumerate(otros)]
            else:
                cuerpo.append(parrafo("", antes=round((alto_hoja - 2 * margen) * .3), despues=0))
                cuerpo.append(parrafo(letras(nombre, True, 96, color), _CENTRO, 400, linea=260))
                cuerpo += [parrafo(letras(x, tamano=36), _CENTRO, 120, linea=260) for x in otros]
                cuerpo.append(salto)
        elif t.lower() == "[hoja]":
            cuerpo.append(salto)
        elif marca.lower() == "[dato":
            que, _, valor = resto.strip().replace("**", "").partition(":")
            lado = round((ancho_hoja - 2 * margen) * .4)
            cuerpo.append(parrafo(letras(que.strip() + ":", True) + "<w:r><w:tab/></w:r>" + letras(valor.strip()), despues=normal * 3,
                                  sangria=f'<w:tabs><w:tab w:val="left" w:pos="{lado}"/></w:tabs>', lado=f'<w:ind w:left="{lado}" w:hanging="{lado}"/>'))
        elif t.lower().startswith("[firma]"):
            gente = [[x.strip() for x in g.replace("**", "").split(" / ") if x.strip()] for g in t[7:].split("|")]
            cuerpo.append(firmas([g or ["\u00a0"] for g in gente][:8]))
        elif t.startswith("## "):
            banda = f'<w:shd w:val="clear" w:color="auto" w:fill="{tenue}"/>' if e["bandas"] else ""
            cuerpo.append(parrafo(letras(t[3:].replace("**", ""), True, tinte=color), _CENTRO if banda else "", normal * 6, banda, antes=normal * 8, junto=True))
        elif t.startswith("# "):
            cuerpo.append(parrafo(letras(t[2:].replace("**", ""), True, grande, color, e["subrayado"]), _CENTRO, normal * (6 if next((x for x in renglones[n + 1:] if x.strip()), "").startswith("# ") else 20), antes=normal * 6 if cuerpo else 0, junto=True))
        elif t.startswith(("^ ", "> ")):
            cuerpo.append(parrafo(letras(t[2:]), _CENTRO if t[0] == "^" else _DERECHA))
        elif t.startswith("- "):
            cuerpo.append(parrafo(letras("•\t" + t[2:]), despues=60, sangria='<w:ind w:left="567" w:hanging="283"/>'))
        elif t:
            cuerpo.append(parrafo(letras(t), _PAREJO if len(t) > 90 else "", normal * (14 if len(t) > 90 else 0 if sigue and re.match(r"[^#^>|\[-]", sigue) else 8)))
    if retrato:  # después de la portada, si la hay
        donde = cuerpo.index(salto) + 1 if salto in cuerpo[:6] else 0
        cuerpo.insert(donde, foto(retrato, 3, _DERECHA))
    for h in hojas:
        cuerpo.append(salto if cuerpo else "")
        cuerpo += [foto(datos, ancho, despues=400 if k < len(h) - 1 else 0) for k, (datos, ancho) in enumerate(h)]
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        inicio = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        z.writestr("[Content_Types].xml", inicio + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType='
                   '"application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="jpg" ContentType="image/jpeg"/><Override PartName="/word/document.xml" ContentType='
                   '"application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", inicio + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type='
                   '"http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        if imagenes:
            z.writestr("word/_rels/document.xml.rels", inicio + '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' + "".join(
                f'<Relationship Id="foto{n}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="media/foto{n}.jpg"/>' for n in range(1, len(imagenes) + 1)) +
                "</Relationships>")
            for n, datos in enumerate(imagenes, 1):
                z.writestr(f"word/media/foto{n}.jpg", datos)
        z.writestr("word/document.xml", inicio + '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
                   'xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                   'xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"><w:body>' + "".join(cuerpo) +
                   '<w:sectPr>' + f'<w:pgSz w:w="{ancho_hoja}" w:h="{alto_hoja}"{" w:orient=" + chr(34) + "landscape" + chr(34) if e["acostada"] else ""}/>' +
                   f'<w:pgMar w:top="{margen}" w:right="{margen}" w:bottom="{margen}" w:left="{margen}" w:header="567" w:footer="567" '
                   'w:gutter="0"/></w:sectPr></w:body></w:document>')
    return b.getvalue()
