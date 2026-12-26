"""Las direcciones de los agentes, por HTTP: qué ve cada uno y qué no."""

import base64
import re

import pytest
from conftest import SECRETO, foto
from test_servidor import anonimo, app, csrf, entrar, mcp, sin_intentos, web  # noqa: F401

import server

PERMITIDAS = {
    "investigador": {"tomar_tarea", "fallar_tarea", "leer_hallazgos", "entregar_investigacion"},
    "redactor": {"tomar_tarea", "fallar_tarea", "entregar_texto"},
    "imagenes": {"tomar_tarea", "fallar_tarea", "entregar_imagen"},
    "critico": {"tomar_tarea", "fallar_tarea", "entregar_critica"},
}


def pedir(c, camino, metodo, origen="https://claude.ai", **params):
    r = c.post(camino, headers={"Accept": "application/json, text/event-stream", "Origin": origen},
               json={"jsonrpc": "2.0", "id": 1, "method": metodo, "params": params})
    return r.status_code, (r.json().get("result") if r.status_code == 200 else None)


def llamar(c, camino, herramienta, **args):
    _, r = pedir(c, camino, "tools/call", name=herramienta, arguments=args)
    return not r.get("isError", False), r["content"]


def direccion(web, rol):  # noqa: F811
    r = web.enviar("/panel/agentes", que="direccion", rol=rol)
    assert r.status_code == 200 and r.headers["cache-control"] == "no-store"
    return re.search(r"https://panel\.example(/agente/[\w-]{40,})", r.text).group(1)


@pytest.fixture
def caminos(web):  # noqa: F811
    with server.PANEL.almacen.tx() as cx:
        cx.execute("DELETE FROM hallazgos")
        cx.execute("DELETE FROM tareas")
    return {rol: direccion(web, rol) for rol in PERMITIDAS}


def test_cada_direccion_muestra_solo_lo_suyo(web, caminos):  # noqa: F811
    for rol, camino in caminos.items():
        assert {t["name"] for t in pedir(web, camino, "tools/list")[1]["tools"]} == PERMITIDAS[rol]
        for prohibida in ("publicar_ahora", "programar_post", "borrar_post", "crear_borrador", "entregar_texto"):
            if prohibida not in PERMITIDAS[rol]:
                bien, contenido = llamar(web, camino, prohibida, texto="Hola")
                assert not bien and "Unknown tool" in contenido[0]["text"]


def test_codigos_malos_viejos_y_quitados(web, anonimo, caminos):  # noqa: F811
    for malo in ("x", SECRETO, "a" * 43):
        assert pedir(anonimo, f"/agente/{malo}", "tools/list")[0] == 404
    viejo, nuevo = caminos["critico"], direccion(web, "critico")
    assert pedir(web, viejo, "tools/list")[0] == 404 and pedir(web, nuevo, "tools/list")[0] == 200
    assert pedir(web, nuevo, "tools/list", origen="https://malo.example")[0] == 403
    web.enviar("/panel/agentes", que="quitar", rol="critico")
    assert pedir(web, nuevo, "tools/list")[0] == 404
    # El código no sirve en la dirección principal, ni se guarda ni se vuelve a mostrar.
    codigo = caminos["redactor"].rsplit("/", 1)[1]
    assert web.post(f"/mcp/{codigo}").status_code == 404
    assert codigo not in web.get("/panel/agentes").text + web.get("/panel/actividad").text
    assert codigo.encode() not in server.PANEL.almacen.ruta.read_bytes()


def test_la_pagina_de_agentes_exige_sesion_y_csrf(anonimo, web):  # noqa: F811
    assert web.post("/panel/agentes", data={"que": "direccion", "rol": "critico"}).status_code == 403
    assert web.enviar("/panel/agentes", que="direccion", rol="jefe").status_code == 409
    anonimo.cookies.clear()
    assert anonimo.get("/panel/agentes").status_code == 303


def test_un_dia_completo_por_http(web, caminos, monkeypatch):  # noqa: F811
    async def recibir(imagenes, carpeta):
        (carpeta / "a.png").write_bytes(foto("green"))
        return [(carpeta / "a.png", 1, 60, 40)]
    monkeypatch.setattr(server, "_recibir_archivos_chat", recibir)

    def tomar(rol):
        bien, contenido = llamar(web, caminos[rol], "tomar_tarea")
        assert bien, contenido
        m = re.search(r'"tarea_id": (\d+)', contenido[0]["text"])
        return m and int(m.group(1)), contenido

    assert tomar("investigador")[0] is None
    assert web.enviar("/panel/agentes", que="crear").headers["location"].endswith("ok=creadas")
    assert web.enviar("/panel/agentes", que="crear").headers["location"].endswith("ok=ya-creadas")
    id, _ = tomar("investigador")
    bien, texto = llamar(web, caminos["investigador"], "entregar_investigacion", tarea_id=id,
                         fuentes=[{"nombre": "YouTube", "estado": "vacia"}], hallazgos=[])
    assert bien, texto
    id, _ = tomar("redactor")
    malo, texto = llamar(web, caminos["redactor"], "entregar_texto", tarea_id=id, texto="Todo a L 5.00 hoy",
                         encargo_imagen="Una mesa alegre", productos=[])
    assert not malo and "No se guardó" in texto[0]["text"]
    assert llamar(web, caminos["redactor"], "entregar_texto", tarea_id=id, texto="Feliz día <b>a todos</b>",
                  encargo_imagen="Una mesa alegre", productos=[])[0]
    id, _ = tomar("imagenes")
    archivo = [{"download_url": "https://files.oaiusercontent.com/x", "file_id": "f1"}]
    bien, texto = llamar(web, caminos["imagenes"], "entregar_imagen", tarea_id=id, imagenes=archivo)
    assert bien, texto
    id, contenido = tomar("critico")
    imagen = next(x for x in contenido if x["type"] == "image")
    assert base64.b64decode(imagen["data"])[:2] == b"\xff\xd8" and "Agente" not in contenido[0]["text"]
    assert llamar(web, caminos["critico"], "entregar_critica", tarea_id=id, veredicto="pasa", fallas=[])[0]
    b = server.PANEL.almacen.listar(("pendiente",))[0]
    detalle = web.get(f"/panel/borradores/{b['id']}").text
    assert "no encontró errores" in detalle and "<b>a todos" not in detalle
    assert "Terminó: revisar" in web.get("/panel/actividad").text and "El trabajo de hoy" in web.get("/panel").text


def test_el_esquema_de_imagenes_es_el_de_chatgpt(web, caminos):  # noqa: F811
    t = next(x for x in pedir(web, caminos["imagenes"], "tools/list")[1]["tools"] if x["name"] == "entregar_imagen")
    assert t["_meta"]["openai/fileParams"] == ["imagenes"]
    assert t["inputSchema"]["$defs"]["OpenAIFile"]["additionalProperties"] is False


def test_la_direccion_principal_no_cambia(web):  # noqa: F811
    assert mcp(web, "tomar_tarea")[0] is False
