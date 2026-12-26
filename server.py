"""
MCP de Facebook para Multiplanet.

Servidor MCP remoto (Streamable HTTP) que publica y programa posts en una
página de Facebook usando la Graph API oficial de Meta.

Flujo pensado:
  1. Subís las fotos desde el celular o la compu a la página /subir/<SECRETO>.
  2. Desde Claude: "mirá las imágenes nuevas y programame 5 posts diarios".
  3. Claude ve cada foto (ver_imagen), escribe el texto y llama programar_post.
  4. Meta publica a la hora indicada; el servidor no necesita estar despierto
     en ese momento.
"""

from __future__ import annotations

import asyncio
import hashlib
import html
import io
import json
import logging
import os
import re
import secrets
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal
from zoneinfo import ZoneInfo

import httpx
from mcp.server.fastmcp import FastMCP, Image
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import ToolAnnotations
from pydantic import Field
from pydantic.json_schema import SkipJsonSchema
from typing_extensions import NotRequired, TypedDict
from PIL import Image as PILImage
from PIL import ImageOps
from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse, RedirectResponse

logging.getLogger("httpx").setLevel(logging.WARNING)  # no escribir el token en los logs

# ---------------------------------------------------------------------------
# Configuración (todo por variables de entorno)
# ---------------------------------------------------------------------------

PAGE_ID = os.environ.get("FB_PAGE_ID", "")
PAGE_TOKEN = os.environ.get("FB_PAGE_TOKEN", "")
# Páginas disponibles. "tocoa" es la principal; "floristeria" se activa al definir sus variables.
PAGINAS: dict[str, tuple[str, str]] = {"tocoa": (PAGE_ID, PAGE_TOKEN)}
if os.environ.get("FB_PAGE_ID_FLORISTERIA") and os.environ.get("FB_PAGE_TOKEN_FLORISTERIA"):
    PAGINAS["floristeria"] = (os.environ["FB_PAGE_ID_FLORISTERIA"], os.environ["FB_PAGE_TOKEN_FLORISTERIA"])
NOMBRES_PAGINA = {"tocoa": "Multiplanet Tocoa", "floristeria": "Multiplanet Floristería"}
Pagina = Literal["tocoa", "floristeria"]
TOKENS = [t for _, t in PAGINAS.values() if t]
GRAPH_VERSION = os.environ.get("FB_GRAPH_VERSION", "v25.0")
GRAPH_URL = os.environ.get("FB_GRAPH_URL", "https://graph.facebook.com")
GRAPH_VIDEO_URL = os.environ.get("FB_GRAPH_VIDEO_URL", "https://graph-video.facebook.com")
TZ = ZoneInfo(os.environ.get("ZONA_HORARIA", "America/Tegucigalpa"))
SECRET = os.environ.get("MCP_SECRET", "")
DATA_DIR = Path(os.environ.get("DATA_DIR", "./data"))
PUBLIC_HOST = os.environ.get("PUBLIC_HOST", "")  # ej. tu-dominio.cloudapp.azure.com
DRY_RUN = os.environ.get("FB_DRY_RUN", "0") == "1"  # no llama a Meta, solo simula
PORT = int(os.environ.get("PORT", "8000"))

# Límites de Meta para scheduled_publish_time
MIN_ANTICIPACION = timedelta(minutes=10)
MAX_ANTICIPACION = timedelta(days=int(os.environ.get("MAX_DIAS_PROGRAMAR", "30")))

BANDEJA = DATA_DIR / "bandeja"      # fotos esperando ser usadas
USADAS = DATA_DIR / "usadas"        # fotos ya programadas/publicadas
REGISTRO = DATA_DIR / "registro.jsonl"
EXTENSIONES_IMAGEN = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}
EXTENSIONES_VIDEO = {".mp4", ".mov", ".m4v", ".webm", ".avi", ".mkv"}
EXTENSIONES = EXTENSIONES_IMAGEN | EXTENSIONES_VIDEO
MAX_BYTES_META = 4 * 1024 * 1024    # comprimimos por encima de esto
# Subida simple (no reanudable) a Meta: hasta 1 GB y 20 minutos de duración.
MAX_BYTES_VIDEO = int(os.environ.get("MAX_MB_VIDEO", "1024")) * 1024 * 1024

for d in (BANDEJA, USADAS):
    d.mkdir(parents=True, exist_ok=True)

if len(SECRET) < 24:
    raise SystemExit(
        "MCP_SECRET falta o es muy corto (mínimo 24 caracteres). "
        f"Generá uno con: python -c \"import secrets;print(secrets.token_urlsafe(32))\"\n"
        f"Ejemplo: {secrets.token_urlsafe(32)}"
    )
if not DRY_RUN and (not PAGE_ID or not PAGE_TOKEN):
    raise SystemExit("Faltan FB_PAGE_ID y/o FB_PAGE_TOKEN (o activá FB_DRY_RUN=1 para probar).")

if PUBLIC_HOST:
    seguridad = TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts=[PUBLIC_HOST, f"{PUBLIC_HOST}:*", "localhost:*", "127.0.0.1:*"],
        allowed_origins=[f"https://{PUBLIC_HOST}", "https://claude.ai", "https://claude.com"],
    )
else:
    seguridad = TransportSecuritySettings(enable_dns_rebinding_protection=False)

mcp = FastMCP(
    name="facebook-multiplanet",
    instructions=(
        "Publica y programa posts en las páginas de Facebook de Multiplanet: 'tocoa' (Multiplanet "
        "Tocoa, la principal y la que se usa por defecto) y 'floristeria' (Multiplanet Floristería). "
        "Usá pagina='floristeria' cuando el usuario diga floristería, florería, flores o similar, o "
        "cuando el contenido sea claramente floral (ramos, arreglos, flores, insumos de floristería); "
        "si la elegiste por el contenido, decíselo al usuario. En cualquier otro caso usá 'tocoa'. "
        "Publicá, programá o borrá SOLO cuando el usuario lo pida de forma explícita (ej. 'publicalo', "
        "'subilo a Facebook'); generar o mostrar una imagen no es permiso para publicarla. "
        "Las fotos y videos se suben a la bandeja desde la página web del servidor; usá listar_imagenes "
        "y ver_imagen para conocerlas antes de escribir el texto. Para imágenes adjuntas en el chat usá "
        "programar_post_con_imagenes o verificar_imagenes_chat y pasá el archivo adjunto mismo en "
        "'imagenes'. Para un video adjunto en el chat usá publicar_video_chat (o verificar_video_chat) "
        "y para un video de la bandeja publicar_video; un post de video lleva un solo video y no se "
        "mezcla con fotos. Para estadísticas de Reels usá reels_recientes, estadisticas_reel y "
        "resumen_reels (solo lectura). Nunca escribas rutas /mnt/data ni sandbox:. Las fechas se interpretan en hora "
        "de Honduras si no traen zona horaria. Meta solo permite programar entre 10 minutos y 30 "
        "días adelante. Antes de programar una tanda, mostrale al usuario los textos y horarios."
    ),
    host=os.environ.get("HOST", "0.0.0.0"),
    port=PORT,
    streamable_http_path=f"/mcp/{SECRET}",
    stateless_http=True,
    json_response=True,
    transport_security=seguridad,
)

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------


class ErrorFacebook(Exception):
    pass


class SinRespuestaFacebook(ErrorFacebook):
    """La solicitud salió pero Meta no confirmó: puede que se haya hecho igual."""


def _nombre_seguro(nombre: str) -> str:
    base = Path(nombre).name
    base = re.sub(r"[^A-Za-z0-9._-]+", "_", base).strip("._") or "imagen"
    return base[:120]


def _ruta_bandeja(nombre: str) -> Path:
    ruta = (BANDEJA / _nombre_seguro(nombre)).resolve()
    if ruta.parent != BANDEJA.resolve() or not ruta.is_file():
        raise ValueError(f"No existe '{nombre}' en la bandeja. Usá listar_imagenes para ver los nombres.")
    return ruta


def _parse_fecha(fecha: str) -> datetime:
    """Acepta '2026-11-20 09:00', '2026-11-20T09:00', con o sin zona horaria."""
    try:
        dt = datetime.fromisoformat(fecha.strip().replace("Z", "+00:00"))
    except ValueError as e:
        raise ValueError(f"Fecha inválida '{fecha}'. Usá el formato AAAA-MM-DD HH:MM.") from e
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt


def _validar_programacion(dt: datetime) -> int:
    ahora = datetime.now(TZ)
    if dt - ahora < MIN_ANTICIPACION:
        raise ValueError(
            f"{dt:%Y-%m-%d %H:%M} está a menos de 10 minutos (o ya pasó). Meta exige al menos 10 min."
        )
    if dt - ahora > MAX_ANTICIPACION:
        raise ValueError(
            f"{dt:%Y-%m-%d %H:%M} está a más de {MAX_ANTICIPACION.days} días. Meta no deja programar tan lejos."
        )
    return int(dt.timestamp())


def _fmt_ts(ts: int | float | str | None) -> str:
    if ts in (None, ""):
        return "—"
    return datetime.fromtimestamp(int(float(ts)), TZ).strftime("%Y-%m-%d %H:%M")


def _preparar_imagen(ruta: Path) -> tuple[bytes, str]:
    """Devuelve bytes listos para Meta: corrige rotación EXIF y comprime si pesa mucho."""
    if ruta.suffix.lower() in {".jpg", ".jpeg", ".png"} and ruta.stat().st_size <= MAX_BYTES_META:
        mime = "image/png" if ruta.suffix.lower() == ".png" else "image/jpeg"
        return ruta.read_bytes(), mime
    with PILImage.open(ruta) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((2048, 2048))
        calidad = 90
        while True:
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=calidad, optimize=True)
            if buf.tell() <= MAX_BYTES_META or calidad <= 50:
                return buf.getvalue(), "image/jpeg"
            calidad -= 10


def _registrar(evento: dict) -> None:
    evento["cuando"] = datetime.now(TZ).isoformat(timespec="seconds")
    with REGISTRO.open("a", encoding="utf-8") as f:
        f.write(json.dumps(evento, ensure_ascii=False) + "\n")


async def _graph(metodo: str, ruta: str, data: dict | None = None, files: dict | None = None,
                 params: dict | None = None, token: str | None = None,
                 base: str = GRAPH_URL, timeout: float = 90) -> dict:
    """Llama a la Graph API y convierte los errores de Meta en mensajes claros."""
    if DRY_RUN:
        falso = f"{ruta.split('/')[0] or '000'}_{int(time.time() * 1000)}"
        return {"id": falso, "dry_run": True, "data": []}
    url = f"{base}/{GRAPH_VERSION}/{ruta.lstrip('/')}"
    params = {**(params or {}), "access_token": token or PAGE_TOKEN}
    try:
        async with httpx.AsyncClient(timeout=timeout) as cliente:
            r = await cliente.request(metodo, url, params=params, data=data, files=files)
    except (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout):  # nunca llegó a Meta
        raise ErrorFacebook("No pude completar la solicitud a Meta.") from None
    except httpx.HTTPError:
        raise SinRespuestaFacebook("No pude completar la solicitud a Meta.") from None
    try:
        cuerpo = r.json()
    except ValueError:
        cuerpo = {"raw": r.text[:500]}
    if r.status_code >= 400 or "error" in cuerpo:
        err = cuerpo.get("error", {})
        msg = err.get("error_user_msg") or err.get("message") or str(cuerpo)[:300]
        msg = str(msg)
        for t in TOKENS:
            msg = msg.replace(t, "[oculto]")
        codigo = err.get("code")
        pista = ""
        if codigo == 190:
            pista = " → El token venció o es inválido: generá uno nuevo con obtener_token.py."
        elif codigo in (10, 200):
            pista = (" → Falta un permiso (pages_manage_posts para publicar, read_insights para "
                     "estadísticas) o no sos admin de la página.")
        elif codigo in (4, 17, 32, 613):
            pista = " → Límite de llamadas de Meta; esperá unos minutos."
        clase = SinRespuestaFacebook if r.status_code >= 500 else ErrorFacebook
        raise clase(f"Meta respondió error {codigo}: {msg}{pista}")
    return cuerpo


def _pagina(pagina: str | None) -> tuple[str, str, str]:
    """Devuelve (id, token, nombre visible) de la página pedida. Por defecto, Tocoa."""
    clave = (pagina or "tocoa").strip().lower()
    if clave not in NOMBRES_PAGINA:
        raise ValueError("Página desconocida: usá 'tocoa' o 'floristeria'.")
    if clave not in PAGINAS:
        if DRY_RUN:
            return ("480683145137621", "", NOMBRES_PAGINA[clave])
        raise ValueError(f"{NOMBRES_PAGINA[clave]} todavía no está conectada en el servidor "
                         "(faltan FB_PAGE_ID_FLORISTERIA y FB_PAGE_TOKEN_FLORISTERIA).")
    pid, token = PAGINAS[clave]
    return pid, token, NOMBRES_PAGINA[clave]


def _pagina_de_post(post_id: str, pagina: str | None) -> tuple[str, str]:
    """Deduce la página por el prefijo del ID del post ('<idpagina>_<idpost>')."""
    prefijo = post_id.split("_", 1)[0]
    for clave, (pid, _) in PAGINAS.items():
        if pid and pid == prefijo:
            _, token, nombre = _pagina(clave)
            return token, nombre
    _, token, nombre = _pagina(pagina)
    return token, nombre


async def _subir_fotos(nombres: list[str], page_id: str, token: str) -> list[str]:
    """Sube fotos como no publicadas/temporales y devuelve sus IDs para adjuntar al post."""
    return [await _subir_foto(_ruta_bandeja(nombre), page_id, token) for nombre in nombres]


async def _subir_foto(ruta: Path, page_id: str, token: str) -> str:
    datos, mime = _preparar_imagen(ruta)
    res = await _graph(
        "POST", f"{page_id}/photos",
        data={"published": "false", "temporary": "true"},
        files={"source": (ruta.name, datos, mime)},
        token=token,
    )
    return res["id"]


def _mover_a_usadas(nombres: list[str]) -> None:
    destino = USADAS / datetime.now(TZ).strftime("%Y-%m-%d")
    destino.mkdir(parents=True, exist_ok=True)
    for nombre in nombres:
        try:
            ruta = _ruta_bandeja(nombre)
            shutil.move(str(ruta), destino / ruta.name)
        except (ValueError, OSError):
            pass


async def _crear_post(texto: str, imagenes: list[str], link: str | None,
                      programado_ts: int | None, pagina: str | None = None) -> dict:
    page_id, token, nombre = _pagina(pagina)
    if not texto.strip() and not imagenes and not link:
        raise ValueError("El post necesita al menos texto, una imagen o un link.")
    if imagenes and link:
        raise ValueError("Facebook no combina fotos y vista previa de link en el mismo post: elegí uno.")
    if len(imagenes) > 10:
        raise ValueError("Máximo 10 imágenes por post.")
    for n in imagenes:  # validar antes de subir nada
        if _ruta_bandeja(n).suffix.lower() in EXTENSIONES_VIDEO:
            raise ValueError(f"'{n}' es un video: publicalo con publicar_video (un video por post).")

    data: dict[str, str] = {}
    if texto.strip():
        data["message"] = texto
    if link:
        data["link"] = link
    if imagenes:
        for i, fbid in enumerate(await _subir_fotos(imagenes, page_id, token)):
            data[f"attached_media[{i}]"] = json.dumps({"media_fbid": fbid})
    if programado_ts is not None:
        data["published"] = "false"
        data["scheduled_publish_time"] = str(programado_ts)

    res = await _graph("POST", f"{page_id}/feed", data=data, token=token)
    res["pagina"] = nombre
    _mover_a_usadas(imagenes)
    _registrar({"accion": "programado" if programado_ts else "publicado", "post_id": res.get("id"),
                "pagina": nombre,
                "hora": _fmt_ts(programado_ts) if programado_ts else "ahora",
                "imagenes": imagenes, "texto": texto[:200]})
    return res


def _tipo_video(ruta: Path) -> str | None:
    """Reconoce el contenedor por sus primeros bytes (no por la extensión). None si no es video."""
    with ruta.open("rb") as f:
        cabecera = f.read(16)
    if cabecera[4:8] == b"ftyp":
        return ".mov" if cabecera[8:12] == b"qt  " else ".mp4"
    if cabecera[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    if cabecera[:4] == b"RIFF" and cabecera[8:12] == b"AVI ":
        return ".avi"
    return None


async def _crear_video(texto: str, nombre: str, titulo: str | None,
                       programado_ts: int | None, pagina: str | None = None) -> dict:
    """Sube un video de la bandeja a la página como post de video (publicado o programado)."""
    page_id, token, nombre_pagina = _pagina(pagina)
    ruta = _ruta_bandeja(nombre)
    if ruta.suffix.lower() not in EXTENSIONES_VIDEO or _tipo_video(ruta) is None:
        raise ValueError(f"'{nombre}' no es un video válido (MP4, MOV, WEBM o AVI).")
    tamano = ruta.stat().st_size
    if tamano > MAX_BYTES_VIDEO:
        raise ValueError(f"El video pesa {tamano // (1024 * 1024)} MB; el máximo es "
                         f"{MAX_BYTES_VIDEO // (1024 * 1024)} MB.")

    data: dict[str, str] = {}
    if texto.strip():
        data["description"] = texto
    if titulo and titulo.strip():
        data["title"] = titulo.strip()
    if programado_ts is not None:
        data["published"] = "false"
        data["scheduled_publish_time"] = str(programado_ts)

    mime = {".mov": "video/quicktime", ".webm": "video/webm", ".avi": "video/x-msvideo",
            ".mkv": "video/x-matroska"}.get(ruta.suffix.lower(), "video/mp4")
    with ruta.open("rb") as archivo:  # httpx lo envía por partes, sin cargarlo entero en memoria
        res = await _graph("POST", f"{page_id}/videos", data=data,
                           files={"source": (ruta.name, archivo, mime)},
                           token=token, base=GRAPH_VIDEO_URL, timeout=900)
    res["pagina"] = nombre_pagina
    _mover_a_usadas([nombre])
    _registrar({"accion": "video programado" if programado_ts else "video publicado",
                "video_id": res.get("id"), "pagina": nombre_pagina,
                "hora": _fmt_ts(programado_ts) if programado_ts else "ahora",
                "video": nombre, "bytes": tamano, "texto": texto[:200]})
    return res


# ---------------------------------------------------------------------------
# Herramientas MCP
# ---------------------------------------------------------------------------



class ArchivoChat(TypedDict):
    download_url: str
    file_id: str
    mime_type: NotRequired[str]
    file_name: NotRequired[str]


ArchivosChat = Annotated[list[ArchivoChat], Field(min_length=1, max_length=10)]
META_ARCHIVOS_CHAT = {"openai/fileParams": ["imagenes"]}
ERROR_ARCHIVO_CHAT = (
    "ChatGPT no entregó un enlace de descarga para la imagen. "
    "Adjuntala de nuevo desde ChatGPT web o usá la página /subir."
)
ERROR_VIDEO_CHAT = (
    "ChatGPT no entregó un enlace de descarga para el video. "
    "Adjuntalo de nuevo desde ChatGPT web o subilo en la página /subir."
)
FORMATOS_CHAT = {
    "JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp",
    "GIF": ".gif", "BMP": ".bmp",
}
MAX_BYTES_CHAT = 25 * 1024 * 1024
MAX_PIXELES_CHAT = 12_000_000


HOSTS_ARCHIVOS_CHAT = ("oaiusercontent.com", "openai.com", "chatgpt.com")


# ChatGPT entrega los adjuntos con un enlace SAS al almacenamiento de OpenAI en Azure,
# por ejemplo https://oaisdmntprcentralus.blob.core.windows.net/files/... (visto en producción).
# Solo se aceptan cuentas de almacenamiento que empiezan con "oai", no cualquier blob de Azure.
_BLOB_OPENAI = re.compile(r"^oai[a-z0-9]{1,21}\.blob\.core\.windows\.net$")


def _host_permitido(host: str) -> bool:
    return (any(host == h or host.endswith("." + h) for h in HOSTS_ARCHIVOS_CHAT)
            or bool(_BLOB_OPENAI.match(host)))


def _url_archivo_chat(archivo: ArchivoChat, tipo: str = "image") -> httpx.URL:
    if not archivo["download_url"].strip() or not archivo["file_id"].strip():
        raise ValueError(ERROR_ARCHIVO_CHAT if tipo == "image" else ERROR_VIDEO_CHAT)
    crudo = archivo["download_url"].strip()
    if crudo.startswith(("/mnt/", "sandbox:", "file:")):
        raise ValueError(
            "ChatGPT mandó la ruta interna del archivo (/mnt/data), no un enlace descargable. "
            "Pasa con imágenes generadas por ChatGPT y en la app del celular: descargá la imagen, "
            "adjuntala en el chat desde ChatGPT web y pedí publicar de nuevo."
        )
    mime = archivo.get("mime_type", "").split(";", 1)[0].strip().lower()
    if mime and not mime.startswith(f"{tipo}/") and mime != "application/octet-stream":
        raise ValueError("Adjuntá un archivo de imagen." if tipo == "image" else "Adjuntá un archivo de video.")
    try:
        url = httpx.URL(archivo["download_url"])
    except (httpx.InvalidURL, ValueError):
        raise ValueError("El enlace de descarga del archivo es inválido.") from None
    host = url.host.lower()
    if (
        url.scheme != "https" or url.port not in (None, 443) or url.userinfo
        or not _host_permitido(host)
    ):
        raise ValueError(
            "El enlace debe ser HTTPS y del almacenamiento de archivos de OpenAI. "
            "Si ChatGPT no entrega un enlace compatible, usá la página /subir."
        )
    return url


async def _descargar_archivo_chat(cliente: httpx.AsyncClient, url: httpx.URL, ruta: Path,
                                  max_bytes: int = MAX_BYTES_CHAT, segundos: float = 45,
                                  que: str = "imagen") -> int:
    demasiado = f"Cada {que} puede pesar hasta {max_bytes // (1024 * 1024)} MiB."
    try:
        async with asyncio.timeout(segundos):
            async with cliente.stream("GET", url, headers={"Accept-Encoding": "identity"}) as r:
                r.raise_for_status()
                if r.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise ValueError("El servidor envió una codificación de descarga incompatible.")
                longitud = r.headers.get("Content-Length", "")
                if longitud.isascii() and longitud.isdecimal() and int(longitud) > max_bytes:
                    raise ValueError(demasiado)
                total = 0
                with ruta.open("wb") as salida:
                    async for bloque in r.aiter_raw(256 * 1024):
                        total += len(bloque)
                        if total > max_bytes:
                            raise ValueError(demasiado)
                        salida.write(bloque)
                return total
    except (httpx.HTTPError, httpx.InvalidURL, TimeoutError):
        raise ValueError(
            f"No pude descargar el archivo ({que}). Volvé a adjuntarlo desde ChatGPT web "
            "para obtener un enlace nuevo o usá la página /subir."
        ) from None


def _inspeccionar_archivo_chat(ruta: Path) -> tuple[str, int, int]:
    try:
        with PILImage.open(ruta, formats=list(FORMATOS_CHAT)) as im:
            ancho, alto = im.size
            if ancho * alto > MAX_PIXELES_CHAT:
                raise ValueError("Cada imagen puede tener hasta 12 megapíxeles.")
            extension = FORMATOS_CHAT[im.format]
            im.load()
    except (OSError, SyntaxError, PILImage.DecompressionBombError):
        raise ValueError("El archivo debe ser una imagen válida JPEG, PNG, WEBP, GIF o BMP.") from None
    return extension, ancho, alto


_log = logging.getLogger("fbmcp")


def _describir_entrada(valor) -> str:
    """Resumen seguro de lo que mandó ChatGPT: sin query string (puede llevar firma)."""
    def url_corta(u) -> str:
        return str(u).split("?", 1)[0][:80]
    if isinstance(valor, str):
        return f"str:{url_corta(valor)!r}"
    if isinstance(valor, dict):
        return "obj{" + ", ".join(
            f"{k}={url_corta(v)!r}" if k == "download_url" else f"{k}={str(v)[:40]!r}"
            for k, v in valor.items()
        ) + "}"
    if isinstance(valor, list):
        return "[" + "; ".join(_describir_entrada(v) for v in valor) + "]"
    return type(valor).__name__


async def _recibir_archivos_chat(
    imagenes: ArchivosChat | str | list[ArchivoChat | str], temporal: Path,
) -> list[tuple[Path, int, int, int]]:
    _log.warning("archivos del chat recibidos: %s", _describir_entrada(imagenes))
    if isinstance(imagenes, str) or any(isinstance(archivo, str) for archivo in imagenes):
        raise ValueError(ERROR_ARCHIVO_CHAT)

    urls = [_url_archivo_chat(archivo) for archivo in imagenes]
    recibidas = []
    async with httpx.AsyncClient(timeout=15, follow_redirects=False, trust_env=False) as cliente:
        for indice, (archivo, url) in enumerate(zip(imagenes, urls), 1):
            parcial = temporal / f"{indice}.descarga"
            total = await _descargar_archivo_chat(cliente, url, parcial)
            extension, ancho, alto = _inspeccionar_archivo_chat(parcial)
            original = _nombre_seguro(archivo.get("file_name") or "imagen")
            base = Path(original).stem[:80]
            ruta = temporal / _nombre_seguro(f"{base}-{secrets.token_hex(12)}{extension}")
            parcial.rename(ruta)
            recibidas.append((ruta, total, ancho, alto))
    return recibidas


# Esta segunda variante acepta los marcadores de clientes antiguos en ejecución.
# El descriptor anuncia el arreglo de objetos exigido por el escáner de ChatGPT.
ArchivosChatConMarcador = Annotated[list[ArchivoChat | str], Field(min_length=1, max_length=10)]
EntradaArchivosChat = ArchivosChat | SkipJsonSchema[str | ArchivosChatConMarcador]
_archivos_chat_en_curso = asyncio.Lock()


def _resultado(res: dict, dt: datetime | None) -> str:
    extra = " (simulado)" if res.get("dry_run") else ""
    donde = f" en {res.get('pagina', NOMBRES_PAGINA['tocoa'])}"
    if dt is None:
        return f"Publicado{extra}{donde}. ID: {res.get('id')}"
    return (f"Programado{extra}{donde} para {dt.astimezone(TZ):%Y-%m-%d %H:%M} (hora Honduras). "
            f"ID: {res.get('id')}")


@mcp.tool(
    meta=META_ARCHIVOS_CHAT,
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
)
async def verificar_imagenes_chat(imagenes: EntradaArchivosChat) -> str:
    """Comprueba que llegaron las imágenes del chat, su formato, tamaño y dimensiones.
    Usa archivos temporales. No sube fotos a Facebook ni guarda imágenes en la bandeja.
    """
    async with _archivos_chat_en_curso:
        with TemporaryDirectory(prefix="fbmcp-chat-") as carpeta:
            recibidas = await _recibir_archivos_chat(imagenes, Path(carpeta))
            filas = [
                f"- Imagen {i}: {ruta.suffix[1:].upper()}, {ancho}×{alto}, {total:,} bytes"
                for i, (ruta, total, ancho, alto) in enumerate(recibidas, 1)
            ]
    return "\n".join([f"Verifiqué {len(filas)} imagen(es). Sin cambios en Facebook.", *filas])


@mcp.tool(
    meta=META_ARCHIVOS_CHAT,
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True,
    ),
)
async def programar_post_con_imagenes(
    texto: str, imagenes: EntradaArchivosChat, fecha: str | None = None, pagina: Pagina = "tocoa",
) -> str:
    """Publica o programa un post con entre 1 y 10 imágenes adjuntas del chat.
    Usala SOLO cuando el usuario pida publicar o programar de forma explícita.
    pagina: 'tocoa' (por defecto) o 'floristeria' (si lo pide o el contenido es floral).
    Si omitís fecha, publica de inmediato. Sin zona horaria se usa la de Honduras.
    Para comprobar las imágenes sin publicar, usá verificar_imagenes_chat.
    """
    dt = _parse_fecha(fecha) if fecha is not None else None
    ts = _validar_programacion(dt) if dt is not None else None
    _pagina(pagina)  # falla antes de descargar si la página no está conectada
    async with _archivos_chat_en_curso:
        with TemporaryDirectory(prefix=".chat-", dir=DATA_DIR) as carpeta:
            recibidas = await _recibir_archivos_chat(imagenes, Path(carpeta))
            if dt is not None:
                ts = _validar_programacion(dt)
            nombres = []
            try:
                for ruta, _, _, _ in recibidas:
                    ruta.rename(BANDEJA / ruta.name)
                    nombres.append(ruta.name)
            except OSError:
                for nombre in nombres:
                    (BANDEJA / nombre).unlink(missing_ok=True)
                raise
        res = await _crear_post(texto, nombres, None, ts, pagina)
    return _resultado(res, dt)


EntradaArchivoChat = ArchivoChat | SkipJsonSchema[str]


@mcp.tool(
    meta={"openai/fileParams": ["imagen"]},
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
)
async def verificar_imagen_chat(imagen: EntradaArchivoChat) -> str:
    """Comprueba UNA imagen adjunta en el chat (formato, tamaño, dimensiones). No publica nada.
    Pasá el archivo adjunto mismo en 'imagen'; nunca rutas /mnt/data ni sandbox:.
    """
    return await verificar_imagenes_chat([imagen])


@mcp.tool(
    meta={"openai/fileParams": ["imagen"]},
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True,
    ),
)
async def publicar_imagen_chat(texto: str, imagen: EntradaArchivoChat, fecha: str | None = None,
                               pagina: Pagina = "tocoa") -> str:
    """Publica o programa un post con UNA imagen adjunta en el chat. Usala SOLO si el usuario pide
    publicar de forma explícita. Sin fecha publica ya; con fecha ('AAAA-MM-DD HH:MM', hora de
    Honduras) programa. pagina: 'tocoa' (por defecto) o 'floristeria' (si lo pide o es floral).
    Pasá el archivo adjunto mismo en 'imagen'; nunca rutas /mnt/data ni sandbox:.
    """
    return await programar_post_con_imagenes(texto, [imagen], fecha, pagina)


# ChatGPT solo convierte un adjunto en {download_url, file_id} si el esquema anunciado coincide
# EXACTAMENTE con la plantilla del Apps SDK (objeto con additionalProperties: false, sin campos
# extra). El esquema que genera pydantic agrega títulos y no pone additionalProperties, así que
# se reemplaza el esquema anunciado; la validación real sigue usando los tipos de arriba.
_OPENAI_FILE = {
    "type": "object",
    "properties": {
        "download_url": {"type": "string"},
        "file_id": {"type": "string"},
        "mime_type": {"type": "string"},
        "file_name": {"type": "string"},
    },
    "required": ["download_url", "file_id"],
    "additionalProperties": False,
}
_IMAGENES = {
    "type": "array",
    "items": {"$ref": "#/$defs/OpenAIFile"},
    "minItems": 1,
    "maxItems": 10,
    "description": "Las imágenes adjuntas en el chat (el archivo mismo). Nunca escribas rutas /mnt/data ni sandbox:.",
}
_PAGINA = {
    "type": "string",
    "enum": ["tocoa", "floristeria"],
    "description": "Opcional. 'floristeria' si el usuario lo pide (floristería, florería, flores) o el "
                   "contenido es floral (ramos, arreglos, insumos); si se omite, Multiplanet Tocoa.",
}


def _anunciar_esquema(nombre: str, propiedades: dict, requeridos: list[str], servidor: FastMCP | None = None) -> None:
    (servidor or mcp)._tool_manager._tools[nombre].parameters = {
        "type": "object",
        "properties": propiedades,
        "required": requeridos,
        "additionalProperties": False,
        "$defs": {"OpenAIFile": _OPENAI_FILE},
    }


_anunciar_esquema("verificar_imagenes_chat", {"imagenes": _IMAGENES}, ["imagenes"])
_anunciar_esquema(
    "programar_post_con_imagenes",
    {
        "texto": {"type": "string", "description": "Texto completo del post."},
        "imagenes": _IMAGENES,
        "fecha": {
            "type": "string",
            "description": "Opcional. 'AAAA-MM-DD HH:MM' en hora de Honduras. Si se omite, publica ya.",
        },
        "pagina": _PAGINA,
    },
    ["texto", "imagenes"],
)
_IMAGEN = {"$ref": "#/$defs/OpenAIFile"}  # idéntico al ejemplo de la documentación del Apps SDK
_anunciar_esquema("verificar_imagen_chat", {"imagen": _IMAGEN}, ["imagen"])
_anunciar_esquema(
    "publicar_imagen_chat",
    {
        "texto": {"type": "string", "description": "Texto completo del post."},
        "imagen": _IMAGEN,
        "fecha": {
            "type": "string",
            "description": "Opcional. 'AAAA-MM-DD HH:MM' en hora de Honduras. Si se omite, publica ya.",
        },
        "pagina": _PAGINA,
    },
    ["texto", "imagen"],
)


# ---------------------------------------------------------------------------
# Videos
# ---------------------------------------------------------------------------

# ChatGPT acepta adjuntos de hasta 512 MB; el servidor deja configurar un tope menor.
MAX_BYTES_VIDEO_CHAT = min(MAX_BYTES_VIDEO, 512 * 1024 * 1024)


def _resultado_video(res: dict, dt: datetime | None) -> str:
    extra = " (simulado)" if res.get("dry_run") else ""
    donde = f" en {res.get('pagina', NOMBRES_PAGINA['tocoa'])}"
    cuando = ("publicado" if dt is None
              else f"programado para {dt.astimezone(TZ):%Y-%m-%d %H:%M} (hora Honduras)")
    return (f"Video {cuando}{extra}{donde}. ID del video: {res.get('id')}. "
            "Facebook tarda unos minutos en procesarlo antes de que se vea.")


async def _recibir_video_chat(video: ArchivoChat | str, temporal: Path) -> tuple[Path, int]:
    _log.warning("video del chat recibido: %s", _describir_entrada(video))
    if isinstance(video, str):
        raise ValueError(ERROR_VIDEO_CHAT)
    url = _url_archivo_chat(video, "video")
    parcial = temporal / "video.descarga"
    async with httpx.AsyncClient(timeout=30, follow_redirects=False, trust_env=False) as cliente:
        total = await _descargar_archivo_chat(cliente, url, parcial, MAX_BYTES_VIDEO_CHAT, 900, "video")
    extension = _tipo_video(parcial)
    if extension is None:
        raise ValueError("El archivo no es un video compatible (MP4, MOV, WEBM o AVI).")
    base = Path(_nombre_seguro(video.get("file_name") or "video")).stem[:80]
    ruta = temporal / _nombre_seguro(f"{base}-{secrets.token_hex(12)}{extension}")
    parcial.rename(ruta)
    return ruta, total


@mcp.tool(
    meta={"openai/fileParams": ["video"]},
    annotations=ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True),
)
async def verificar_video_chat(video: EntradaArchivoChat) -> str:
    """Comprueba UN video adjunto en el chat (formato y tamaño). No publica nada.
    Pasá el archivo adjunto mismo en 'video'; nunca rutas /mnt/data ni sandbox:.
    """
    async with _archivos_chat_en_curso:
        with TemporaryDirectory(prefix=".chat-", dir=DATA_DIR) as carpeta:
            ruta, total = await _recibir_video_chat(video, Path(carpeta))
    return (f"Video recibido: {ruta.suffix[1:].upper()}, {total / (1024 * 1024):.1f} MB. "
            "Sin cambios en Facebook.")


@mcp.tool(
    meta={"openai/fileParams": ["video"]},
    annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True,
    ),
)
async def publicar_video_chat(texto: str, video: EntradaArchivoChat, fecha: str | None = None,
                              titulo: str | None = None, pagina: Pagina = "tocoa") -> str:
    """Publica o programa un post con UN video adjunto en el chat. Usala SOLO si el usuario pide
    publicar de forma explícita. Sin fecha publica ya; con fecha ('AAAA-MM-DD HH:MM', hora de
    Honduras) programa. titulo es opcional. pagina: 'tocoa' (por defecto) o 'floristeria'.
    Pasá el archivo adjunto mismo en 'video'; nunca rutas /mnt/data ni sandbox:.
    """
    dt = _parse_fecha(fecha) if fecha is not None else None
    ts = _validar_programacion(dt) if dt is not None else None
    _pagina(pagina)  # falla antes de descargar si la página no está conectada
    async with _archivos_chat_en_curso:
        with TemporaryDirectory(prefix=".chat-", dir=DATA_DIR) as carpeta:
            ruta, _ = await _recibir_video_chat(video, Path(carpeta))
            if dt is not None:
                ts = _validar_programacion(dt)  # la descarga pudo tardar
            ruta.rename(BANDEJA / ruta.name)
        try:
            res = await _crear_video(texto, ruta.name, titulo, ts, pagina)
        except Exception:
            (BANDEJA / ruta.name).unlink(missing_ok=True)
            raise
    return _resultado_video(res, dt)


@mcp.tool()
async def publicar_video(texto: str, video: str, fecha: str | None = None,
                         titulo: str | None = None, pagina: Pagina = "tocoa") -> str:
    """Publica o programa un post con UN video de la bandeja. Usala SOLO si el usuario pide
    publicar o programar de forma explícita.

    Args:
        texto: Texto del post (descripción del video).
        video: Nombre del video en la bandeja (ver listar_imagenes).
        fecha: Opcional. 'AAAA-MM-DD HH:MM' en hora de Honduras, entre 10 minutos y 30 días
               adelante. Si se omite, publica ya.
        titulo: Título del video. Opcional.
        pagina: 'tocoa' (por defecto) o 'floristeria' (si lo pide o el contenido es floral).
    """
    dt = _parse_fecha(fecha) if fecha is not None else None
    ts = _validar_programacion(dt) if dt is not None else None
    res = await _crear_video(texto, video, titulo, ts, pagina)
    return _resultado_video(res, dt)


_VIDEO = {
    "$ref": "#/$defs/OpenAIFile",
    "description": "El video adjunto en el chat (el archivo mismo). Nunca escribas rutas /mnt/data ni sandbox:.",
}
_anunciar_esquema("verificar_video_chat", {"video": _VIDEO}, ["video"])
_anunciar_esquema(
    "publicar_video_chat",
    {
        "texto": {"type": "string", "description": "Texto completo del post (descripción del video)."},
        "video": _VIDEO,
        "fecha": {
            "type": "string",
            "description": "Opcional. 'AAAA-MM-DD HH:MM' en hora de Honduras. Si se omite, publica ya.",
        },
        "titulo": {"type": "string", "description": "Opcional. Título del video."},
        "pagina": _PAGINA,
    },
    ["texto", "video"],
)



@mcp.tool()
async def info_pagina(pagina: Pagina = "tocoa") -> str:
    """Muestra nombre, seguidores y enlace de una página ('tocoa' o 'floristeria'). Útil para verificar el token."""
    page_id, token, _ = _pagina(pagina)
    if DRY_RUN:
        return "Modo prueba (FB_DRY_RUN=1): no hay conexión real con Facebook."
    p = await _graph("GET", page_id, params={"fields": "name,followers_count,fan_count,link,category"},
                     token=token)
    return (f"Página: {p.get('name')} ({p.get('category', '')})\n"
            f"Seguidores: {p.get('followers_count', p.get('fan_count', '?'))}\n"
            f"Enlace: {p.get('link', '')}")


@mcp.tool()
def listar_imagenes() -> str:
    """Lista las fotos y videos de la bandeja (subidos y aún no usados) con tamaño y dimensiones.
    Los videos aparecen marcados [video] y se publican con publicar_video."""
    filas = []
    for ruta in sorted(BANDEJA.iterdir(), key=lambda p: p.stat().st_mtime):
        if ruta.suffix.lower() not in EXTENSIONES:
            continue
        subida = datetime.fromtimestamp(ruta.stat().st_mtime, TZ).strftime("%Y-%m-%d %H:%M")
        if ruta.suffix.lower() in EXTENSIONES_VIDEO:
            mb = ruta.stat().st_size / (1024 * 1024)
            filas.append(f"- [video] {ruta.name}  ({mb:.1f} MB, subido {subida})")
            continue
        try:
            with PILImage.open(ruta) as im:
                dims = f"{im.width}x{im.height}"
        except Exception:
            dims = "?"
        filas.append(f"- {ruta.name}  ({dims}, {ruta.stat().st_size // 1024} KB, subida {subida})")
    if not filas:
        return "La bandeja está vacía. Subí fotos o videos en la página /subir del servidor."
    return f"{len(filas)} archivo(s) en la bandeja:\n" + "\n".join(filas)


@mcp.tool()
def ver_imagen(nombre: str) -> Image:
    """Devuelve una vista previa de una foto de la bandeja para poder describir el producto y escribir el texto del post."""
    ruta = _ruta_bandeja(nombre)
    if ruta.suffix.lower() in EXTENSIONES_VIDEO:
        raise ValueError(f"'{nombre}' es un video: no tengo vista previa. Pedile al usuario que "
                         "describa su contenido para escribir el texto.")
    with PILImage.open(ruta) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        im.thumbnail((768, 768))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=80)
    return Image(data=buf.getvalue(), format="jpeg")


@mcp.tool()
async def programar_post(texto: str, fecha: str, imagenes: list[str] | None = None,
                         link: str | None = None, pagina: Pagina = "tocoa") -> str:
    """Programa un post. Usala SOLO si el usuario pide programar de forma explícita.

    Args:
        texto: Texto completo del post (con emojis y hashtags si se quieren).
        fecha: Fecha y hora de publicación, ej. "2026-11-20 09:30". Sin zona = hora de Honduras.
               Debe estar entre 10 minutos y 30 días en el futuro.
        imagenes: Nombres de fotos de la bandeja (ver listar_imagenes). Hasta 10. Opcional.
        link: URL para compartir con vista previa (no se combina con imágenes). Opcional.
        pagina: 'tocoa' (por defecto) o 'floristeria' (si lo pide o el contenido es floral).
    """
    dt = _parse_fecha(fecha)
    ts = _validar_programacion(dt)
    res = await _crear_post(texto, imagenes or [], link, ts, pagina)
    return _resultado(res, dt)


@mcp.tool()
async def publicar_ahora(texto: str, imagenes: list[str] | None = None, link: str | None = None,
                         pagina: Pagina = "tocoa") -> str:
    """Publica un post de inmediato. Usala SOLO si el usuario pide publicar de forma explícita.

    Args:
        texto: Texto del post.
        imagenes: Nombres de fotos de la bandeja. Opcional, hasta 10.
        link: URL para compartir (no se combina con imágenes). Opcional.
        pagina: 'tocoa' (por defecto) o 'floristeria' (si lo pide o el contenido es floral).
    """
    res = await _crear_post(texto, imagenes or [], link, None, pagina)
    return _resultado(res, None)


@mcp.tool()
async def listar_programados(limite: int = 50, pagina: Pagina = "tocoa") -> str:
    """Lista los posts programados (pendientes) de una página ('tocoa' o 'floristeria'), por hora."""
    page_id, token, nombre = _pagina(pagina)
    res = await _graph("GET", f"{page_id}/scheduled_posts", params={
        "fields": "id,message,scheduled_publish_time,full_picture", "limit": str(min(limite, 100)),
    }, token=token)
    posts = sorted(res.get("data", []), key=lambda p: int(p.get("scheduled_publish_time") or 0))
    if not posts:
        return f"No hay posts programados en {nombre}."
    lineas = [f"{len(posts)} post(s) programados en {nombre}:"]
    for p in posts:
        texto = (p.get("message") or "").replace("\n", " ")
        foto = " [foto]" if p.get("full_picture") else ""
        lineas.append(f"- {_fmt_ts(p.get('scheduled_publish_time'))}{foto} · {p['id']} · {texto[:90]}")
    return "\n".join(lineas)


@mcp.tool()
async def reprogramar(post_id: str, fecha: str | None = None, texto: str | None = None,
                      pagina: Pagina | None = None) -> str:
    """Cambia la hora y/o el texto de un post que todavía está programado.

    Args:
        post_id: ID del post (de listar_programados).
        fecha: Nueva fecha y hora, ej. "2026-11-21 18:00". Opcional.
        texto: Nuevo texto. Opcional.
        pagina: Solo si el ID no indica la página. Normalmente se deduce sola.
    """
    if not fecha and texto is None:
        raise ValueError("Indicá una nueva fecha, un nuevo texto o ambos.")
    data: dict[str, str] = {}
    if fecha:
        data["scheduled_publish_time"] = str(_validar_programacion(_parse_fecha(fecha)))
    if texto is not None:
        data["message"] = texto
    token, nombre = _pagina_de_post(post_id, pagina)
    await _graph("POST", post_id, data=data, token=token)
    _registrar({"accion": "reprogramado", "post_id": post_id, "pagina": nombre,
                **{k: v[:200] for k, v in data.items()}})
    return f"Post {post_id} de {nombre} actualizado."


@mcp.tool()
async def publicar_programado_ya(post_id: str, pagina: Pagina | None = None) -> str:
    """Publica inmediatamente un post que estaba programado. Solo si el usuario lo pide."""
    token, nombre = _pagina_de_post(post_id, pagina)
    await _graph("POST", post_id, data={"is_published": "true"}, token=token)
    _registrar({"accion": "adelantado", "post_id": post_id, "pagina": nombre})
    return f"Post {post_id} publicado ahora en {nombre}."


@mcp.tool()
async def borrar_post(post_id: str, pagina: Pagina | None = None) -> str:
    """Borra un post (programado o publicado). Es irreversible: confirmá con el usuario antes."""
    token, nombre = _pagina_de_post(post_id, pagina)
    await _graph("DELETE", post_id, token=token)
    _registrar({"accion": "borrado", "post_id": post_id, "pagina": nombre})
    return f"Post {post_id} de {nombre} borrado."


@mcp.tool()
async def posts_recientes(limite: int = 10, pagina: Pagina = "tocoa") -> str:
    """Lista los últimos posts de una página ('tocoa' o 'floristeria') para no repetir contenido."""
    page_id, token, nombre = _pagina(pagina)
    res = await _graph("GET", f"{page_id}/posts", params={
        "fields": "id,message,created_time,permalink_url", "limit": str(min(limite, 50)),
    }, token=token)
    posts = res.get("data", [])
    if not posts:
        return f"No hay posts recientes en {nombre}."
    lineas = []
    for p in posts:
        creado = p.get("created_time", "")[:16].replace("T", " ")
        texto = (p.get("message") or "").replace("\n", " ")
        lineas.append(f"- {creado} UTC · {texto[:90]} · {p.get('permalink_url', p['id'])}")
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Estadísticas de Reels (solo lectura). Meta solo da estas métricas con period=lifetime.
# ---------------------------------------------------------------------------

METRICAS_REEL = [
    "blue_reels_play_count", "fb_reels_total_plays", "fb_reels_replay_count",
    "post_video_avg_time_watched", "post_video_view_time",
    "post_video_followers", "post_video_likes_by_reaction_type", "post_video_social_actions",
    "post_video_retention_graph",
]
# Alcance histórico y métricas de visualización nuevas: no son equivalentes.
METRICAS_MEDIA_REEL = ["post_media_view", "post_total_media_view_unique"]
METRICAS_REEL_OPCIONALES = ["post_impressions_unique", *METRICAS_MEDIA_REEL,
                            "total_video_views"]
SOLO_LECTURA = ToolAnnotations(readOnlyHint=True, destructiveHint=False, openWorldHint=True)


def _num(valor) -> int | float:
    """Un número, o la suma si Meta devuelve un desglose (ej. reacciones por tipo)."""
    if isinstance(valor, dict):
        return sum(v for v in valor.values() if isinstance(v, (int, float)))
    return valor if isinstance(valor, (int, float)) else 0


def _desglose(valor) -> str:
    if isinstance(valor, dict) and valor:
        return " (" + ", ".join(f"{k.lower()}: {v}" for k, v in valor.items()) + ")"
    return ""


def _segundos(ms) -> str:
    return f"{_num(ms) / 1000:.1f} s"


def _retencion(valor) -> str:
    """Resume la curva de retención: qué parte de las reproducciones sigue al 25/50/75/100 %."""
    if not isinstance(valor, dict) or not valor:
        return "—"
    puntos = sorted((int(k), float(v)) for k, v in valor.items() if str(k).isdigit())
    if not puntos:
        return "—"
    ultimo = puntos[-1][0] or 1
    partes = []
    for marca in (25, 50, 75, 100):
        objetivo = ultimo * marca / 100
        _, v = min(puntos, key=lambda p: abs(p[0] - objetivo))
        partes.append(f"{marca}%→{v * 100 if v <= 1 else v:.0f}%")
    return ", ".join(partes)


async def _consultar_metricas(ruta: str, token: str, claves: list[str]) -> dict:
    """Aísla métricas inválidas sin perder las válidas; no oculta errores de permisos."""
    try:
        res = await _graph("GET", ruta, params={
            "metric": ",".join(claves), "period": "lifetime",
        }, token=token, timeout=20)
    except ErrorFacebook as e:
        mensaje = str(e).lower()
        if "error 100:" not in mensaje or "metric" not in mensaje:
            raise
        if len(claves) == 1:
            return {}
        mitad = len(claves) // 2
        # Secuencial para respetar el límite de concurrencia de resumen_reels.
        izquierda = await _consultar_metricas(ruta, token, claves[:mitad])
        derecha = await _consultar_metricas(ruta, token, claves[mitad:])
        return {**izquierda, **derecha}
    metricas = {}
    for m in res.get("data", []):
        valores = m.get("values") or []
        if m.get("name") in claves and valores and valores[-1].get("value") is not None:
            metricas[m["name"]] = valores[-1]["value"]
    return metricas


async def _metricas_reel(reel_id: str, token: str) -> dict:
    if not re.fullmatch(r"[0-9]+", reel_id):
        raise ValueError("El ID del Reel debe ser numérico.")
    ruta = f"{reel_id}/video_insights"
    metricas = await _consultar_metricas(ruta, token, METRICAS_REEL)
    # Las métricas opcionales se aíslan para que no bloqueen las reproducciones.
    opcionales = ["post_impressions_unique"]
    if "fb_reels_total_plays" not in metricas:
        opcionales += ["total_video_views"]
    metricas.update(await _consultar_metricas(ruta, token, opcionales))
    if "fb_reels_total_plays" not in metricas or "post_impressions_unique" not in metricas:
        nuevas = await _consultar_metricas(ruta, token, METRICAS_MEDIA_REEL)
        faltantes = [k for k in METRICAS_MEDIA_REEL if k not in nuevas]
        if faltantes:
            # Algunos objetos admiten métricas de publicación en /insights.
            # No inventar IDs de posts: se prueba únicamente el ID real del Reel.
            try:
                nuevas.update(await _consultar_metricas(f"{reel_id}/insights", token, faltantes))
            except ErrorFacebook as e:
                if "error 100:" not in str(e):
                    raise
        metricas.update(nuevas)
    return metricas


def _valor_metrica(m: dict, clave: str, formato=str) -> str:
    if clave not in m or m[clave] is None:
        return "N/D"
    return formato(m[clave])


def _clave_vistas(m: dict) -> str | None:
    return next((k for k in ("fb_reels_total_plays", "post_media_view",
                             "blue_reels_play_count", "total_video_views")
                 if k in m and m[k] is not None), None)


def _resumen_vistas(m: dict) -> str:
    clave = _clave_vistas(m)
    etiquetas = {"fb_reels_total_plays": "reproducciones totales",
                 "post_media_view": "visualizaciones de contenido",
                 "blue_reels_play_count": "reproducciones sin repeticiones",
                 "total_video_views": "vistas de 3 s"}
    return f"{m[clave]} {etiquetas[clave]}" if clave else "reproducciones N/D"


def _resumen_audiencia(m: dict) -> str:
    if "post_impressions_unique" in m:
        return f"{m['post_impressions_unique']} personas alcanzadas"
    if "post_total_media_view_unique" in m:
        return f"{m['post_total_media_view_unique']} espectadores únicos"
    return "alcance N/D"


def _texto_metricas(m: dict) -> list[str]:
    if not m:
        return ["  (Meta no devolvió métricas compatibles o disponibles; no equivale a cero)"]
    filas = [
        ("Reproducciones (sin repeticiones)", "blue_reels_play_count", str),
        ("Reproducciones totales", "fb_reels_total_plays", str),
        ("Repeticiones", "fb_reels_replay_count", str),
        ("Personas alcanzadas (métrica histórica)", "post_impressions_unique", str),
        ("Visualizaciones de contenido", "post_media_view", str),
        ("Espectadores únicos", "post_total_media_view_unique", str),
        ("Vistas de al menos 3 segundos", "total_video_views", str),
        ("Tiempo medio visto", "post_video_avg_time_watched", _segundos),
        ("Tiempo total visto", "post_video_view_time", lambda v: f"{_num(v) / 3_600_000:.1f} h"),
        ("Seguidores ganados", "post_video_followers", str),
    ]
    lineas = [f"  {etiqueta}: {fmt(m[clave])}" for etiqueta, clave, fmt in filas if clave in m]
    if "post_video_likes_by_reaction_type" in m:
        v = m["post_video_likes_by_reaction_type"]
        lineas.append(f"  Reacciones: {_num(v)}{_desglose(v)}")
    if "post_video_social_actions" in m:
        v = m["post_video_social_actions"]
        lineas.append(f"  Comentarios + compartidos: {_num(v)}{_desglose(v)}")
    if "post_video_retention_graph" in m:
        lineas.append(f"  Retención (siguen viendo): {_retencion(m['post_video_retention_graph'])}")
    return lineas


async def _listar_reels(page_id: str, token: str, limite: int) -> list[dict]:
    res = await _graph("GET", f"{page_id}/video_reels", params={
        "fields": "id,description,created_time,permalink_url,length", "limit": str(limite),
    }, token=token)
    return res.get("data", [])


def _cabecera_reel(r: dict) -> str:
    creado = (r.get("created_time") or "")[:16].replace("T", " ")
    texto = (r.get("description") or "").replace("\n", " ")[:80]
    dur = f" · {float(r['length']):.0f} s" if r.get("length") else ""
    enlace = r.get("permalink_url") or ""
    if enlace.startswith("/"):
        enlace = "https://www.facebook.com" + enlace
    return f"{creado} UTC{dur} · ID {r.get('id')} · {texto or '(sin texto)'}" + (f"\n  {enlace}" if enlace else "")


@mcp.tool(annotations=SOLO_LECTURA)
async def reels_recientes(limite: int = 10, pagina: Pagina = "tocoa") -> str:
    """Lista los Reels de una página ('tocoa' o 'floristeria') con su ID, para consultar estadísticas."""
    page_id, token, nombre = _pagina(pagina)
    reels = await _listar_reels(page_id, token, max(1, min(limite, 50)))
    if not reels:
        return f"No encontré Reels en {nombre}."
    return f"{len(reels)} Reel(s) de {nombre}:\n" + "\n".join(f"- {_cabecera_reel(r)}" for r in reels)


@mcp.tool(annotations=SOLO_LECTURA)
async def estadisticas_reel(reel_id: str, pagina: Pagina = "tocoa") -> str:
    """Estadísticas acumuladas de UN Reel: reproducciones, alcance, tiempo visto, retención,
    reacciones, comentarios+compartidos y seguidores ganados. reel_id sale de reels_recientes.
    pagina: la página dueña del Reel ('tocoa' por defecto o 'floristeria').
    """
    _, token, nombre = _pagina(pagina)
    m = await _metricas_reel(reel_id.strip(), token)
    return "\n".join([f"Reel {reel_id} de {nombre} (acumulado desde que se publicó):", *_texto_metricas(m)])


@mcp.tool(annotations=SOLO_LECTURA)
async def resumen_reels(limite: int = 10, pagina: Pagina = "tocoa",
                        ordenar_por: Literal["fecha", "reproducciones", "alcance", "tiempo_visto"] = "fecha") -> str:
    """Compara los últimos Reels de una página con sus estadísticas principales, para ver cuáles
    funcionaron mejor. limite: hasta 25. ordenar_por: fecha, reproducciones, alcance o tiempo_visto.
    """
    page_id, token, nombre = _pagina(pagina)
    reels = await _listar_reels(page_id, token, max(1, min(limite, 25)))
    if not reels:
        return f"No encontré Reels en {nombre}."
    limite_concurrencia = asyncio.Semaphore(5)

    async def con_metricas(r: dict) -> tuple[dict, dict | str]:
        async with limite_concurrencia:
            try:
                return r, await _metricas_reel(r["id"], token)
            except ErrorFacebook as e:
                return r, str(e)

    filas = await asyncio.gather(*(con_metricas(r) for r in reels))
    # No mezclar definiciones diferentes en un ranking de reproducciones o alcance.
    candidatos = {"reproducciones": ("fb_reels_total_plays", "post_media_view",
                                    "blue_reels_play_count", "total_video_views"),
                  "alcance": ("post_impressions_unique", "post_total_media_view_unique"),
                  "tiempo_visto": ("post_video_view_time",)}.get(ordenar_por, ())
    clave = next((k for k in candidatos if any(isinstance(m, dict) and k in m
                                               for _, m in filas)), None)
    if clave:
        filas.sort(key=lambda f: _num(f[1][clave]) if isinstance(f[1], dict)
                   and clave in f[1] else -1, reverse=True)
    lineas = [f"{len(filas)} Reel(s) de {nombre}" +
              (f", ordenados por {clave} (N/D al final)" if clave else "") + ":"]
    for r, m in filas:
        lineas.append(f"- {_cabecera_reel(r)}")
        if isinstance(m, str):
            lineas.append(f"  No pude leer estadísticas: {m}")
        elif not m:
            lineas.append("  (Meta no devolvió métricas compatibles o disponibles; no equivale a cero)")
        else:
            lineas.append(
                f"  {_resumen_vistas(m)} · {_resumen_audiencia(m)} · "
                f"{_valor_metrica(m, 'post_video_avg_time_watched', _segundos)} de media · "
                f"{_valor_metrica(m, 'post_video_likes_by_reaction_type', _num)} reacciones · "
                f"{_valor_metrica(m, 'post_video_social_actions', _num)} coment.+compart. · "
                f"{_valor_metrica(m, 'post_video_followers')} seguidores"
            )
    return "\n".join(lineas)


# ---------------------------------------------------------------------------
# Página web para subir fotos (protegida con el mismo secreto)
# ---------------------------------------------------------------------------

PAGINA_SUBIR = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Bandeja · Multiplanet</title>
<style>
body{{font-family:system-ui,sans-serif;max-width:640px;margin:2rem auto;padding:0 1rem;background:#0f1115;color:#e8e8e8}}
h1{{font-size:1.3rem}} .caja{{border:2px dashed #3a3f4b;border-radius:12px;padding:1.5rem;text-align:center}}
input[type=file]{{margin:1rem 0}} button{{background:#1877f2;color:#fff;border:0;border-radius:8px;padding:.7rem 1.4rem;font-size:1rem}}
ul{{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(110px,1fr));gap:.6rem}}
li{{font-size:.7rem;word-break:break-all}} img,video{{width:100%;aspect-ratio:1;object-fit:cover;border-radius:8px;background:#000}}
.ok{{background:#14361f;padding:.6rem;border-radius:8px}}
</style></head><body>
<h1>Bandeja de fotos y videos — Facebook Multiplanet</h1>
{mensaje}
<form class="caja" method="post" enctype="multipart/form-data">
<div>Elegí una o varias fotos o videos</div>
<input type="file" name="fotos" accept="image/*,video/*" multiple required><br>
<button type="submit">Subir</button></form>
<h2 style="font-size:1rem">En la bandeja ({n})</h2><ul>{items}</ul>
</body></html>"""


@mcp.custom_route(f"/subir/{SECRET}", methods=["GET", "POST"], include_in_schema=False)
async def subir(request: Request):
    mensaje = ""
    if request.method == "POST":
        form = await request.form(max_files=100, max_part_size=25 * 1024 * 1024)
        guardadas = 0
        for archivo in form.getlist("fotos"):
            if not getattr(archivo, "filename", None):
                continue
            nombre = _nombre_seguro(archivo.filename)
            if Path(nombre).suffix.lower() not in EXTENSIONES:
                continue
            destino = BANDEJA / nombre
            i = 1
            while destino.exists():
                destino = BANDEJA / f"{Path(nombre).stem}-{i}{Path(nombre).suffix}"
                i += 1
            with destino.open("wb") as salida:  # copiar por partes: los videos pueden pesar mucho
                await asyncio.to_thread(shutil.copyfileobj, archivo.file, salida, 1024 * 1024)
            guardadas += 1
        return RedirectResponse(f"/subir/{SECRET}?ok={guardadas}", status_code=303)
    if "ok" in request.query_params:
        mensaje = f'<p class="ok">Listo: {html.escape(request.query_params["ok"])} archivo(s) subidos.</p>'
    archivos = sorted((p for p in BANDEJA.iterdir() if p.suffix.lower() in EXTENSIONES),
                      key=lambda p: p.stat().st_mtime, reverse=True)

    def miniatura(p: Path) -> str:
        src = f"/foto/{SECRET}/{html.escape(p.name)}"
        if p.suffix.lower() in EXTENSIONES_VIDEO:
            return f'<video src="{src}#t=0.5" preload="metadata" muted controls></video>'
        return f'<img src="{src}" loading="lazy">'

    items = "".join(f"<li>{miniatura(p)}{html.escape(p.name)}</li>" for p in archivos)
    return HTMLResponse(PAGINA_SUBIR.format(mensaje=mensaje, n=len(archivos), items=items))


@mcp.custom_route(f"/foto/{SECRET}/{{nombre}}", methods=["GET"], include_in_schema=False)
async def foto(request: Request):
    from starlette.responses import FileResponse
    try:
        return FileResponse(_ruta_bandeja(request.path_params["nombre"]))
    except ValueError:
        return JSONResponse({"error": "no existe"}, status_code=404)


PRIVACIDAD = """<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Política de privacidad</title>
<style>body{font-family:system-ui,sans-serif;max-width:680px;margin:2rem auto;padding:0 1rem;line-height:1.6}</style>
</head><body><h1>Política de privacidad — Publicador de Multiplanet</h1>
<p>Esta aplicación es una herramienta interna de Multiplanet (Barrio El Centro, Tocoa, Colón, Honduras)
que publica y programa contenido únicamente en la página de Facebook propia de la empresa.</p>
<p><b>Datos que usa:</b> el token de acceso de la página de Multiplanet y las imágenes y textos que el equipo
de Multiplanet sube para publicar. No recopila datos de usuarios de Facebook ni de visitantes.</p>
<p><b>Almacenamiento:</b> las imágenes y un registro de publicaciones se guardan en un servidor privado de la
empresa. No se venden ni se comparten con terceros.</p>
<p><b>Eliminación de datos:</b> como la app no guarda datos de otras personas, no hay datos de terceros que
eliminar. Para cualquier consulta, contactá a Multiplanet a través de su página de Facebook.</p>
</body></html>"""


@mcp.custom_route("/privacidad", methods=["GET"], include_in_schema=False)
async def privacidad(_: Request):
    return HTMLResponse(PRIVACIDAD)


@mcp.custom_route("/salud", methods=["GET"], include_in_schema=False)
async def salud(_: Request):
    return JSONResponse({"ok": True, "dry_run": DRY_RUN})


# ---------------------------------------------------------------------------
# Panel de publicaciones (opcional). Sin PANEL_USUARIO y PANEL_CLAVE_HASH no se carga nada.
# ---------------------------------------------------------------------------

PANEL = None
PANEL_PUBLICAR = os.environ.get("PANEL_PUBLICAR") == "1"  # lo aprobado en el panel sale en Facebook de verdad


async def _publicar_aprobado(pub: dict) -> str:
    """Publica un borrador que una persona aprobó en el panel. Devuelve el ID del post."""
    from panel import Rechazada
    if bool(pub["simulado"]) != DRY_RUN:
        raise Rechazada("Esto se aprobó en otro modo: no sale.")
    if not DRY_RUN and not PANEL_PUBLICAR:
        raise Rechazada("El panel no tiene encendida la publicación en Facebook (PANEL_PUBLICAR=1).")
    try:
        page_id, token, nombre = _pagina(pub["pagina"])
        if pub["video"]:  # la foto es solo la portada en el panel
            with PANEL.almacen.ruta_video(pub["video"]["sha"]).open("rb") as archivo:
                res = await _graph("POST", f"{page_id}/videos", data={"description": pub["texto"]},
                                   files={"source": ("video.mp4", archivo, "video/mp4")}, token=token,
                                   base=GRAPH_VIDEO_URL, timeout=900)
        else:
            data = {"message": pub["texto"]} if pub["texto"] else {}
            for i, sha in enumerate(pub["fotos"]):
                fbid = await _subir_foto(PANEL.almacen.ruta_foto(sha), page_id, token)
                data[f"attached_media[{i}]"] = json.dumps({"media_fbid": fbid})
            res = await _graph("POST", f"{page_id}/feed", data=data, token=token)
    except SinRespuestaFacebook:
        raise
    except (ErrorFacebook, ValueError, OSError) as e:
        raise Rechazada(str(e)) from None
    if res.get("id"):  # la foto original ya se usó: sale de la bandeja, salvo que ahora sea otra con el mismo nombre
        _mover_a_usadas([n for n, sha in PANEL.almacen.origenes([] if pub["video"] else pub["fotos"])
                         if (BANDEJA / n).is_file()
                         and hashlib.sha256((BANDEJA / n).read_bytes()).hexdigest() == sha])
    _registrar({"accion": "publicado desde el panel" + (" (simulado)" if DRY_RUN else ""), "post_id": res.get("id"),
                "pagina": nombre, "borrador": pub["borrador_id"], "version": pub["version"],
                "texto": pub["texto"][:200]})
    return res.get("id")


async def _alcance(post_id: str, token: str) -> int | None:
    """Personas que vieron la publicación. None si Meta no da el dato (no es lo mismo que cero)."""
    for clave in ("post_total_media_view_unique", "post_impressions_unique"):  # la segunda es la de antes
        try:
            valor = (await _consultar_metricas(f"{post_id}/insights", token, [clave])).get(clave)
        except ErrorFacebook as e:
            if "error 100:" not in str(e).lower():
                raise
            valor = None
        if isinstance(valor, int):
            return valor
    return None


def _contar(post: dict, campo: str) -> int | None:
    return ((post.get(campo) or {}).get("summary") or {}).get("total_count")


async def _leer_posts(pagina: str) -> tuple[list[dict], str]:
    """Las últimas publicaciones de la página con sus números, y qué faltó. Para Resultados: solo lee."""
    from panel import NoConectada, NoSePudo
    if pagina not in PAGINAS:
        raise NoConectada
    page_id, token, _ = _pagina(pagina)
    try:
        res = await _graph("GET", f"{page_id}/posts", params={
            "fields": "id,message,created_time,permalink_url,full_picture,shares,attachments{target{id}},"
                      "reactions.limit(0).summary(total_count),comments.limit(0).summary(total_count)",
            "limit": "40"}, token=token)
        posts, falta = [], ""
        for p in res.get("data", []):
            alcance = None
            if not falta:
                try:
                    alcance = await _alcance(p["id"], token)
                except SinRespuestaFacebook:
                    pass  # solo esta se queda sin alcance
                except ErrorFacebook as e:  # permiso o límite: las demás van a fallar igual
                    falta = f"no dio cuánta gente las vio. {e}"
            posts.append({
                "id": p["id"], "texto": p.get("message") or "", "enlace": p.get("permalink_url") or f"https://www.facebook.com/{p['id']}",
                "publicado": datetime.strptime(p["created_time"], "%Y-%m-%dT%H:%M:%S%z"), "imagen": p.get("full_picture"),
                "otros_ids": [str(a["target"]["id"]) for a in (p.get("attachments") or {}).get("data", [])
                              if (a.get("target") or {}).get("id")],
                "alcance": alcance, "reacciones": _contar(p, "reactions"), "comentarios": _contar(p, "comments"),
                "compartidos": (p.get("shares") or {}).get("count", 0)})
    except ErrorFacebook as e:
        raise NoSePudo(str(e)) from None
    return posts, falta


async def _bajar_foto(url: str) -> bytes | None:
    """La foto de una publicación, solo desde los servidores de imágenes de Facebook."""
    u = httpx.URL(url)
    if u.scheme != "https" or not u.host.endswith(".fbcdn.net"):
        return None
    try:
        async with httpx.AsyncClient(timeout=20) as cliente, cliente.stream("GET", u) as r:
            if r.status_code != 200:
                return None
            datos = bytearray()
            async for parte in r.aiter_bytes():
                datos += parte
                if len(datos) > 8 * 1024 * 1024:
                    return None
            return bytes(datos)
    except httpx.HTTPError:
        return None


async def crear_borrador_con_imagenes_chat(
    agente: str, texto: str, imagenes: EntradaArchivosChat, productos: list[int] | None = None,
    fecha: str | None = None, pagina: Pagina = "tocoa",
) -> str:
    """Deja una PROPUESTA con 1 a 10 imágenes adjuntas del chat, para que una persona la apruebe en el
    panel. No publica nada. Si el texto trae un precio, ligá el producto (ver listar_productos).
    """
    from panel.herramientas import resumen
    dt = _parse_fecha(fecha) if fecha else None
    if dt is not None and dt <= datetime.now(TZ):
        raise ValueError(f"La fecha {fecha} ya pasó.")
    if not 2 <= len(agente.strip()) <= 40:
        raise ValueError("Indicá tu nombre en 'agente', por ejemplo ChatGPT.")
    async with _archivos_chat_en_curso:
        with TemporaryDirectory(prefix="fbmcp-chat-") as carpeta:
            recibidas = await _recibir_archivos_chat(imagenes, Path(carpeta))
            fotos = [await asyncio.to_thread(PANEL.almacen.guardar_foto, ruta.read_bytes())
                     for ruta, _, _, _ in recibidas]
    id_ = PANEL.almacen.crear_borrador(texto, pagina, agente.strip(), fotos, productos or [], dt)
    return resumen(PANEL.almacen, PANEL.almacen.borrador(id_), ENLACE_PANEL)


def _recibir_imagenes_agente(servidor: FastMCP, comprobar, entregar) -> None:
    """Agrega entregar_imagen a la dirección del agente de imágenes (la única que recibe archivos)."""
    async def entregar_imagen(tarea_id: int, imagenes: EntradaArchivosChat) -> str:
        """Entrega la imagen terminada de tu tarea. Pasá el archivo mismo en 'imagenes', nunca una ruta
        /mnt/data ni sandbox:. No publica nada."""
        if not comprobar(tarea_id):
            return "Ya estaba entregada."
        async with _archivos_chat_en_curso:
            with TemporaryDirectory(prefix="fbmcp-chat-") as carpeta:
                recibidas = await _recibir_archivos_chat(imagenes, Path(carpeta))
                fotos = [await asyncio.to_thread(PANEL.almacen.guardar_foto, ruta.read_bytes())
                         for ruta, _, _, _ in recibidas]
        return entregar(tarea_id, fotos)

    servidor.tool(meta=META_ARCHIVOS_CHAT, annotations=ToolAnnotations(
        readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False))(entregar_imagen)
    _anunciar_esquema("entregar_imagen", {
        "tarea_id": {"type": "integer", "description": "El número que te dio tomar_tarea."}, "imagenes": _IMAGENES,
    }, ["tarea_id", "imagenes"], servidor)


ENLACE_PANEL = f"https://{PUBLIC_HOST}" if PUBLIC_HOST else f"http://localhost:{PORT}"

if os.environ.get("PANEL_USUARIO") or os.environ.get("PANEL_CLAVE_HASH"):
    try:
        import panel
        PANEL = panel.activar(
            mcp, usuario=os.environ.get("PANEL_USUARIO", ""), clave_hash=os.environ.get("PANEL_CLAVE_HASH", ""),
            carpeta=DATA_DIR, tz=TZ, simulado=DRY_RUN, publicar=_publicar_aprobado, ruta_bandeja=_ruta_bandeja,
            parse_fecha=_parse_fecha, recibir_imagenes=_recibir_imagenes_agente, enlace=ENLACE_PANEL,
            # Solo para probar desde otro aparato de la casa, sin HTTPS. Con dominio público se ignora.
            cookie_segura=bool(PUBLIC_HOST) or os.environ.get("PANEL_SIN_HTTPS") != "1",
            con_demo=os.environ.get("PANEL_DEMO", "1") == "1",
            publicar_de_verdad=PANEL_PUBLICAR, leer_posts=_leer_posts, bajar_foto=_bajar_foto,
        )
    except Exception:  # un problema del panel no debe tumbar las herramientas que ya funcionan
        logging.getLogger("fbmcp.panel").exception("No pude encender el panel; el resto del servidor sigue.")

if PANEL and PANEL.almacen:  # con Facebook de verdad y sin PANEL_PUBLICAR el panel es solo para pedidos
    mcp.tool(
        meta=META_ARCHIVOS_CHAT,
        annotations=ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=True),
    )(crear_borrador_con_imagenes_chat)
    _anunciar_esquema(
        "crear_borrador_con_imagenes_chat",
        {
            "agente": {"type": "string", "description": "Tu nombre, por ejemplo ChatGPT."},
            "texto": {"type": "string", "description": "Texto completo del post."},
            "imagenes": _IMAGENES,
            "productos": {"type": "array", "items": {"type": "integer"},
                          "description": "Opcional. Números de listar_productos. Obligatorio si el texto trae precio."},
            "fecha": {"type": "string",
                      "description": "Opcional. 'AAAA-MM-DD HH:MM' en hora de Honduras. Si se omite, sale al aprobarse."},
            "pagina": _PAGINA,
        },
        ["agente", "texto", "imagenes"],
    )


if __name__ == "__main__":
    print(f"MCP escuchando en :{PORT}  (ruta /mcp/<secreto>, subida /subir/<secreto>)"
          + ("  [MODO PRUEBA]" if DRY_RUN else ""))
    mcp.run(transport="streamable-http")
