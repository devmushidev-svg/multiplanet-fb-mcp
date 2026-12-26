"""Todo corre en modo simulado, con una carpeta temporal y claves inventadas."""

import io
import os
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
    return Almacen(tmp_path, ZoneInfo("America/Tegucigalpa"), True, reloj)


def foto(color="red", formato="PNG", **extra) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (60, 40), color).save(buf, formato, **extra)
    return buf.getvalue()
