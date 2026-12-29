"""La IA del mostrador con un Cloudflare y un Google falsos: nada sale a internet."""

import asyncio
import base64
import io
import json
import zipfile
from datetime import date

import xml.etree.ElementTree as ET

import httpx
import pytest
from PIL import Image, ImageDraw
from test_paginas_pedidos import csrf, equipo, ped  # noqa: F401

from panel import documentos, enderezar
from panel.datos import Conflicto
from panel.ia import IA, TOPE, comparar, ordenar, ordenar_pedido, ordenar_respuestas
from panel.pedidos import que_falta

FOTO = b"\xff\xd8" + b"x" * 200


def hoja(giro: int = 0) -> bytes:
    """Una hoja con renglones, girada."""
    im = Image.new("RGB", (900, 1200), "white")
    d = ImageDraw.Draw(im)
    for y in range(80, 1120, 40):
        for x in range(80, 800, 34):
            d.rectangle((x, y, x + 22, y + 14), fill="black")
    b = io.BytesIO()
    im.rotate(giro, expand=True, fillcolor="white").save(b, "JPEG")
    return b.getvalue()


IMAGEN = base64.b64encode(b"\xff\xd8" + b"i" * 300).decode()
CUENTA, LLAVE = "a" * 32, "llave-inventada-de-cloudflare"


def falsa(ped, contesta):  # noqa: F811
    vistos = []

    def atender(r: httpx.Request) -> httpx.Response:
        vistos.append(r)
        return contesta(r)
    ped.ajustar(ia_cuenta="", ia_llave="", ia_uso="", vision_llave="", vision_uso="")
    return IA(ped, httpx.MockTransport(atender)), vistos


def bien(resultado):
    return httpx.Response(200, json={"success": True, "result": resultado})


def test_conectar_prueba_la_llave_antes_de_guardarla(ped):  # noqa: F811
    ia, vistos = falsa(ped, lambda r: httpx.Response(403, json={"success": False}))
    for cuenta, llave in (("corta", LLAVE), (CUENTA, "x"), (CUENTA, LLAVE)):
        with pytest.raises(Conflicto):
            asyncio.run(ia.conectar(cuenta, llave))
    assert not ia.lista() and len(vistos) == 1 and vistos[0].headers["authorization"] == f"Bearer {LLAVE}"
    ia, _ = falsa(ped, lambda r: bien([]))
    asyncio.run(ia.conectar(f" {CUENTA.upper()} ", LLAVE))
    assert ia.lista()


def test_saca_figuras_y_se_detiene_antes_de_lo_que_se_paga(ped):  # noqa: F811
    ia, vistos = falsa(ped, lambda r: bien({"image": IMAGEN}))
    ped.ajustar(ia_cuenta=CUENTA, ia_llave=LLAVE)
    assert asyncio.run(ia.separar(FOTO, 'sirena" y {pulpo}\n')) == IMAGEN and ia.quedan() == TOPE - 1
    assert b"only the sirena y pulpo in the center" in vistos[0].read()
    ped.ajustar(ia_uso=f"{ia._hoy()}:{TOPE}")
    with pytest.raises(Conflicto, match="gratis de hoy"):
        asyncio.run(ia.separar(FOTO))
    assert len(vistos) == 1
    ped.ajustar(ia_uso=f"2020-01-01:{TOPE}")
    assert ia.quedan() == TOPE
    with pytest.raises(Conflicto):
        asyncio.run(ia.separar(b"GIF89a"))


@pytest.mark.parametrize("r", [httpx.Response(429, json={}), httpx.Response(500, text="x"), httpx.Response(200, json={"success": True, "result": {"image": "<script>"}})])
def test_si_la_ia_falla_lo_dice(ped, r):  # noqa: F811
    ia, _ = falsa(ped, lambda _: r)
    ped.ajustar(ia_cuenta=CUENTA, ia_llave=LLAVE)
    with pytest.raises(Conflicto):
        asyncio.run(ia.crear("un astronauta"))


def test_ordenar_no_se_cree_nada():
    r = ordenar('Claro: ```json {"nombre": "Ana\\n<b>", "numero": 7, "letra": "rara", "color_letras": "red", "color_numero": "#D4AF37", "personajes": ["Sirena", 4, {}], '
                '"figuras": [{"que": "pez", "caja": [0, 0, 9, 9]}, {"que": "x", "caja": [5, 5, 1, 1]}, 3], "caja_topper": [0, 0, 5000, 1]}```')
    assert r["nombre"] == "Ana <b>" and r["numero"] == "7" and r["letra"] == "" and r["color_letras"] == "" and r["color_numero"] == "#d4af37"
    assert r["figuras"] == [{"que": "pez", "caja": [0, 0, 9, 9]}, {"que": "x", "caja": None}] and r["caja_topper"] is None and r["personajes"] == ["Sirena", "4"]
    for malo in ("", "no es json", "[]", '{"figuras": 3}', "{" * 50):
        assert ordenar(malo)["figuras"] == []


def test_transcribir_y_buscar_la_original(ped):  # noqa: F811
    def contesta(r):
        if "googleapis" in str(r.url):
            assert "llave" not in str(r.url).lower() and r.headers["x-goog-api-key"].startswith("AIza")
            return httpx.Response(200, json={"responses": [{"webDetection": {"bestGuessLabels": [{"label": "sirena"}], "fullMatchingImages": [
                {"url": "https://ejemplo.com/a.png"}, {"url": "javascript:alert(1)"}, {"url": "http://ejemplo.com/b.png"}, {"url": 'https://x.com/"onerror='}],
                "visuallySimilarImages": [{"url": "https://ejemplo.com/a.png"}, {"url": "https://ejemplo.com/c.png"}]}}]})
        return bien({"choices": [{"message": {"content": "Hola\nmundo"}}]})
    ia, _ = falsa(ped, contesta)
    ped.ajustar(ia_cuenta=CUENTA, ia_llave=LLAVE)
    assert asyncio.run(ia.transcribir(hoja())) == "Hola\nmundo"
    with pytest.raises(Conflicto, match="no se pudo abrir"):
        asyncio.run(ia.transcribir(FOTO))
    with pytest.raises(Conflicto, match="no está conectada"):
        asyncio.run(ia.parecidas(FOTO))
    with pytest.raises(Conflicto):
        asyncio.run(ia.conectar_google("otra"))
    asyncio.run(ia.conectar_google("AIza" + "b" * 35))
    assert asyncio.run(ia.parecidas(FOTO)) == {"dice": "sirena", "imagenes": ["https://ejemplo.com/a.png", "https://ejemplo.com/c.png"]}


def test_word_sale_con_su_formato_y_se_puede_volver_a_leer():
    b = documentos.a_word("# CONSTANCIA\n\nYo, **José Peñalva** <gerente> & socio\x00\n> Tocoa, hoy\n- uno\n- 1. Ana\n| Nombre | Nota |\n|---|---|\n| Ana | 90 |\n\nFin")
    texto, xml = documentos.leer(b)["texto"], zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode()
    assert texto.startswith("CONSTANCIA") and "Yo, José Peñalva <gerente> & socio" in texto and "**" not in texto and "#" not in texto
    assert 'w:val="center"' in xml and 'w:val="right"' in xml and xml.count("<w:tr>") == 2 and "---" not in xml and "1. Ana" in texto and "• 1." not in texto.replace("\t", " ")
    assert zipfile.ZipFile(io.BytesIO(b)).testzip() is None and documentos.a_word("")[:2] == b"PK"


def test_las_pantallas_nuevas(equipo, ped):  # noqa: F811
    ped.ajustar(ia_cuenta="", ia_llave="", vision_llave="")
    for ruta in ("/panel/topper", "/panel/texto", "/panel/trabajo"):
        r = equipo.get(ruta)
        assert r.status_code == 200 and "blob:;" in r.headers["content-security-policy"], ruta
    assert equipo.get("/panel/ia").status_code == 303
    r = equipo.enviar("/panel/ia/hacer", que="crear", texto="un pez")
    assert r.status_code == 409 and "no está conectada" in json.loads(r.text)["error"]
    r = equipo.enviar("/panel/texto", texto="Hola\nmundo")
    assert r.headers["content-type"].startswith("application/vnd.openxml") and r.content[:2] == b"PK"
    ped.ajustar(ia_cuenta=CUENTA, ia_llave="secreta-que-no-se-ve", vision_llave="AIza" + "c" * 35)
    html = equipo.get("/panel/topper")
    assert "blob: https:;" in html.headers["content-security-policy"] and "secreta" not in html.text and "AIza" not in html.text
    assert "https:;" not in equipo.get("/panel/mostrador").headers["content-security-policy"]
    ped.ajustar(ia_cuenta="", ia_llave="", vision_llave="")


def test_ordenar_pedido_solo_deja_lo_que_cuadra():
    hoy = date(2026, 12, 28)
    r = ordenar_pedido('{"tipo":"impresion","detalle":"2 copias","dia":"2026-12-29","hora":"16:00","entrega":"retira","varios":true,"datos":'
                       '{"copias":2,"paginas":"muchas","color":"color","tamano":"A3","inventado":"x","caras":true}}', hoy)
    assert r["datos"] == {"copias": "2", "color": "Color"} and r["dia"] == "2026-12-29" and r["hora"] == "16:00" and r["varios"] and r["entrega"] == "retira"
    r = ordenar_pedido('{"tipo":"topper","dia":"2020-01-01","hora":"25:00","entrega":["x"],"datos":[1],"detalle":7}', hoy)
    assert r["tipo"] == "topper" and not any(r[k] for k in ("dia", "hora", "entrega", "datos", "detalle", "varios", "direccion"))
    for malo in ("", "x", "[]", '{"tipo":["impresion"]}', '{"tipo":"borrar"}'):
        assert ordenar_pedido(malo, hoy)["tipo"] == ""


def test_el_pedido_se_llena_con_lo_que_escribio(equipo, ped):  # noqa: F811
    ia, vistos = falsa(ped, lambda r: bien({"choices": [{"message": {"content": '{"tipo":"topper","detalle":"Topper","datos":{"nombre":"Valentina","edad":"6"}}'}}]}))
    ped.ajustar(ia_cuenta=CUENTA, ia_llave=LLAVE)
    r = asyncio.run(ia.pedido("Uno así pero que diga Valentina, 6"))
    assert r["datos"] == {"nombre": "Valentina", "edad": "6"} and r["cuando"] == "" and "acabado [Suelto" in json.loads(vistos[0].read())["messages"][0]["content"]
    with pytest.raises(Conflicto):
        asyncio.run(ia.pedido(" "))
    assert 'id="llenar"' in equipo.get("/panel/pedidos/nuevo").text
    ped.ajustar(ia_cuenta="", ia_llave="")
    assert 'id="llenar"' not in equipo.get("/panel/pedidos/nuevo").text  # sin IA se llena a mano, como siempre


def test_un_topper_con_foto_no_pregunta_lo_que_se_ve(ped):  # noqa: F811
    base = {"tipo": "topper", "estado": "nuevo", "datos": {}, "detalle": "", "enlace": "", "gusta": "", "dia": "", "hora": "", "entrega": "", "direccion": ""}
    sin, con = ({n for n, _ in que_falta(base | {"fotos": f})} for f in ([], [{"clase": "referencia"}]))
    assert sin - con == {"Tema", "Colores"} and "Nombre que lleva" in con and "Qué le gusta de la foto" not in con


def _contesta(ped, *respuestas):
    cola, pedidos_ = list(respuestas), []

    def r(peticion):
        pedidos_.append(json.loads(peticion.content))
        return httpx.Response(200, json={"success": True, "result": {"response": cola.pop(0)}})
    ped.ajustar(ia_cuenta="a" * 32, ia_llave="x" * 40)
    return IA(ped, httpx.MockTransport(r)), pedidos_


def test_arma_el_documento_y_lo_cambia_con_palabras(ped):  # noqa: F811
    borrador = "recomendacion de Ana Zuniga 0801-1990-00012 cel 9999-0001 ~~malo~~ se encuentra pendi solvente"
    ia, mando = _contesta(
        ped, "1", borrador, "[tipo] recomendacion\n# CARTA DE RECOMENDACIÓN\n^\n\nYo, **ANA ZÚÑIGA**, D.N.I. **0801-1990-0012**, pendiente.\n\n[firma] **ANA ZÚÑIGA** / [firma] Gerente\n[ojo] Leí bien\n[ojo] Falta el cargo",
        '{"tamano": 14, "papel": "a4", "letra": "Robada", "margen": 900}\nIGUAL', "{}\n# JUNTA\n\nOtro texto.", "{}\nIGUAL")
    d = asyncio.run(ia.documento([hoja()], "Cliente: es para un trabajo"))
    assert d["texto"] == "# CARTA DE RECOMENDACIÓN\n\nYo, **ANA ZÚÑIGA**, D.N.I. **0801-1990-0012**, pendiente.\n\n[firma] ANA ZÚÑIGA / Gerente"
    assert d["estilo"]["letra"] == "Times New Roman" and "malo" not in d["copia"] and "para un trabajo" in mando[2]["messages"][1]["content"]
    juntos = " ".join(d["ojo"])
    for aviso in ("tiene 12 números", "«Zuniga» y puse «Zúñiga»", "«9999» y no quedó", "«pendi» y puse «pendiente»", "Falta el cargo", "tachado no va: «malo»"):
        assert aviso in juntos, aviso
    assert "Leí bien" not in juntos
    c = asyncio.run(ia.cambiar(d["texto"], {}, "más grande en A4"))
    assert c["texto"] == d["texto"] and c["estilo"] == documentos.BASICO | {"tamano": 14, "papel": "a4", "margen": 6}
    assert asyncio.run(ia.cambiar(d["texto"], c["estilo"], "otro texto")) == {"texto": "# JUNTA\n\nOtro texto.", "estilo": c["estilo"]}
    with pytest.raises(Conflicto):
        asyncio.run(ia.cambiar(d["texto"], {}, "hola"))
    assert documentos.estilo({"tamano": "nan", "color": '"/><x', "letra": 5, "papel": None, "bandas": "si"}) == documentos.BASICO


def test_separa_a_quienes_firman():
    assert IA._derecho("[firma] ANA RUIZ / Gerente / LUIS PAZ / Tesorero") == "[firma] ANA RUIZ / Gerente | LUIS PAZ / Tesorero"
    assert IA._derecho("[firma] ANA RUIZ / Gerente / TIENDA LA ROSA / Cel. 9999-0001").count("|") == 0


def test_si_todo_calza_no_molesta():
    assert comparar("ana ruiz 0801-1990-00012 gana 12,500 desde 5 mayo 2021", "**ANA RUIZ** con D.N.I. **0801-1990-00012** gana **DOCE MIL LEMPIRAS (L. 12,500.00)** desde el 5 de mayo de 2021, a los 28 días de 2026", "28 de diciembre de 2026") == []


def test_word_con_membrete_portada_datos_y_firmas():
    b = documentos.a_word("[portada] CURRICULUM VITAE | ANA\n[membrete] TIENDA | Barrio | Tel\n# ANA\n## DATOS\n[dato] Celular: 9999-0001\n[firma] ANA / Gerente | LUIS | EVA", {"acostada": True, "bandas": True})
    xml = zipfile.ZipFile(io.BytesIO(b)).read("word/document.xml").decode()
    assert 'w:orient="landscape"' in xml and 'w:br w:type="page"' in xml and "w:pBdr" in xml and "w:shd" in xml and xml.count("<w:tbl>") == 2 and "[" not in xml
    texto = documentos.leer(b)["texto"]
    assert all(x in texto for x in ("Celular:", "9999-0001", "EVA", "Gerente"))


def test_solo_el_panel_puede_abrir_las_herramientas_al_lado(equipo):  # noqa: F811
    for ruta in ("/panel/hoja", "/panel/topper", "/panel/texto"):
        sola, junto = equipo.get(ruta), equipo.get(ruta + "?al-lado=1")
        assert "frame-ancestors 'none'" in sola.headers["content-security-policy"] and sola.headers["x-frame-options"] == "DENY" and 'class="tabs"' in sola.text
        assert "frame-ancestors 'self'" in junto.headers["content-security-policy"] and junto.headers["x-frame-options"] == "SAMEORIGIN" and 'class="tabs"' not in junto.text


def test_el_enlace_para_buscar_la_foto_solo_en_el_panel_de_verdad(equipo):  # noqa: F811
    r = equipo.enviar("/panel/ia/hacer", que="enlace")
    assert r.status_code == 409 and "error" in r.json()


def test_las_respuestas_no_prometen_nada():
    dicho = "Cliente: necesito unas 24 fotos"
    malas = ["Vale L 50 😊", "Son 300 lempiras", "Estará listo a las 4", "Ya está listo su pedido", "Le hacemos descuento", "Serían 36 fotos", "Vea www.ejemplo.com", "x", 7, None, "Hola {nombre}"]
    assert ordenar_respuestas(malas, dicho) == [] and ordenar_respuestas("no es lista", dicho) == []
    buenas = ["¡Claro! 😊 Puede enviarlas por este chat 📲", "¡Claro! Puede enviarlas por este chat", "Con gusto, ¿las 24 del mismo tamaño?"]
    assert ordenar_respuestas(buenas, dicho) == [buenas[0], buenas[2]]  # la repetida se va
    assert ordenar_respuestas(buenas + ["Mándeme las fotos", "¿De qué tamaño? 📸"], "Cliente: [mandó una foto]\n" + dicho) == [buenas[2], "¿De qué tamaño? 📸"]  # ya las mandó
    assert ordenar_respuestas(["Abrimos a las 8"], dicho, "- Horario: Abrimos a las 8") == ["Abrimos a las 8"]  # lo que escribió la tienda sí se puede


def test_pedido_trae_que_contestar(ped):  # noqa: F811
    crudo = json.dumps({"accion": "", "respuestas": ["¡Hola! 😊 ¿En qué le ayudamos?"]}, ensure_ascii=False)
    ia, mando = _contesta(ped, crudo, crudo, crudo)
    assert asyncio.run(ia.pedido("Cliente: Hola", True, False))["respuestas"] == ["¡Hola! 😊 ¿En qué le ayudamos?"]
    assert "TODAVÍA NO ha mandado" in mando[0]["messages"][0]["content"] and "empieza con «Bue" in mando[0]["messages"][0]["content"]
    assert asyncio.run(ia.pedido("Cliente: [mandó una foto]\nTienda: ¿Cuántas?", True))["respuestas"] == []  # lo último lo dijo la tienda
    assert "YA mandó" in mando[1]["messages"][0]["content"]
    with pytest.raises(Conflicto):
        asyncio.run(ia.pedido("Cliente: Hola"))


@pytest.mark.parametrize("giro", [0, 90, 180, 270, 4, 86])
def test_endereza_la_hoja_acostada(giro):
    im = enderezar.abrir(hoja(giro))
    assert enderezar.acostada(im) == (giro in (90, 270, 86))
    im, copias = enderezar.dos_posibles(hoja(giro))
    assert im.height > im.width and len(copias) == 2 and max(enderezar.abrir(copias[0]).size) <= 900
    a, b = (enderezar.abrir(x) for x in enderezar.partes(im, False))
    assert a.width == b.width == im.width and a.height + b.height > im.height  # se repite un pedazo: no se parte ningún renglón


def test_reconoce_que_foto_es_y_un_dato_por_renglon(ped):  # noqa: F811
    ia, _ = _contesta(ped, "Currículum.", "borrador", "no sé")
    assert [asyncio.run(ia.que_es(hoja())) for _ in range(3)] == ["curriculum", "borrador", "foto"]
    assert IA._derecho("[dato] A: 1   [dato] B: 2") == "[dato] A: 1\n[dato] B: 2"


def test_escanea_la_cedula(ped):  # noqa: F811
    im = Image.new("RGB", (1200, 1600), "#7a5a3a")
    ImageDraw.Draw(im).polygon([(250, 600), (950, 640), (930, 1080), (230, 1040)], fill="white")
    b = io.BytesIO()
    im.save(b, "JPEG")
    ia, _ = _contesta(ped, "1", '{"caja":[375,192,675,792]}', '{"arriba_izquierda":[83,122],"arriba_derecha":[152,940],"abajo_derecha":[910,918],"abajo_izquierda":[841,99]}')
    r = enderezar.abrir(base64.b64decode(asyncio.run(ia.escanear(b.getvalue(), True))))
    assert abs(r.width / r.height - 1.586) < .02 and min(r.getpixel((r.width // 2, r.height // 2))) > 240  # con la forma de una tarjeta
    assert min(r.getpixel((r.width // 10, r.height // 6))) > 240
    # si las esquinas no tienen sentido, queda el recorte simple; y si no halla nada, la foto entera
    ia, _ = _contesta(ped, "1", '{"caja":[375,192,675,792]}', "no sé", "2", "no sé")
    assert enderezar.abrir(base64.b64decode(asyncio.run(ia.escanear(b.getvalue(), True)))).width < 1000
    assert enderezar.abrir(base64.b64decode(asyncio.run(ia.escanear(b.getvalue(), False)))).height == 1600


def test_el_word_lleva_las_hojas_sumadas():
    f = hoja()
    z = zipfile.ZipFile(io.BytesIO(documentos.a_word("[portada] CURRICULUM | ANA\n\n# ANA\n\nHola\n\n[hoja]\n\nOtra", {}, [[(f, 8.56), (f, 8.56)], [(f, 90)]], f)))
    x = z.read("word/document.xml").decode()
    assert x.count("<w:drawing>") == 4 and x.count('w:type="page"') == 4 and "[hoja]" not in x
    assert x.index("CURRICULUM") < x.index("<w:drawing>") < x.index("Hola")  # la foto carnet, después de la portada
    assert f'cx="{round(8.56 * 360000)}"' in x and f'cx="{90 * 360000}"' not in x  # nada se sale de la hoja
    assert len([n for n in z.namelist() if n.startswith("word/media/")]) == 4
    ET.fromstring(x)
    solo = zipfile.ZipFile(io.BytesIO(documentos.a_word("", {}, [[(f, 8.56)]]))).read("word/document.xml").decode()
    assert 'w:type="page"' not in solo and solo.count("<w:drawing>") == 1


def test_el_word_se_baja_con_la_cedula_y_el_titulo(equipo):  # noqa: F811
    token = csrf(equipo.get("/panel/ajustes").text)

    def bajar(hojas, n=3, **mas):
        return equipo.post("/panel/texto", data={"csrf": token, "texto": "", "hojas": hojas, **mas}, files=[("imagen", ("a.jpg", hoja(), "image/jpeg"))] * n)
    r = bajar("[[[0, 8.56], [1, 8.56]], [[2, 16]]]", texto="# ANA", retrato="0")
    assert r.status_code == 200 and len([n for n in zipfile.ZipFile(io.BytesIO(r.content)).namelist() if "media" in n]) == 4
    assert bajar("[[[0, 8.56]]]").content[:2] == b"PK"  # solo la cédula, sin nada escrito
    for malo in ("[[[7, 8]]]", "[[0]]", "no", '[[[0, "x"]]]', "{}", "[]"):
        assert bajar(malo).status_code == 409, malo


def test_la_orilla_se_busca_en_la_foto_y_no_se_confia_en_la_ia():
    """La IA marca las esquinas a ojo; una franja negra dentro de la tarjeta no debe confundirse con su orilla."""
    im = Image.new("RGB", (800, 600), (120, 85, 60))
    d, de_verdad = ImageDraw.Draw(im), [(110, 120), (690, 90), (705, 470), (125, 500)]
    d.polygon(de_verdad, fill=(235, 238, 242))
    d.polygon([(112, 150), (691, 120), (693, 170), (114, 200)], fill=(20, 20, 20))
    a_ojo = [[(y + dy) * 1000 / 600, (x + dx) * 1000 / 800] for (x, y), (dx, dy) in zip(de_verdad, [(30, -25), (-28, 30), (25, 28), (-30, -26)])]
    esquinas = enderezar.afinar(im, enderezar.afinar(im, a_ojo))
    for (y, x), (vx, vy) in zip(esquinas, de_verdad):
        assert abs(x * .8 - vx) < 9 and abs(y * .6 - vy) < 9  # 1.5 % del ancho; la IA iba a 40
    sin_orilla = enderezar.afinar(Image.new("RGB", (800, 600), "white"), a_ojo)  # no se ve nada: queda como dijo la IA
    assert sum(sin_orilla, []) == pytest.approx(sum(a_ojo, []))
