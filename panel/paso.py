"""Archivos de paso: una dirección pública, imposible de adivinar, que dura unos minutos.

Hace falta porque WhatsApp y Google Lens no reciben el archivo: van ellos a buscarlo a una dirección."""

from __future__ import annotations

import re
import secrets
import time
from pathlib import Path

from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response

CAMINO, DURA, MAX = "/whatsapp/paso/{nombre}", 15 * 60, 40
_OFFICE = "application/vnd.openxmlformats-officedocument."
TIPOS = {"jpg": "image/jpeg", "pdf": "application/pdf", "docx": _OFFICE + "wordprocessingml.document", "xlsx": _OFFICE + "spreadsheetml.sheet",
         "pptx": _OFFICE + "presentationml.presentation"}


class Paso:
    def __init__(self, carpeta: Path, enlace: str):
        self.carpeta, self.enlace = carpeta / "de-paso", enlace
        self.carpeta.mkdir(parents=True, exist_ok=True)

    def limpiar(self) -> None:
        for p in self.carpeta.iterdir():
            if p.stat().st_mtime < time.time() - DURA:
                p.unlink(missing_ok=True)

    def poner(self, datos: bytes, tipo: str) -> str:
        """Guarda el archivo y devuelve su dirección. `tipo`: uno de TIPOS."""
        if tipo not in TIPOS:
            raise ValueError(tipo)
        self.limpiar()
        for p in sorted(self.carpeta.iterdir(), key=lambda x: x.stat().st_mtime)[:-MAX or None] if len(list(self.carpeta.iterdir())) > MAX else ():
            p.unlink(missing_ok=True)
        nombre = f"{secrets.token_urlsafe(32)}.{tipo}"
        (self.carpeta / nombre).write_bytes(datos)
        return self.enlace + CAMINO.replace("{nombre}", nombre)

    async def dar(self, request: Request) -> Response:
        nombre = request.path_params["nombre"]
        archivo = self.carpeta / nombre
        if not re.fullmatch(r"[\w-]{43}\.(?:" + "|".join(TIPOS) + ")", nombre) or not archivo.is_file() or archivo.stat().st_mtime < time.time() - DURA:
            return PlainTextResponse("Ya no está.", 404)
        return FileResponse(archivo, media_type=TIPOS[nombre.rpartition(".")[2]], headers={"X-Content-Type-Options": "nosniff", "X-Robots-Tag": "noindex", "Cache-Control": "no-store"})
