"""La pantalla de quien atiende: el tablero, la hoja para imprimir y las respuestas listas."""

import re
import shutil
import subprocess
from pathlib import Path

import pytest
from test_paginas_pedidos import anotar, equipo, ped  # noqa: F401

from panel.pedidos import ideas


def test_el_tablero_lleva_cada_trabajo_al_siguiente_paso(equipo, ped):  # noqa: F811
    id = anotar(equipo, tipo="impresion", d_impresion_paginas="4", d_impresion_copias="1", d_impresion_color="Color", d_impresion_tamano="Carta")
    for boton, estado in (("Empezar", "haciendo"), ("Marcar listo", "listo")):
        html = equipo.get("/panel/mostrador").text
        assert "Ana Inventada" in html and boton in html
        r = equipo.enviar(f"/panel/pedidos/{id}/hacer", que="avanzar", version=ped.pedido(id)["version"], volver="mostrador")
        assert r.status_code == 303 and r.headers["location"].startswith("/panel/mostrador?") and ped.pedido(id)["estado"] == estado
    html = equipo.get("/panel/mostrador").text
    assert "Cobrar L 1,111.50" in html and ">Entregar<" not in html  # con saldo se cobra en la ficha, no de un toque
    equipo.enviar(f"/panel/pedidos/{id}/hacer", que="pagar", monto="1111.50", metodo="Efectivo", llave="llave-de-prueba-1")
    html = equipo.get("/panel/mostrador").text
    assert ">Entregar<" in html and "</p>0" not in html and "</span>0" not in html  # sin saldo no aparece un cero suelto


def test_el_equipo_ve_lo_suyo_y_el_dueno_tambien(equipo, ped):  # noqa: F811
    for ruta in ("/panel/mostrador", "/panel/hoja", "/panel/respuestas"):
        r = equipo.get(ruta)
        assert r.status_code == 200 and "Publicaciones" not in r.text, ruta
    assert "Primero" not in equipo.get("/panel/hoja").text and 'type="module"' in equipo.get("/panel/hoja").text


def test_las_respuestas_las_cambia_solo_el_dueno(equipo, ped):  # noqa: F811
    antes = ped.respuestas()
    assert antes and equipo.enviar("/panel/respuestas", que="guardar", id="0", titulo="x", texto="y").status_code == 409
    assert equipo.enviar("/panel/respuestas", que="quitar", id=str(antes[0]["id"])).status_code == 409 and ped.respuestas() == antes


def test_el_dueno_agrega_y_quita_respuestas(web, ped):  # noqa: F811
    assert web.enviar("/panel/respuestas", que="guardar", id="0", titulo="Horario <b>", texto="Abrimos a las {hora}").status_code == 303
    nueva = ped.respuestas()[-1]
    html = web.get("/panel/respuestas").text
    assert "Horario &lt;b&gt;" in html and "<b>" not in html.split("Horario")[1][:4] and 'data-hueco="hora"' in html
    assert web.enviar("/panel/respuestas", que="guardar", id=str(nueva["id"]), titulo="", texto="x").status_code == 409
    assert web.enviar("/panel/respuestas", que="quitar", id=str(nueva["id"])).status_code == 303 and nueva not in ped.respuestas()


def test_las_ideas_no_llevan_datos_del_cliente(web, ped):  # noqa: F811
    p = ped.pedido(anotar(web))
    assert ideas(p) == "topper para pastel Mariposas lila"
    enlace = re.search(r'href="(https://www\.pinterest\.com[^"]+)"', web.get(f"/panel/pedidos/{p['id']}").text)[1]
    assert "Sof" not in enlace and "Ana" not in enlace and "9999" not in enlace


@pytest.mark.skipif(not shutil.which("node"), reason="hace falta Node para probar hoja.js")
def test_las_cuentas_de_la_hoja():
    r = subprocess.run(["node", "--test", str(Path(__file__).with_name("hoja.test.mjs")), str(Path(__file__).with_name("topper.test.mjs"))], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout[-3000:]


def test_el_equipo_entra_con_el_mismo_enlace_sin_contrasena(web, ped, app):  # noqa: F811
    from starlette.testclient import TestClient
    assert web.enviar("/panel/equipo", que="agregar", nombre="Ashley").status_code == 303
    assert web.enviar("/panel/equipo", que="agregar", nombre="ashley").status_code == 409
    camino = re.search(r'(/panel/turno/[\w-]{24})"', web.get("/panel/equipo").text)[1]
    assert camino == re.search(r'(/panel/turno/[\w-]{24})"', web.get("/panel/equipo").text)[1]  # siempre el mismo
    for _ in range(2):  # sirve en varias compus
        otra = TestClient(app, base_url=web.base_url, follow_redirects=False)
        assert "Ashley" in otra.get(camino).text and otra.get(camino[:-1] + "_x").status_code == 404
        assert otra.get("/panel/mostrador").status_code == 303
        r = otra.post(camino, data={"nombre": "Ashley"})
        assert r.headers["location"] == "/panel/chats" and "Pedidos" in otra.get("/panel/mostrador").text
        assert otra.get("/panel/equipo").status_code == 303
        for malo in ("mario", "Nadie", ""):  # el enlace no abre la cuenta del dueño
            assert otra.post(camino, data={"nombre": malo}).status_code == 200
    assert otra.post(camino, data={"nombre": "Ashley"}, headers={"origin": "https://otro.example"}).status_code == 403
    assert web.enviar("/panel/equipo", que="enlace").status_code == 303
    assert otra.get("/panel/mostrador").status_code == 303 and otra.get(camino).status_code == 404 and web.get("/panel").status_code == 200


def test_hoy_pone_cada_entrega_en_su_hora(web, ped):  # noqa: F811
    from datetime import timedelta
    ahora = ped.local()
    uno = ped.pedido(anotar(web, cuando="hoy", hora="16:30"))
    html = web.get("/panel").text
    assert uno["dia"] == ahora.date().isoformat() and "Lo que sigue" in html
    empieza = max(7, min(ahora.hour - 2, 11))
    assert f'class="cita q{max(0, min((16 - empieza) * 4 + 2, 31))} f0' in html and "style=" not in html
    anotar(web, cuando="otro", dia=(ahora + timedelta(days=3)).date().isoformat(), hora="16:30")
    assert web.get("/panel").text.count('class="cita ') == 1  # lo de otro día no va en la línea de hoy


def test_el_tablero_se_queda_donde_estaba(web, ped):  # noqa: F811
    p = ped.pedido(anotar(web))
    for volver, a in (("pedidos", "/panel/pedidos?ok="), ("hoy", "/panel?ok="), ("https://otro.example", f"/panel/pedidos/{p['id']}?ok=")):
        r = web.enviar(f"/panel/pedidos/{p['id']}/hacer", que="avanzar", version=ped.pedido(p["id"])["version"], igual="1", volver=volver)
        assert r.status_code == 303 and r.headers["location"].startswith(a), volver
