"""La oficina de los agentes y los archivos fijos del panel."""

import gzip
import re
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from panel import archivos, demo
from panel.cola import ROLES, Cola
from panel.oficina import estado, hora_del_cielo
from panel.pedidos import Pedidos
from test_agentes import caminos  # noqa: F401
from test_paginas_pedidos import equipo, ped  # noqa: F401

import server

TZ = ZoneInfo("America/Tegucigalpa")


def codigo(camino):
    return camino.rstrip("/").split("/")[-1]


def test_la_oficina_es_solo_del_dueno(anonimo):
    r = anonimo.get("/panel/oficina.json")
    assert r.status_code == 303 and "/panel/entrar" in r.headers["location"]


def test_el_equipo_no_ve_la_oficina(equipo):  # noqa: F811
    r = equipo.get("/panel/oficina.json")
    assert r.status_code == 303 and r.headers["location"].startswith("/panel/mostrador")


def test_la_oficina_muestra_lo_que_pasa_y_ningun_secreto(web, caminos):  # noqa: F811
    antes = web.get("/panel/oficina.json").json()["agentes"]
    assert set(antes) == set(ROLES) and all(a["estado"] == "duerme" for a in antes.values())
    actividad = server.PANEL.almacen.actividad()
    for _ in range(3):
        web.get("/panel/oficina.json")
    assert server.PANEL.almacen.actividad() == actividad and not server.PANEL.cola.tareas()  # mirar no cambia nada
    assert web.post("/panel/oficina.json").status_code in (404, 405)
    web.enviar("/panel/agentes", que="crear")
    r, hoy = web.get("/panel/oficina.json"), web.get("/panel/agentes").text
    assert r.json()["agentes"]["investigador"]["estado"] == "espera"
    assert not any(codigo(c) in r.text or codigo(c) in hoy for c in caminos.values())


@pytest.mark.parametrize("hora,cielo", [(0, "noche"), (4, "noche"), (5, "alba"), (7, "dia"), (16, "dia"), (17, "tarde"), (19, "noche")])
def test_el_cielo_sigue_la_hora_de_honduras(hora, cielo):
    assert hora_del_cielo(datetime(2026, 1, 5, hora, tzinfo=TZ)) == cielo


def test_archivos_fijos(anonimo):
    for nombre in archivos._LUGAR:
        r = anonimo.get(archivos.url(nombre))
        assert r.status_code == 200 and len(r.content) > 200, nombre
        assert "immutable" in r.headers["cache-control"], nombre
    guardado = (archivos.CARPETA / "oficina.js.gz").read_bytes()
    sin_gzip = anonimo.get("/panel/estatico/oficina.js", headers={"accept-encoding": "identity"})
    assert "content-encoding" not in sin_gzip.headers and sin_gzip.content == gzip.decompress(guardado)
    for malo in ("nada.css", "..%2Fweb.py", "LICENCIA-figtree.txt"):
        assert anonimo.get(f"/panel/estatico/{malo}").status_code == 404


def test_la_hoja_de_estilos_no_pide_nada_de_afuera():
    css = archivos.leer("panel.css")[0].decode()
    assert re.findall(r"url\(([^)]*)\)", css) and all(u.startswith("/panel/estatico/") for u in re.findall(r"url\(([^)]*)\)", css))


def test_el_dia_de_ejemplo_no_se_duplica_ni_se_vence(almacen, tmp_path):
    cola = Cola(almacen)
    demo.cargar(almacen)
    assert demo.cargar_dia(cola) and not demo.cargar_dia(cola)
    cola.vuelta()
    agentes = estado(almacen, cola, Pedidos(tmp_path, almacen.tz, almacen.reloj))["agentes"]
    assert {r: a["estado"] for r, a in agentes.items()} == {
        "investigador": "hecho", "redactor": "hecho", "imagenes": "trabaja", "critico": "trabaja", "video": "trabaja",
        "analista": "espera", "atencion": "hecho"}
