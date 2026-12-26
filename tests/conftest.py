"""Todo corre en modo simulado, con una carpeta temporal y claves inventadas."""

import io
import os
import re
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
from PIL import Image

RAIZ = Path(__file__).parent.parent
sys.path.insert(0, str(RAIZ))
from panel.acceso import crear_hash  # noqa: E402

SECRETO = "secreto-inventado-para-pruebas"
CLAVE = "clave-inventada-123"
for nombre in list(os.environ):
    if nombre.startswith(("FB_", "PANEL_")):
        del os.environ[nombre]
os.environ.update(MCP_SECRET=SECRETO, FB_DRY_RUN="1", DATA_DIR=tempfile.mkdtemp(prefix="fbmcp-pruebas-"),
                  PUBLIC_HOST="panel.example", PANEL_USUARIO="mario", PANEL_CLAVE_HASH=crear_hash(CLAVE),
                  PANEL_DEMO="0", ZONA_HORARIA="America/Tegucigalpa")


class Reloj:
    def __init__(self):
        self.t = datetime(2030, 5, 10, 18, 0, tzinfo=timezone.utc)  # mediodía en Honduras

    def __call__(self):
        return self.t

    def avanzar(self, **k):
        self.t += timedelta(**k)


@pytest.fixture
def reloj():
    return Reloj()


@pytest.fixture
def almacen(tmp_path, reloj):
    from panel.datos import Almacen
    a = Almacen(tmp_path, ZoneInfo("America/Tegucigalpa"), True, reloj)
    a.arrepentirse = timedelta(0)  # la espera tiene su propia prueba
    return a


def foto(color="red", formato="PNG", **extra) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(buf, formato, **extra)
    return buf.getvalue()


# -- el servidor entero, por HTTP: se enciende una sola vez para todas las pruebas ---------------

BASE = "https://panel.example"


@pytest.fixture(scope="session")
def app():
    import server
    from starlette.testclient import TestClient
    aplicacion = server.mcp.streamable_http_app()
    server.PANEL.almacen.arrepentirse = timedelta(0)
    with TestClient(aplicacion, base_url=BASE, follow_redirects=False):  # enciende también el publicador
        yield aplicacion


@pytest.fixture
def sin_intentos(app):
    import server
    with server.PANEL.pedidos.tx() as cx:
        cx.execute("DELETE FROM intentos")


@pytest.fixture
def anonimo(app, sin_intentos):
    from starlette.testclient import TestClient
    return TestClient(app, base_url=BASE, follow_redirects=False)


def csrf(html):
    return re.search(r'name="csrf" value="([^"]+)"', html).group(1)


def entrar(c, clave=CLAVE, usuario="mario"):
    return c.post("/panel/entrar", data={"csrf": csrf(c.get("/panel/entrar").text), "usuario": usuario, "clave": clave})


@pytest.fixture
def web(anonimo):
    assert entrar(anonimo).status_code == 303
    anonimo.token = csrf(anonimo.get("/panel/ajustes").text)
    anonimo.enviar = lambda ruta, **d: anonimo.post(ruta, data={"csrf": anonimo.token, **d})
    return anonimo
