"""El servidor completo: panel web, herramientas MCP nuevas y las de antes."""

import asyncio
import json
import os
import re
import subprocess
import sys
import time

import httpx
import pytest
from conftest import CLAVE, RAIZ, SECRETO, foto
from starlette.testclient import TestClient

import server

ANTES = json.loads((RAIZ / "tests/herramientas_anteriores.json").read_text(encoding="utf-8"))
BASE = "https://panel.example"


@pytest.fixture(scope="module")
def app():
    aplicacion = server.mcp.streamable_http_app()
    with TestClient(aplicacion, base_url=BASE, follow_redirects=False):  # enciende también el publicador
        yield aplicacion


@pytest.fixture(autouse=True)
def sin_intentos():
    with server.PANEL.almacen.tx() as cx:
        cx.execute("DELETE FROM intentos")


@pytest.fixture
def anonimo(app):
    return TestClient(app, base_url=BASE, follow_redirects=False)


def csrf(html):
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def entrar(c, clave=CLAVE, usuario="mario"):
    return c.post("/panel/entrar", data={"csrf": csrf(c.get("/panel/entrar").text), "usuario": usuario, "clave": clave})


@pytest.fixture
def web(anonimo):
    assert entrar(anonimo).status_code == 303
    anonimo.token = csrf(anonimo.get("/panel").text)
    anonimo.enviar = lambda ruta, **d: anonimo.post(ruta, data={"csrf": anonimo.token, **d})
    return anonimo


def mcp(c, herramienta, _origen="https://claude.ai", **args):
    r = c.post(f"/mcp/{SECRETO}", headers={"Accept": "application/json, text/event-stream", "Origin": _origen},
               json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                     "params": {"name": herramienta, "arguments": args}})
    if r.status_code != 200:
        return r.status_code, ""
    res = r.json()["result"]
    return not res.get("isError", False), res["content"][0].get("text", "")


def nuevo(c, texto="Hola", **k):
    ok, salida = mcp(c, "crear_borrador", agente="Claude", texto=texto, **k)
    assert ok is True, salida
    return int(re.search(r"Borrador (\d+)", salida).group(1))


def estado(id):
    return server.PANEL.almacen.borrador(id)["estado"]


def esperar(id, *esperados):
    limite = time.time() + 5
    while estado(id) not in esperados and time.time() < limite:
        time.sleep(0.02)
    return estado(id)


# -- acceso ----------------------------------------------------------------------------------

@pytest.mark.parametrize("ruta", ["/panel", "/panel/borradores", "/panel/borradores/1", "/panel/calendario",
                                  "/panel/resultados", "/panel/actividad", "/panel/productos", "/panel/foto/" + "a" * 64])
def test_sin_sesion_manda_a_entrar(anonimo, ruta):
    r = anonimo.get(ruta)
    assert (r.status_code, r.headers["location"]) == (303, "/panel/entrar")


def test_entrar_cookie_y_salir(anonimo):
    r = entrar(anonimo)
    galleta = next(v for v in r.headers.get_list("set-cookie") if v.startswith("__Host-panel="))
    assert all(x in galleta for x in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    pagina = anonimo.get("/panel")
    assert pagina.status_code == 200 and "Modo simulado" in pagina.text
    assert "default-src 'none'" in pagina.headers["content-security-policy"]
    vieja = anonimo.cookies["__Host-panel"]
    anonimo.post("/panel/salir", data={"csrf": csrf(pagina.text)})
    anonimo.cookies.set("__Host-panel", vieja, domain="panel.example")
    assert anonimo.get("/panel").status_code == 303  # la sesión se cierra en el servidor, no solo en el navegador


@pytest.mark.parametrize("datos", [{"clave": "otra-clave-larga"}, {"usuario": "admin"}, {"clave": ""}])
def test_datos_malos(anonimo, datos):
    r = entrar(anonimo, **datos)
    assert r.status_code == 401 and "incorrectos" in r.text


def test_limite_de_intentos(anonimo):
    assert [entrar(anonimo, "mala-mala-mala").status_code for _ in range(5)] == [401] * 5
    assert entrar(anonimo).status_code == 429  # ni con la contraseña correcta


def test_csrf(web, anonimo):
    id = nuevo(web)
    ruta = f"/panel/borradores/{id}/aprobar"
    assert web.post(ruta, data={"version": 1}).status_code == 403
    assert web.post(ruta, data={"version": 1, "csrf": "x"}).status_code == 403
    malo = web.post(ruta, data={"version": 1, "csrf": web.token}, headers={"Origin": "https://malo.example"})
    assert malo.status_code == 403 and estado(id) == "pendiente"


def test_el_secreto_del_mcp_no_aparece(web):
    id = nuevo(web)
    for ruta in ("/panel", "/panel/borradores", f"/panel/borradores/{id}", f"/panel/borradores/{id}/corregir",
                 "/panel/calendario", "/panel/resultados", "/panel/actividad", "/panel/productos"):
        r = web.get(ruta)
        assert r.status_code == 200 and SECRETO not in r.text and SECRETO not in str(r.headers)


def test_texto_malicioso_se_muestra_como_texto(web):
    id = nuevo(web, '<script>alert(1)</script>"><img src=x onerror=alert(1)>')
    for ruta in ("/panel", f"/panel/borradores/{id}", f"/panel/borradores/{id}/corregir", "/panel/actividad"):
        html = web.get(ruta).text
        assert "<script>alert" not in html and "<img src=x" not in html


# -- recorrido completo ----------------------------------------------------------------------

def test_recorrido_completo(web):
    (server.BANDEJA / "ramo.png").write_bytes(foto())
    web.enviar("/panel/productos", nombre="Ramo de prueba", precio="1,111.50")
    ok, lista = mcp(web, "listar_productos")
    pid = int(re.search(r"(\d+): Ramo de prueba = L 1,111\.50", lista).group(1))
    id = nuevo(web, "Ramo a L 999", productos=[pid], imagenes=["ramo.png"], pagina="floristeria")
    assert "NO SE PUEDE APROBAR" in mcp(web, "leer_borrador", borrador_id=id)[1]
    ruta = f"/panel/borradores/{id}"
    assert "Corregí antes de aprobar" in web.get(ruta).text
    r = web.enviar(f"{ruta}/aprobar", version=1)
    assert r.status_code == 409 and "no coincide" in r.text and estado(id) == "pendiente"

    sha = server.PANEL.almacen.borrador(id)["fotos"][0]
    assert web.get(f"/panel/foto/{sha}").headers["content-type"] == "image/jpeg"
    r = web.enviar(f"{ruta}/corregir", version=1, texto="Ramo a L 1,111.50", pagina="floristeria", productos=pid,
                   fotos=sha, fecha="")
    assert r.status_code == 303
    assert web.enviar(f"{ruta}/aprobar", version=1).status_code == 409  # la versión 1 ya no vale
    assert web.enviar(f"{ruta}/aprobar", version=2).headers["location"].endswith("ok=aprobado")
    assert web.enviar(f"{ruta}/aprobar", version=2).headers["location"].endswith("ok=ya")
    assert esperar(id, "publicado") == "publicado"
    pub = server.PANEL.almacen.borrador(id)["publicacion"]
    assert pub["simulado"] == 1 and pub["post_id"]
    assert not (server.BANDEJA / "ramo.png").exists()  # pasó a usadas
    registro = [json.loads(x) for x in server.REGISTRO.read_text(encoding="utf-8").splitlines()]
    assert len([x for x in registro if x.get("borrador") == id]) == 1
    assert "Ramo a L 1,111.50" in web.get("/panel/resultados").text


def test_corregir_no_pierde_lo_escrito(web):
    id = nuevo(web)
    r = web.enviar(f"/panel/borradores/{id}/corregir", version=1, texto="Mi texto largo", pagina="tocoa",
                   fecha="2020-01-01T10:00")
    assert r.status_code == 409 and "ya pasó" in r.text and "Mi texto largo" in r.text


def test_facebook_tarda_y_queda_desconocido(web, monkeypatch):
    llamadas = []

    async def sin_respuesta(*a, **k):
        llamadas.append(a)
        raise server.SinRespuestaFacebook("tiempo agotado")

    monkeypatch.setattr(server, "_graph", sin_respuesta)
    id = nuevo(web)
    web.enviar(f"/panel/borradores/{id}/aprobar", version=1)
    assert esperar(id, "desconocido") == "desconocido"
    server.PANEL.publicador.despertar()
    time.sleep(0.2)
    assert len(llamadas) == 1
    assert "Sí salió" in web.get(f"/panel/borradores/{id}").text


def test_facebook_dice_que_no(web, monkeypatch):
    async def rechaza(*a, **k):
        raise server.ErrorFacebook("Meta respondió error 200: falta un permiso")

    monkeypatch.setattr(server, "_graph", rechaza)
    id = nuevo(web)
    web.enviar(f"/panel/borradores/{id}/aprobar", version=1)
    assert esperar(id, "fallido") == "fallido"


@pytest.mark.parametrize("falla,duda", [(httpx.ReadTimeout("x"), True), (httpx.RemoteProtocolError("x"), True),
                                        (httpx.ConnectError("x"), False)])
def test_graph_distingue_lo_que_pudo_salir(monkeypatch, falla, duda):
    async def pedir(*a, **k):
        raise falla

    monkeypatch.setattr(server, "DRY_RUN", False)
    monkeypatch.setattr(httpx.AsyncClient, "request", pedir)
    with pytest.raises(server.ErrorFacebook) as e:
        asyncio.run(server._graph("POST", "x"))
    assert isinstance(e.value, server.SinRespuestaFacebook) is duda
    assert str(e.value) == "No pude completar la solicitud a Meta."  # el mismo mensaje de siempre


def test_el_panel_no_publica_de_verdad(monkeypatch):
    from panel import Rechazada
    monkeypatch.setattr(server, "DRY_RUN", False)
    with pytest.raises(Rechazada):
        asyncio.run(server._publicar_aprobado({"simulado": 1}))


# -- herramientas ----------------------------------------------------------------------------

def describir():
    return {t.name: {"description": t.description, "inputSchema": t.inputSchema, "meta": t.meta,
                     "annotations": t.annotations.model_dump(exclude_none=True) if t.annotations else None}
            for t in asyncio.run(server.mcp.list_tools())}


def test_herramientas_de_antes_identicas_y_nuevas_sin_aprobar():
    ahora = describir()
    assert {n: ahora[n] for n in ANTES} == ANTES
    assert set(ahora) - set(ANTES) == {"crear_borrador", "crear_borrador_con_imagenes_chat", "corregir_borrador",
                                       "leer_borrador", "listar_borradores", "listar_productos", "registrar_actividad"}


def test_ninguna_herramienta_nueva_llega_a_aprobar(web, monkeypatch):
    """Se ejecutan todas con las funciones de aprobar y publicar saboteadas."""
    a = server.PANEL.almacen

    def prohibido(*_, **__):
        raise AssertionError("una herramienta MCP intentó aprobar")

    for nombre in ("aprobar", "rechazar", "reintentar", "aclarar", "guardar_producto"):
        monkeypatch.setattr(a, nombre, prohibido)
    id = nuevo(web)
    assert mcp(web, "corregir_borrador", agente="Claude", borrador_id=id, version=1, texto="Otro")[0] is True
    assert mcp(web, "corregir_borrador", agente="Claude", borrador_id=id, version=1, texto="Viejo")[0] is False
    for h, args in (("leer_borrador", {"borrador_id": id}), ("listar_borradores", {"estado": "pendiente"}),
                    ("listar_productos", {}),
                    ("registrar_actividad", {"agente": "ChatGPT", "tarea": "Revisé fotos", "borrador_id": id})):
        assert mcp(web, h, **args)[0] is True
    assert estado(id) == "pendiente"
    assert mcp(web, "aprobar_borrador", borrador_id=id)[0] is False


def test_agente_que_corrige_anula_la_aprobacion(web):
    id = nuevo(web, fecha="2090-01-01 09:00")
    web.enviar(f"/panel/borradores/{id}/aprobar", version=1)
    assert estado(id) == "aprobado"
    mcp(web, "corregir_borrador", agente="Claude", borrador_id=id, version=1, texto="Cambiado")
    assert estado(id) == "pendiente"


def test_actividad_en_hoy(web):
    mcp(web, "registrar_actividad", agente="ChatGPT", tarea="Tarea vieja")
    mcp(web, "registrar_actividad", agente="chatgpt", tarea="Tarea nueva")
    mcp(web, "registrar_actividad", agente="ChatGPT", tarea="Tarea a medias", estado="en_curso")
    hoy = web.get("/panel").text
    assert "Tarea nueva" in hoy and "Tarea vieja" not in hoy and "Tarea a medias" not in hoy


def test_borrador_con_imagen_de_chatgpt(web, monkeypatch):
    async def descargar(cliente, url, ruta, *a, **k):
        ruta.write_bytes(foto("green"))
        return ruta.stat().st_size

    monkeypatch.setattr(server, "_descargar_archivo_chat", descargar)
    archivo = {"download_url": "https://files.oaiusercontent.com/x", "file_id": "f1"}
    ok, salida = mcp(web, "crear_borrador_con_imagenes_chat", agente="ChatGPT", texto="Con foto", imagenes=[archivo])
    assert ok is True and "PENDIENTE" in salida and "fotos: 1" in salida


def test_herramientas_de_antes_siguen_funcionando(web, monkeypatch):
    (server.BANDEJA / "vieja.png").write_bytes(foto())
    assert "vieja.png" in mcp(web, "listar_imagenes")[1]
    ok, salida = mcp(web, "publicar_ahora", texto="Hola", imagenes=["vieja.png"])
    assert ok is True and salida.startswith("Publicado (simulado) en Multiplanet Tocoa")
    assert not (server.BANDEJA / "vieja.png").exists()

    async def descargar(cliente, url, ruta, *a, **k):
        ruta.write_bytes(foto("green"))
        return ruta.stat().st_size

    monkeypatch.setattr(server, "_descargar_archivo_chat", descargar)
    archivo = {"download_url": "https://files.oaiusercontent.com/x", "file_id": "f1"}
    assert "Verifiqué 1 imagen" in mcp(web, "verificar_imagenes_chat", imagenes=[archivo])[1]
    assert "PNG" in mcp(web, "verificar_imagen_chat", imagen=archivo)[1]
    for h, args in (("programar_post_con_imagenes", {"imagenes": [archivo]}), ("publicar_imagen_chat", {"imagen": archivo})):
        ok, salida = mcp(web, h, texto="Hola", pagina="floristeria", **args)
        assert ok is True and "Publicado (simulado) en Multiplanet Floristería" in salida
    assert mcp(web, "publicar_imagen_chat", texto="x", imagen="/mnt/data/a.png")[0] is False


@pytest.mark.parametrize("origen,codigo", [("https://claude.ai", True), ("https://claude.com", True),
                                           ("https://claude.com.malo.example", 403), ("http://claude.com", 403)])
def test_origenes(web, origen, codigo):
    assert mcp(web, "listar_imagenes", _origen=origen)[0] == codigo


def correr(**extra):
    codigo = ("import asyncio, json, server; print(json.dumps({'panel': server.PANEL is not None, "
              "'rutas': [r.path for r in server.mcp._custom_starlette_routes], "
              "'tools': sorted(t.name for t in asyncio.run(server.mcp.list_tools())), "
              "'instrucciones': 'Panel' in server.mcp.instructions}))")
    entorno = {k: v for k, v in os.environ.items() if not k.startswith("PANEL_")} | extra
    r = subprocess.run([sys.executable, "-c", codigo], cwd=RAIZ, env=entorno, capture_output=True, text=True, check=True)
    return json.loads(r.stdout.splitlines()[-1])


HASH = {"PANEL_USUARIO": "mario", "PANEL_CLAVE_HASH": os.environ["PANEL_CLAVE_HASH"]}


@pytest.mark.parametrize("extra", [
    {}, {"PANEL_USUARIO": "mario"}, {"PANEL_USUARIO": "mario", "PANEL_CLAVE_HASH": "clave-en-texto-plano"},
    {**HASH, "FB_DRY_RUN": "0", "FB_PAGE_ID": "1", "FB_PAGE_TOKEN": "inventado"}])
def test_panel_apagado_y_lo_demas_igual(tmp_path, extra):
    r = correr(DATA_DIR=str(tmp_path), **extra)
    assert r["panel"] is False and r["tools"] == sorted(ANTES) and not r["instrucciones"]
    assert not any(x.startswith("/panel") for x in r["rutas"])
    assert not list(tmp_path.glob("*.db"))


def test_panel_encendido(tmp_path):
    assert correr(DATA_DIR=str(tmp_path), **HASH)["panel"] is True
