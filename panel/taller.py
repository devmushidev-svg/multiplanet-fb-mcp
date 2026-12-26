"""La puerta del programa que arma los videos: HTTP simple, sin MCP ni IA.

    POST /agente/<código>/tomar             → la próxima tarea (JSON), o 204 si no hay
    GET  /agente/<código>/foto/<tarea>/<n>  → la foto de la publicación
    PUT  /agente/<código>/video/<tarea>     → el MP4 terminado
    POST /agente/<código>/fallar/<tarea>    → el motivo (texto)

Solo alcanza lo que hay en su tarea: ni otras fotos, ni textos, ni nada que apruebe.
"""

from __future__ import annotations

import re
import secrets
from collections.abc import Callable

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from .cola import Cola
from .datos import MAX_VIDEO, Conflicto, NoExiste

ROL = "video"


def atender(cola: Cola, camino: str) -> Callable:
    async def app(scope, receive, send) -> None:
        request = Request(scope, receive)
        try:
            r = await _responder(cola, request, camino)
        except (Conflicto, NoExiste) as e:
            r = PlainTextResponse(str(e), 409)
        await r(scope, receive, send)
    return app


async def _responder(cola: Cola, request: Request, camino: str) -> Response:
    if request.method == "POST" and camino == "tomar":
        t = cola.tomar(ROL)
        if not t:
            return Response(status_code=204)
        t["fotos"] = [f"foto/{t['tarea_id']}/{i}" for i in range(len(t["fotos"]))]
        return JSONResponse(t)
    m = re.fullmatch(r"foto/(\d{1,9})/(\d{1,2})", camino)
    if m and request.method == "GET":
        fotos = cola.fotos_de(ROL, int(m[1]))
        if int(m[2]) >= len(fotos):
            raise NoExiste("Esa foto no existe.")
        return FileResponse(cola.a.ruta_foto(fotos[int(m[2])]), media_type="image/jpeg")
    m = re.fullmatch(r"video/(\d{1,9})", camino)
    if m and request.method == "PUT":
        return await _recibir(cola, request, int(m[1]))
    m = re.fullmatch(r"fallar/(\d{1,9})", camino)
    if m and request.method == "POST":
        motivo = b""
        async for parte in request.stream():
            motivo += parte
            if len(motivo) > 2000:
                break
        cola.fallar(ROL, int(m[1]), motivo[:300].decode("utf-8", "replace") or "No dijo por qué.")
        return PlainTextResponse("Anotado.")
    return PlainTextResponse("No existe.", 404)


async def _recibir(cola: Cola, request: Request, tarea: int) -> Response:
    if not cola.comprobar(ROL, tarea):
        return PlainTextResponse("Ya estaba entregada.")
    # Se escribe por partes en el disco: un video no cabe en la memoria de este servidor.
    temporal, total = cola.a.videos / f".{secrets.token_hex(8)}.parte", 0
    try:
        with temporal.open("wb") as f:
            async for parte in request.stream():
                total += len(parte)
                if total > MAX_VIDEO:
                    return PlainTextResponse(f"El video pesa más de {MAX_VIDEO // 1024 ** 2} MB.", 413)
                f.write(parte)
        return PlainTextResponse(cola.entregar_video(ROL, tarea, cola.a.guardar_video(temporal)))
    finally:
        temporal.unlink(missing_ok=True)
