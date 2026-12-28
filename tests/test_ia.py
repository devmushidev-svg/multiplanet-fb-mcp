"""La IA del mostrador con un Cloudflare y un Google falsos: nada sale a internet."""

import asyncio
import base64
import io
import json
import zipfile
from datetime import date

import httpx
import pytest
from test_paginas_pedidos import equipo, ped  # noqa: F401

from panel import documentos
from panel.datos import Conflicto
from panel.ia import IA, TOPE, ordenar, ordenar_pedido
from panel.pedidos import que_falta

FOTO = b"\xff\xd8" + b"x" * 200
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
    assert asyncio.run(ia.transcribir(FOTO)) == "Hola\nmundo"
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
