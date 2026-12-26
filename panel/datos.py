"""Datos del panel: SQLite, estados de los borradores y las reglas de aprobación.

Toda regla importante vive aquí (y no en la web ni en las herramientas MCP), dentro de una
transacción, para que dos toques seguidos o dos procesos no puedan saltársela.
"""

from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image as PILImage
from PIL import ImageOps

from . import precios

ESTADOS = ("borrador", "pendiente", "aprobado", "publicando", "publicado",
           "fallido", "desconocido", "rechazado")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre",
         "diciembre")
DIAS_LARGOS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
PAGINAS = {"tocoa": "Multiplanet Tocoa", "floristeria": "Multiplanet Floristería"}
CORREGIBLES = ("borrador", "pendiente", "aprobado", "fallido", "rechazado")
MAX_TEXTO = 5000
MAX_FOTOS = 10
MAX_PIXELES = 24_000_000
MAX_VIDEO = 40 * 1024 * 1024
ARREPENTIRSE = timedelta(minutes=1)  # lo aprobado «para ahora» espera esto, por si fue un error
ATRASO_MAXIMO = timedelta(hours=2)  # más tarde que esto, una persona vuelve a decidir

# Cada elemento es una versión del esquema (PRAGMA user_version). Para sumar, por ejemplo,
# conversaciones de WhatsApp: agregar otro elemento al final; nunca editar los anteriores.
MIGRACIONES = ["""
CREATE TABLE productos (
    id INTEGER PRIMARY KEY, nombre TEXT NOT NULL,
    precio_centavos INTEGER NOT NULL CHECK (precio_centavos >= 0),
    foto TEXT REFERENCES fotos(sha), vigente_desde TEXT, vigente_hasta TEXT,
    activo INTEGER NOT NULL DEFAULT 1, es_ejemplo INTEGER NOT NULL DEFAULT 0,
    creado TEXT NOT NULL, actualizado TEXT NOT NULL
);
CREATE TABLE fotos (
    sha TEXT PRIMARY KEY, ancho INTEGER NOT NULL, alto INTEGER NOT NULL,
    origen_nombre TEXT, origen_sha TEXT, creado TEXT NOT NULL
);
CREATE TABLE borradores (
    id INTEGER PRIMARY KEY, canal TEXT NOT NULL DEFAULT 'facebook',
    estado TEXT NOT NULL CHECK (estado IN ('borrador','pendiente','aprobado','publicando',
                                           'publicado','fallido','desconocido','rechazado')),
    version INTEGER NOT NULL DEFAULT 1, es_ejemplo INTEGER NOT NULL DEFAULT 0,
    creado TEXT NOT NULL, actualizado TEXT NOT NULL
);
CREATE INDEX borradores_estado ON borradores(estado, actualizado);
CREATE TABLE borrador_versiones (
    borrador_id INTEGER NOT NULL REFERENCES borradores(id), version INTEGER NOT NULL,
    pagina TEXT NOT NULL CHECK (pagina IN ('tocoa','floristeria')),
    texto TEXT NOT NULL, programado_para TEXT, autor TEXT NOT NULL, nota TEXT NOT NULL DEFAULT '',
    creado TEXT NOT NULL, PRIMARY KEY (borrador_id, version)
);
CREATE TABLE version_fotos (
    borrador_id INTEGER NOT NULL, version INTEGER NOT NULL, orden INTEGER NOT NULL,
    sha TEXT NOT NULL REFERENCES fotos(sha), PRIMARY KEY (borrador_id, version, orden),
    FOREIGN KEY (borrador_id, version) REFERENCES borrador_versiones(borrador_id, version)
);
CREATE TABLE version_productos (
    borrador_id INTEGER NOT NULL, version INTEGER NOT NULL,
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    PRIMARY KEY (borrador_id, version, producto_id),
    FOREIGN KEY (borrador_id, version) REFERENCES borrador_versiones(borrador_id, version)
);
-- Una versión guardada no cambia nunca: es lo que la persona vio al aprobar.
CREATE TRIGGER versiones_fijas BEFORE UPDATE ON borrador_versiones
    BEGIN SELECT RAISE(ABORT, 'Las versiones no se modifican'); END;
CREATE TRIGGER version_fotos_fijas BEFORE UPDATE ON version_fotos
    BEGIN SELECT RAISE(ABORT, 'Las versiones no se modifican'); END;
CREATE TRIGGER version_productos_fijos BEFORE UPDATE ON version_productos
    BEGIN SELECT RAISE(ABORT, 'Las versiones no se modifican'); END;
CREATE TABLE aprobaciones (
    id INTEGER PRIMARY KEY, borrador_id INTEGER NOT NULL, version INTEGER NOT NULL,
    decision TEXT NOT NULL CHECK (decision IN ('aprobado','rechazado')),
    usuario TEXT NOT NULL, motivo TEXT NOT NULL DEFAULT '', creado TEXT NOT NULL,
    UNIQUE (borrador_id, version, decision),
    FOREIGN KEY (borrador_id, version) REFERENCES borrador_versiones(borrador_id, version)
);
CREATE TABLE publicaciones (
    id INTEGER PRIMARY KEY, clave TEXT NOT NULL UNIQUE,  -- borrador:versión:página
    borrador_id INTEGER NOT NULL, version INTEGER NOT NULL, pagina TEXT NOT NULL,
    estado TEXT NOT NULL CHECK (estado IN ('en_cola','publicando','publicado','fallido',
                                           'desconocido','cancelado')),
    sale TEXT NOT NULL, simulado INTEGER NOT NULL, post_id TEXT, error TEXT,
    iniciado TEXT, terminado TEXT, creado TEXT NOT NULL,
    FOREIGN KEY (borrador_id, version) REFERENCES borrador_versiones(borrador_id, version)
);
CREATE INDEX publicaciones_cola ON publicaciones(estado, sale);
CREATE TABLE resultados (
    id INTEGER PRIMARY KEY, publicacion_id INTEGER NOT NULL REFERENCES publicaciones(id),
    medido TEXT NOT NULL, alcance INTEGER, reacciones INTEGER, comentarios INTEGER,
    compartidos INTEGER, es_ejemplo INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE actividad (
    id INTEGER PRIMARY KEY, tipo TEXT NOT NULL CHECK (tipo IN ('agente','persona','sistema')),
    actor TEXT NOT NULL COLLATE NOCASE, tarea TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '',
    estado TEXT NOT NULL CHECK (estado IN ('en_curso','terminada','fallida')),
    ref_tipo TEXT, ref_id INTEGER,  -- a qué se refiere: 'borrador' hoy, 'conversacion' mañana
    es_ejemplo INTEGER NOT NULL DEFAULT 0, creado TEXT NOT NULL
);
CREATE INDEX actividad_actor ON actividad(tipo, actor, estado, creado);
CREATE TABLE sesiones (
    token_sha TEXT PRIMARY KEY, usuario TEXT NOT NULL, csrf TEXT NOT NULL,
    credencial TEXT NOT NULL, vence TEXT NOT NULL
);
CREATE TABLE intentos (origen TEXT NOT NULL, creado TEXT NOT NULL);
""", """
-- Trabajo diario de los agentes (reglas en cola.py).
CREATE TABLE tareas (
    id INTEGER PRIMARY KEY, clave TEXT NOT NULL UNIQUE,  -- día:tipo:página:vuelta
    dia TEXT NOT NULL, tipo TEXT NOT NULL, pagina TEXT, vuelta INTEGER NOT NULL DEFAULT 0,
    borrador_id INTEGER REFERENCES borradores(id), version INTEGER,
    entrada TEXT NOT NULL DEFAULT '{}', salida TEXT,
    estado TEXT NOT NULL DEFAULT 'lista'
        CHECK (estado IN ('lista','reservada','hecha','fallida','cancelada')),
    intentos INTEGER NOT NULL DEFAULT 0, limite TEXT NOT NULL,  -- hasta cuándo se espera por ella
    error TEXT, creado TEXT NOT NULL, actualizado TEXT NOT NULL
);
CREATE INDEX tareas_estado ON tareas(estado, tipo);
CREATE INDEX tareas_borrador ON tareas(borrador_id);
CREATE TABLE hallazgos (
    id INTEGER PRIMARY KEY, tarea_id INTEGER NOT NULL REFERENCES tareas(id),
    titulo TEXT NOT NULL, url TEXT NOT NULL, cita TEXT NOT NULL, idea TEXT NOT NULL,
    pagina TEXT NOT NULL, publicado_en TEXT, creado TEXT NOT NULL
);
CREATE INDEX hallazgos_url ON hallazgos(url, creado);
CREATE TABLE direcciones (  -- una por agente; se guarda solo la huella
    rol TEXT PRIMARY KEY, token_sha TEXT NOT NULL UNIQUE, creado TEXT NOT NULL, visto TEXT
);
CREATE TABLE ajustes (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
""", """
CREATE TABLE videos (sha TEXT PRIMARY KEY, bytes INTEGER NOT NULL, creado TEXT NOT NULL);
CREATE TABLE version_videos (
    borrador_id INTEGER NOT NULL, version INTEGER NOT NULL, sha TEXT NOT NULL REFERENCES videos(sha),
    frases TEXT NOT NULL,  -- lo que se lee en el video, para revisar sus precios
    PRIMARY KEY (borrador_id, version),
    FOREIGN KEY (borrador_id, version) REFERENCES borrador_versiones(borrador_id, version)
);
CREATE TRIGGER version_videos_fijos BEFORE UPDATE ON version_videos
    BEGIN SELECT RAISE(ABORT, 'Las versiones no se modifican'); END;
-- Lo que se fue aprendiendo: lo escribe el analista (con pruebas) o una persona. El redactor lo lee.
CREATE TABLE aprendizajes (
    id INTEGER PRIMARY KEY, texto TEXT NOT NULL, pagina TEXT, autor TEXT NOT NULL,
    de_persona INTEGER NOT NULL, evidencia TEXT NOT NULL DEFAULT '[]', creado TEXT NOT NULL
);
""", """
-- Lo que hay en las páginas de Facebook con sus números, salga del panel o de ChatGPT (lo llena medidor.py).
CREATE TABLE posts (
    id TEXT PRIMARY KEY, pagina TEXT NOT NULL, texto TEXT NOT NULL, enlace TEXT, foto TEXT,
    publicado TEXT NOT NULL, medido TEXT NOT NULL,
    alcance INTEGER, reacciones INTEGER, comentarios INTEGER, compartidos INTEGER,  -- NULL: Facebook no lo dio
    publicacion_id INTEGER REFERENCES publicaciones(id)
);
CREATE INDEX posts_fecha ON posts(pagina, publicado);
"""]


class Conflicto(Exception):
    """La acción no se puede hacer en el estado actual. El mensaje es para la persona."""


class NoExiste(Conflicto):
    pass


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def desde_iso(s: str) -> datetime:
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def hora_12(hhmm: str) -> str:
    h, m = map(int, hhmm.split(":"))
    return f"{h % 12 or 12}:{m:02d} {'a. m.' if h < 12 else 'p. m.'}"


_turno_foto = threading.Lock()


def ruta_foto(carpeta: Path, sha: str, chica: bool = False) -> Path:
    if not re.fullmatch(r"[0-9a-f]{64}", sha):
        raise NoExiste("Esa foto no existe.")
    return carpeta / f"{sha}{'-m' if chica else ''}.jpg"


def escribir_foto(datos: bytes, carpeta: Path) -> tuple[str, int, int]:
    """Guarda la foto (y una miniatura) como JPEG sin GPS, con nombre según su contenido."""
    # La VM le da poca memoria al servicio: se decodifica ya reducido, sin copias y de a una foto.
    try:
        with _turno_foto, PILImage.open(io.BytesIO(datos), formats=["JPEG", "PNG", "WEBP", "GIF", "BMP"]) as im:
            tope = MAX_PIXELES if im.format == "JPEG" else MAX_PIXELES // 3
            if im.width * im.height > tope:
                raise Conflicto(f"La foto es demasiado grande (máximo {tope // 10**6} megapíxeles).")
            escala = min(1, 2048 / max(im.size))
            im.draft("RGB", (int(im.width * escala), int(im.height * escala)))
            if im.mode == "P":
                im = im.convert("RGBA")
            im.thumbnail((2048, 2048))
            ImageOps.exif_transpose(im, in_place=True)
            if im.mode in ("RGBA", "LA"):  # lo transparente queda blanco, no negro
                im = im.convert("RGBA")
                im = PILImage.alpha_composite(PILImage.new("RGBA", im.size, "white"), im)
            im = im.convert("RGB")
            grande = io.BytesIO()
            im.save(grande, "JPEG", quality=88, optimize=True)
            ancho, alto = im.size
            im.thumbnail((480, 480))
            chica = io.BytesIO()
            im.save(chica, "JPEG", quality=78)
    except (OSError, SyntaxError, ValueError, PILImage.DecompressionBombError):
        raise Conflicto("El archivo no es una foto válida (JPG, PNG, WEBP, GIF o BMP).") from None
    sha = hashlib.sha256(grande.getvalue()).hexdigest()
    ruta_foto(carpeta, sha).write_bytes(grande.getvalue())
    ruta_foto(carpeta, sha, chica=True).write_bytes(chica.getvalue())
    return sha, ancho, alto


class Base:
    """Una base SQLite con migraciones. La comparten las publicaciones y los pedidos."""

    def __init__(self, ruta: Path, reloj=None):
        self.ruta = ruta
        self.reloj = reloj or (lambda: datetime.now(timezone.utc))
        with self._conexion() as cx:
            cx.execute("PRAGMA journal_mode=WAL")
        self._migrar()

    def _migraciones(self) -> list[str]:
        raise NotImplementedError

    @contextmanager
    def _conexion(self):
        cx = sqlite3.connect(self.ruta, isolation_level=None, timeout=10)
        cx.row_factory = sqlite3.Row
        try:
            cx.execute("PRAGMA foreign_keys=ON")
            yield cx
        finally:
            cx.close()

    @contextmanager
    def tx(self):
        """Transacción de escritura exclusiva: o se guarda todo o no se guarda nada."""
        with self._conexion() as cx:
            cx.execute("BEGIN IMMEDIATE")
            try:
                yield cx
            except BaseException:
                cx.execute("ROLLBACK")
                raise
            cx.execute("COMMIT")

    def _migrar(self) -> None:
        with self.tx() as cx:
            actual = cx.execute("PRAGMA user_version").fetchone()[0]
            for numero, sql in enumerate(self._migraciones()[actual:], actual + 1):
                for sentencia in _sentencias(sql):
                    cx.execute(sentencia)
                cx.execute(f"PRAGMA user_version={numero}")

    def ahora(self) -> str:
        return iso(self.reloj())


class Almacen(Base):
    def __init__(self, carpeta: Path, tz: ZoneInfo, simulado: bool, reloj=None):
        self.tz, self.simulado = tz, simulado
        self.arrepentirse = ARREPENTIRSE
        self.fotos, self.videos = carpeta / "panel-fotos", carpeta / "panel-videos"
        self.fotos.mkdir(parents=True, exist_ok=True)
        self.videos.mkdir(exist_ok=True)
        # Lo simulado y lo real viven en archivos distintos: nada aprobado en una prueba
        # puede terminar publicado de verdad.
        super().__init__(carpeta / ("panel-simulado.db" if simulado else "panel.db"), reloj)

    def _migraciones(self) -> list[str]:
        return MIGRACIONES

    def _dia(self, momento: str | None) -> "datetime.date":
        """Día (en Honduras) en que saldría; si no tiene fecha o ya pasó, hoy."""
        return max(desde_iso(momento) if momento else self.reloj(), self.reloj()).astimezone(self.tz).date()

    # -- fotos -----------------------------------------------------------------------------

    def guardar_foto(self, datos: bytes, origen: str | None = None) -> str:
        """Guarda una copia propia (JPEG, sin ubicación GPS) con nombre según su contenido.
        Así la foto aprobada es exactamente la que se publica, aunque la bandeja cambie."""
        sha, ancho, alto = escribir_foto(datos, self.fotos)
        with self.tx() as cx:
            cx.execute("INSERT INTO fotos VALUES (?,?,?,?,?,?) ON CONFLICT(sha) DO UPDATE SET "
                       "origen_nombre=coalesce(excluded.origen_nombre, origen_nombre), "
                       "origen_sha=coalesce(excluded.origen_sha, origen_sha)",
                       (sha, ancho, alto, origen, hashlib.sha256(datos).hexdigest() if origen else None,
                        self.ahora()))
        return sha

    def ruta_foto(self, sha: str, chica: bool = False) -> Path:
        return ruta_foto(self.fotos, sha, chica)

    def guardar_video(self, temporal: Path) -> str:
        """`temporal` es un archivo ya completo en la carpeta de videos; queda con nombre según su contenido."""
        with temporal.open("rb") as f:
            cabeza = f.read(12)
            f.seek(0)
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        if cabeza[4:8] != b"ftyp":
            raise Conflicto("El archivo no es un video MP4.")
        tamano = temporal.stat().st_size
        temporal.replace(self.ruta_video(sha))
        with self.tx() as cx:
            cx.execute("INSERT OR IGNORE INTO videos VALUES (?,?,?)", (sha, tamano, self.ahora()))
        return sha

    def ruta_video(self, sha: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise NoExiste("Ese video no existe.")
        return self.videos / f"{sha}.mp4"

    def origenes(self, shas: list[str]) -> list[tuple[str, str]]:
        """(nombre, huella) de los archivos de la bandeja de donde salieron estas fotos."""
        with self._conexion() as cx:
            return [tuple(f) for sha in shas for f in cx.execute(
                "SELECT origen_nombre, origen_sha FROM fotos WHERE sha=? AND origen_nombre IS NOT NULL", (sha,))]

    # -- productos -------------------------------------------------------------------------

    def guardar_producto(self, nombre: str, precio_centavos: int, foto: str | None = None,
                         desde: str | None = None, hasta: str | None = None, activo: bool = True,
                         id: int | None = None, usuario: str = "", es_ejemplo: bool = False) -> int:
        nombre = nombre.strip()[:120]
        if not nombre:
            raise Conflicto("El producto necesita un nombre.")
        if not 0 < precio_centavos < 10**10:
            raise Conflicto("El precio debe ser mayor que cero.")
        if desde and hasta and desde > hasta:
            raise Conflicto("La fecha de inicio está después de la de fin.")
        with self.tx() as cx:
            ahora = self.ahora()
            if id is None:
                id = cx.execute(
                    "INSERT INTO productos (nombre, precio_centavos, foto, vigente_desde, vigente_hasta, activo,"
                    " es_ejemplo, creado, actualizado) VALUES (?,?,?,?,?,?,?,?,?)",
                    (nombre, precio_centavos, foto, desde, hasta, int(activo), int(es_ejemplo), ahora, ahora)
                ).lastrowid
                accion = "Agregó un producto"
            else:
                n = cx.execute(
                    "UPDATE productos SET nombre=?, precio_centavos=?, foto=coalesce(?, foto), vigente_desde=?,"
                    " vigente_hasta=?, activo=?, actualizado=? WHERE id=?",
                    (nombre, precio_centavos, foto, desde, hasta, int(activo), ahora, id)).rowcount
                if not n:
                    raise NoExiste("Ese producto no existe.")
                accion = "Cambió un producto"
            if usuario:
                self._anotar(cx, "persona", usuario, accion,
                             f"{nombre}: {precios.mostrar(precio_centavos)}", ref=("producto", id))
        return id

    def productos(self, solo_activos: bool = False) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute(
                "SELECT * FROM productos" + (" WHERE activo=1" if solo_activos else "") +
                " ORDER BY activo DESC, nombre COLLATE NOCASE")]

    def producto(self, id: int) -> dict:
        with self._conexion() as cx:
            f = cx.execute("SELECT * FROM productos WHERE id=?", (id,)).fetchone()
        if not f:
            raise NoExiste("Ese producto no existe.")
        return dict(f)

    # -- borradores ------------------------------------------------------------------------

    def crear_borrador(self, texto: str, pagina: str, autor: str, fotos: list[str] = (),
                       productos: list[int] = (), programado: datetime | None = None,
                       listo: bool = True, tipo: str = "agente", es_ejemplo: bool = False) -> int:
        with self.tx() as cx:
            return self._crear_borrador(cx, texto, pagina, autor, fotos, productos, programado, listo, tipo, es_ejemplo)

    def _crear_borrador(self, cx, texto, pagina, autor, fotos=(), productos=(), programado=None, listo=True,
                        tipo="agente", es_ejemplo=False, video=None, nota="") -> int:
        ahora = self.ahora()
        id = cx.execute("INSERT INTO borradores (estado, es_ejemplo, creado, actualizado) VALUES (?,?,?,?)",
                        ("pendiente" if listo else "borrador", int(es_ejemplo), ahora, ahora)).lastrowid
        self._guardar_version(cx, id, 1, texto, pagina, autor, fotos, productos, programado, nota, video)
        self._anotar(cx, tipo, autor, "Creó un borrador", _corto(texto), ref=("borrador", id), es_ejemplo=es_ejemplo)
        return id

    def _guardar_version(self, cx, id, version, texto, pagina, autor, fotos, productos, programado, nota="",
                         video: dict | None = None) -> None:
        texto = texto.replace("\r\n", "\n").strip()
        fotos, productos = list(dict.fromkeys(fotos)), list(dict.fromkeys(productos))
        if pagina not in PAGINAS:
            raise Conflicto("Página desconocida: usá 'tocoa' o 'floristeria'.")
        if not texto and not fotos:
            raise Conflicto("El borrador necesita texto o al menos una foto.")
        if len(texto) > MAX_TEXTO:
            raise Conflicto(f"El texto es muy largo (máximo {MAX_TEXTO} caracteres).")
        if len(fotos) > MAX_FOTOS:
            raise Conflicto(f"Máximo {MAX_FOTOS} fotos por publicación.")
        for p in productos:
            if not cx.execute("SELECT 1 FROM productos WHERE id=?", (p,)).fetchone():
                raise Conflicto(f"No existe el producto {p}. Usá listar_productos para ver los números.")
        cx.execute("INSERT INTO borrador_versiones VALUES (?,?,?,?,?,?,?,?)",
                   (id, version, pagina, texto, iso(programado) if programado else None, autor, nota, self.ahora()))
        cx.executemany("INSERT INTO version_fotos VALUES (?,?,?,?)",
                       [(id, version, i, sha) for i, sha in enumerate(fotos)])
        cx.executemany("INSERT INTO version_productos VALUES (?,?,?)", [(id, version, p) for p in productos])
        if video:
            cx.execute("INSERT INTO version_videos VALUES (?,?,?,?)",
                       (id, version, video["sha"], json.dumps(video["frases"], ensure_ascii=False)))

    def _fila(self, cx, id: int) -> sqlite3.Row:
        f = cx.execute("SELECT * FROM borradores WHERE id=?", (id,)).fetchone()
        if not f:
            raise NoExiste(f"No existe el borrador {id}.")
        return f

    def _version(self, cx, id: int, version: int) -> dict:
        v = dict(cx.execute("SELECT * FROM borrador_versiones WHERE borrador_id=? AND version=?",
                            (id, version)).fetchone())
        v["fotos"] = [f[0] for f in cx.execute(
            "SELECT sha FROM version_fotos WHERE borrador_id=? AND version=? ORDER BY orden", (id, version))]
        v["productos"] = [dict(f) for f in cx.execute(
            "SELECT p.* FROM productos p JOIN version_productos v ON v.producto_id=p.id "
            "WHERE v.borrador_id=? AND v.version=? ORDER BY p.id", (id, version))]
        f = cx.execute("SELECT sha, frases FROM version_videos WHERE borrador_id=? AND version=?", (id, version)).fetchone()
        v["video"] = {"sha": f["sha"], "frases": json.loads(f["frases"])} if f else None
        return v

    def _revisar(self, v: dict) -> precios.Revision:
        return precios.revisar(todo_el_texto(v), v["productos"], self._dia(v["programado_para"]), bool(v["fotos"]))

    def _nueva_version(self, cx, fila, desde_estados, hacia: str, **contenido) -> int:
        """El video sigue siendo el de la versión anterior, salvo que se diga otra cosa (`video=None` lo quita)."""
        nueva = fila["version"] + 1
        if "video" not in contenido:
            contenido["video"] = self._version(cx, fila["id"], fila["version"])["video"]
        self._guardar_version(cx, fila["id"], nueva, **contenido)
        # Lo que estuviera en cola con la versión anterior ya no sale.
        cx.execute("UPDATE publicaciones SET estado='cancelado', terminado=? WHERE borrador_id=? AND estado='en_cola'",
                   (self.ahora(), fila["id"]))
        self._mover(cx, fila["id"], desde_estados, hacia, version=nueva)
        return nueva

    def _mover(self, cx, id: int, desde: tuple, hacia: str, version: int | None = None) -> None:
        marcas = ",".join("?" * len(desde))
        n = cx.execute(f"UPDATE borradores SET estado=?, version=coalesce(?, version), actualizado=? "
                       f"WHERE id=? AND estado IN ({marcas})", (hacia, version, self.ahora(), id, *desde)).rowcount
        if n != 1:
            raise Conflicto("El borrador cambió de estado mientras tanto. Actualizá la página.")

    def _exigir_version(self, fila, vista: int) -> None:
        if fila["version"] != vista:
            raise Conflicto(f"El borrador cambió: viste la versión {vista} y ahora va por la {fila['version']}. "
                            "Revisalo de nuevo.")

    def corregir(self, id: int, version_vista: int, autor: str, texto: str, pagina: str, fotos: list[str],
                 productos: list[int], programado: datetime | None, tipo: str = "persona", nota: str = "",
                 con_video: bool = True) -> int:
        """Guarda una versión nueva y la deja pendiente. Cualquier aprobación anterior deja de valer."""
        with self.tx() as cx:
            fila = self._fila(cx, id)
            self._exigir_version(fila, version_vista)
            if fila["estado"] not in CORREGIBLES:
                raise Conflicto(f"No se puede corregir un borrador {fila['estado']}.")
            nueva = self._nueva_version(cx, fila, CORREGIBLES, "pendiente", texto=texto, pagina=pagina, autor=autor,
                                        fotos=fotos, productos=productos, programado=programado, nota=nota,
                                        **({} if con_video else {"video": None}))
            self._anotar(cx, tipo, autor, "Corrigió un borrador", f"Versión {nueva}. {_corto(texto)}",
                         ref=("borrador", id))
        return nueva

    def aprobar(self, id: int, version_vista: int, usuario: str) -> str:
        """Aprueba EXACTAMENTE la versión vista. Un segundo toque no hace nada nuevo."""
        with self.tx() as cx:
            fila = self._fila(cx, id)
            self._exigir_version(fila, version_vista)
            if cx.execute("SELECT 1 FROM aprobaciones WHERE borrador_id=? AND version=? AND decision='aprobado'",
                          (id, version_vista)).fetchone() and fila["estado"] != "rechazado":
                return "ya"
            if fila["estado"] != "pendiente":
                raise Conflicto(f"Solo se aprueba un borrador pendiente; este está {fila['estado']}.")
            v = self._version(cx, id, version_vista)
            revision = self._revisar(v)
            if not revision.ok:
                raise Conflicto("No se puede aprobar todavía. " + " ".join(revision.problemas))
            ahora = self.ahora()
            sale = max(v["programado_para"] or "", iso(self.reloj() + self.arrepentirse))
            cx.execute("INSERT INTO aprobaciones (borrador_id, version, decision, usuario, creado) "
                       "VALUES (?,?,'aprobado',?,?)", (id, version_vista, usuario, ahora))
            cx.execute("INSERT INTO publicaciones (clave, borrador_id, version, pagina, estado, sale, simulado, creado)"
                       " VALUES (?,?,?,?,'en_cola',?,?,?)",
                       (f"{id}:{version_vista}:{v['pagina']}", id, version_vista, v["pagina"], sale,
                        int(self.simulado), ahora))
            self._mover(cx, id, ("pendiente",), "aprobado")
            self._anotar(cx, "persona", usuario, "Aprobó un borrador", f"Versión {version_vista}",
                         ref=("borrador", id))
        return "aprobado"

    def deshacer(self, id: int, version_vista: int, usuario: str) -> int:
        """Se arrepintió de aprobar. Vuelve a pendiente con otro número: hará falta aprobarla de nuevo."""
        with self.tx() as cx:
            fila = self._fila(cx, id)
            self._exigir_version(fila, version_vista)
            if fila["estado"] != "aprobado":
                raise Conflicto("Ya no se puede deshacer: " + ("ya salió." if fila["estado"] == "publicado"
                                                             else f"está en «{fila['estado']}»."))
            nueva = self._copiar(cx, fila, ("aprobado",), usuario, "Se deshizo la aprobación")
            self._anotar(cx, "persona", usuario, "Deshizo una aprobación", ref=("borrador", id))
        return nueva

    def rechazar(self, id: int, version_vista: int, usuario: str, motivo: str = "") -> None:
        with self.tx() as cx:
            fila = self._fila(cx, id)
            self._exigir_version(fila, version_vista)
            if fila["estado"] == "rechazado":
                return
            self._mover(cx, id, ("borrador", "pendiente", "aprobado", "fallido"), "rechazado")
            cx.execute("UPDATE publicaciones SET estado='cancelado', terminado=? WHERE borrador_id=? "
                       "AND estado='en_cola'", (self.ahora(), id))
            cx.execute("INSERT INTO aprobaciones (borrador_id, version, decision, usuario, motivo, creado) "
                       "VALUES (?,?,'rechazado',?,?,?)", (id, version_vista, usuario, motivo.strip()[:500], self.ahora()))
            self._anotar(cx, "persona", usuario, "Rechazó un borrador", motivo.strip()[:200], ref=("borrador", id))

    def _copiar(self, cx, fila, desde: tuple, autor: str, nota: str) -> int:
        """Misma publicación con número de versión nuevo, para que haga falta otra aprobación."""
        v = self._version(cx, fila["id"], fila["version"])
        futuro = v["programado_para"] and v["programado_para"] > self.ahora()
        return self._nueva_version(
            cx, fila, desde, "pendiente", texto=v["texto"], pagina=v["pagina"], autor=autor, fotos=v["fotos"],
            productos=[p["id"] for p in v["productos"]], nota=nota,
            programado=desde_iso(v["programado_para"]) if futuro else None)

    def reintentar(self, id: int, version_vista: int, usuario: str) -> int:
        """Solo para fallidos (Facebook dijo que no). Vuelve a pendiente; no publica solo."""
        with self.tx() as cx:
            fila = self._fila(cx, id)
            self._exigir_version(fila, version_vista)
            if fila["estado"] != "fallido":
                raise Conflicto("Solo se puede volver a intentar un borrador fallido.")
            nueva = self._copiar(cx, fila, ("fallido",), usuario, "Nuevo intento después de un fallo")
            self._anotar(cx, "persona", usuario, "Pidió otro intento", f"Versión {nueva}", ref=("borrador", id))
        return nueva

    def aclarar(self, id: int, version_vista: int, usuario: str, salio: bool) -> None:
        """Una persona miró Facebook y dice qué pasó con una publicación desconocida."""
        with self.tx() as cx:
            fila = self._fila(cx, id)
            self._exigir_version(fila, version_vista)
            estado = "publicado" if salio else "fallido"
            self._mover(cx, id, ("desconocido",), estado)
            cx.execute("UPDATE publicaciones SET estado=?, error=?, terminado=? WHERE borrador_id=? AND version=? "
                       "AND estado='desconocido'",
                       (estado, None if salio else f"{usuario} revisó Facebook y no salió.", self.ahora(), id,
                        version_vista))
            self._anotar(cx, "persona", usuario, "Aclaró una publicación",
                         "Sí salió en Facebook" if salio else "No salió en Facebook", ref=("borrador", id))

    # -- cola de publicación ---------------------------------------------------------------

    def tomar_siguiente(self) -> dict | None:
        """Reserva la próxima publicación que toca. Solo un proceso puede ganarla."""
        with self.tx() as cx:
            while True:
                ahora = self.ahora()
                pub = cx.execute("SELECT * FROM publicaciones WHERE estado='en_cola' AND sale<=? AND simulado=? "
                                 "ORDER BY sale, id LIMIT 1", (ahora, int(self.simulado))).fetchone()
                if not pub:
                    return None
                fila = self._fila(cx, pub["borrador_id"])
                v = self._version(cx, pub["borrador_id"], pub["version"])
                if fila["estado"] != "aprobado" or fila["version"] != pub["version"]:
                    cx.execute("UPDATE publicaciones SET estado='cancelado', terminado=? WHERE id=?",
                               (ahora, pub["id"]))
                    continue
                # La tabla pudo cambiar después de aprobar: se revisa otra vez antes de salir.
                motivos = precios.revisar(todo_el_texto(v), v["productos"], self._dia(None)).problemas
                if self.reloj() - desde_iso(pub["sale"]) > ATRASO_MAXIMO:
                    motivos.append("El servidor estuvo apagado a la hora programada.")
                if motivos:
                    motivo = "Volvió a pendiente: " + " ".join(motivos)
                    self._copiar(cx, fila, ("aprobado",), "Sistema", motivo)
                    self._anotar(cx, "sistema", "Sistema", "Detuvo una publicación", motivo, estado="fallida",
                                 ref=("borrador", fila["id"]))
                    continue
                cx.execute("UPDATE publicaciones SET estado='publicando', iniciado=? WHERE id=?", (ahora, pub["id"]))
                self._mover(cx, fila["id"], ("aprobado",), "publicando")
                return {**dict(pub), "texto": v["texto"], "fotos": v["fotos"], "video": v["video"]}

    def terminar(self, publicacion_id: int, estado: str, post_id: str | None = None, error: str | None = None) -> None:
        assert estado in ("publicado", "fallido", "desconocido")
        with self.tx() as cx:
            pub = cx.execute("SELECT * FROM publicaciones WHERE id=? AND estado='publicando'",
                             (publicacion_id,)).fetchone()
            if not pub:
                return
            cx.execute("UPDATE publicaciones SET estado=?, post_id=?, error=?, terminado=? WHERE id=?",
                       (estado, post_id, (error or "")[:500] or None, self.ahora(), publicacion_id))
            self._mover(cx, pub["borrador_id"], ("publicando",), estado)
            tarea = {"publicado": "Publicó" + (" (simulado)" if pub["simulado"] else ""),
                     "fallido": "No pudo publicar", "desconocido": "Quedó en duda"}[estado]
            self._anotar(cx, "sistema", "Sistema", tarea, error or PAGINAS[pub["pagina"]],
                         estado="terminada" if estado == "publicado" else "fallida",
                         ref=("borrador", pub["borrador_id"]))

    def recuperar(self) -> int:
        """Al arrancar: lo que quedó a medias pudo haber salido, así que queda en desconocido."""
        with self._conexion() as cx:
            medias = [f[0] for f in cx.execute("SELECT id FROM publicaciones WHERE estado='publicando'")]
        for id in medias:
            self.terminar(id, "desconocido", error="El servidor se reinició mientras publicaba. "
                                                   "Revisá en Facebook si salió.")
        return len(medias)

    # -- actividad -------------------------------------------------------------------------

    def _anotar(self, cx, tipo, actor, tarea, detalle="", estado="terminada", ref=(None, None), es_ejemplo=False,
                creado=None) -> int:
        return cx.execute(
            "INSERT INTO actividad (tipo, actor, tarea, detalle, estado, ref_tipo, ref_id, es_ejemplo, creado) "
            "VALUES (?,?,?,?,?,?,?,?,?)", (tipo, actor, tarea, detalle, estado, *ref, int(es_ejemplo),
                                           creado or self.ahora())).lastrowid

    def anotar_agente(self, agente: str, tarea: str, detalle: str, estado: str, borrador_id: int | None) -> int:
        with self.tx() as cx:
            if borrador_id is not None:
                self._fila(cx, borrador_id)
            return self._anotar(cx, "agente", agente, tarea, detalle, estado,
                                ("borrador", borrador_id) if borrador_id else (None, None))

    def actividad(self, limite: int = 100, actor: str | None = None) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute(
                "SELECT * FROM actividad WHERE (?1 IS NULL OR actor=?1) ORDER BY creado DESC, id DESC LIMIT ?2",
                (actor, limite))]

    def actores(self) -> list[str]:
        with self._conexion() as cx:
            return [f[0] for f in cx.execute("SELECT DISTINCT actor FROM actividad ORDER BY tipo, actor")]

    def ultima_por_agente(self) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute(
                "SELECT * FROM (SELECT *, row_number() OVER (PARTITION BY actor ORDER BY creado DESC, id DESC) AS n "
                "FROM actividad WHERE tipo='agente' AND estado='terminada') WHERE n=1 ORDER BY creado DESC")]

    # -- consultas -------------------------------------------------------------------------

    def borrador(self, id: int) -> dict:
        with self._conexion() as cx:
            return self._completo(cx, self._fila(cx, id))

    def _completo(self, cx, fila) -> dict:
        d = {**self._version(cx, fila["id"], fila["version"]), **dict(fila)}
        d["revision"] = self._revisar(d)
        pub = cx.execute("SELECT * FROM publicaciones WHERE borrador_id=? AND version=?",
                         (fila["id"], fila["version"])).fetchone()
        d["publicacion"] = dict(pub) if pub else None
        return d

    def historial(self, id: int) -> tuple[list[dict], list[dict]]:
        with self._conexion() as cx:
            versiones = [self._version(cx, id, f[0]) for f in cx.execute(
                "SELECT version FROM borrador_versiones WHERE borrador_id=? ORDER BY version DESC", (id,))]
            decisiones = [dict(f) for f in cx.execute(
                "SELECT * FROM aprobaciones WHERE borrador_id=? ORDER BY id DESC", (id,))]
        return versiones, decisiones

    def listar(self, estados: tuple = (), limite: int = 100) -> list[dict]:
        with self._conexion() as cx:
            donde = f"WHERE estado IN ({','.join('?' * len(estados))})" if estados else ""
            return [self._completo(cx, f) for f in cx.execute(
                f"SELECT * FROM borradores {donde} ORDER BY actualizado DESC, id DESC LIMIT ?", (*estados, limite))]

    def por_revisar(self) -> list[int]:
        """Lo que espera a una persona, empezando por lo que sale antes."""
        with self._conexion() as cx:
            return [f[0] for f in cx.execute(
                "SELECT b.id FROM borradores b JOIN borrador_versiones v ON v.borrador_id=b.id AND v.version=b.version "
                "WHERE b.estado='pendiente' ORDER BY v.programado_para IS NULL, v.programado_para, b.id")]

    # -- aprendizajes ----------------------------------------------------------------------

    def aprendizajes(self, pagina: str | None = None) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) | {"evidencia": json.loads(f["evidencia"])} for f in cx.execute(
                "SELECT * FROM aprendizajes WHERE ?1 IS NULL OR pagina IS NULL OR pagina=?1 "
                "ORDER BY de_persona DESC, id DESC", (pagina,))]

    def agregar_regla(self, texto: str, pagina: str | None, usuario: str) -> None:
        texto = " ".join(texto.split())[:300]
        if len(texto) < 5 or (pagina and pagina not in PAGINAS):
            raise Conflicto("Escribí la regla con tus palabras.")
        with self.tx() as cx:
            if cx.execute("SELECT count(*) FROM aprendizajes WHERE de_persona=1").fetchone()[0] >= 20:
                raise Conflicto("Ya hay 20 reglas: quitá una antes de agregar otra.")
            cx.execute("INSERT INTO aprendizajes (texto, pagina, autor, de_persona, creado) VALUES (?,?,?,1,?)",
                       (texto, pagina or None, usuario, self.ahora()))
            self._anotar(cx, "persona", usuario, "Agregó una regla para los agentes", texto)

    def quitar_aprendizaje(self, id: int, usuario: str) -> None:
        with self.tx() as cx:
            f = cx.execute("DELETE FROM aprendizajes WHERE id=? RETURNING texto", (id,)).fetchone()
            if f:
                self._anotar(cx, "persona", usuario, "Quitó una regla de los agentes", f["texto"])

    def conteos(self) -> dict[str, int]:
        with self._conexion() as cx:
            return dict(cx.execute("SELECT estado, count(*) FROM borradores GROUP BY estado").fetchall())

    def calendario(self, desde: datetime, hasta: datetime) -> list[dict]:
        """Borradores con fecha entre los dos momentos. La fecha real manda sobre la programada."""
        with self._conexion() as cx:
            filas = cx.execute(
                "SELECT b.*, coalesce(p.terminado, p.sale, v.programado_para) AS cuando FROM borradores b "
                "JOIN borrador_versiones v ON v.borrador_id=b.id AND v.version=b.version "
                "LEFT JOIN publicaciones p ON p.borrador_id=b.id AND p.version=b.version "
                "WHERE b.estado<>'rechazado' AND cuando>=? AND cuando<? ORDER BY cuando",
                (iso(desde), iso(hasta))).fetchall()
            return [self._completo(cx, f) for f in filas]

    # -- resultados de Facebook ------------------------------------------------------------

    def posts_con_foto(self, ids: list[str]) -> set[str]:
        with self._conexion() as cx:
            return {f[0] for f in cx.execute(
                f"SELECT id FROM posts WHERE foto IS NOT NULL AND id IN ({','.join('?' * len(ids))})", ids)}

    def guardar_posts(self, pagina: str, posts: list[dict]) -> None:
        """Guarda la última medición. Un número que Facebook no dio esta vez no borra el que ya había."""
        with self.tx() as cx:
            for p in posts:
                # Los videos se publican con el número del video, distinto al de la publicación.
                pub = cx.execute(
                    f"SELECT id FROM publicaciones WHERE pagina=? AND simulado=0 AND post_id IN ({','.join('?' * (1 + len(p['otros_ids'])))})",
                    (pagina, p["id"], *p["otros_ids"])).fetchone()
                cx.execute(
                    "INSERT INTO posts VALUES (:id,:pagina,:texto,:enlace,:foto,:publicado,:medido,:alcance,:reacciones,"
                    ":comentarios,:compartidos,:pub) ON CONFLICT(id) DO UPDATE SET texto=excluded.texto, "
                    "enlace=excluded.enlace, foto=coalesce(excluded.foto, foto), medido=excluded.medido, "
                    "alcance=coalesce(excluded.alcance, alcance), reacciones=coalesce(excluded.reacciones, reacciones), "
                    "comentarios=coalesce(excluded.comentarios, comentarios), "
                    "compartidos=coalesce(excluded.compartidos, compartidos), "
                    "publicacion_id=coalesce(excluded.publicacion_id, publicacion_id)",
                    {k: p[k] for k in ("id", "enlace", "foto", "alcance", "reacciones", "comentarios", "compartidos")}
                    | {"pagina": pagina, "texto": p["texto"][:2000], "publicado": iso(p["publicado"]),
                       "medido": self.ahora(), "pub": pub and pub["id"]})

    def anotar_medicion(self, falla: str) -> None:
        with self.tx() as cx:
            cx.execute("INSERT OR REPLACE INTO ajustes VALUES ('medicion', ?)",
                       (json.dumps({"cuando": self.ahora(), "falla": falla[:600]}, ensure_ascii=False),))

    def medicion(self) -> dict | None:
        with self._conexion() as cx:
            f = cx.execute("SELECT valor FROM ajustes WHERE clave='medicion'").fetchone()
            return json.loads(f["valor"]) if f else None

    def resultados(self) -> list[dict]:
        """Lo que salió, con sus últimos números. En modo de prueba, los de ejemplo."""
        with self._conexion() as cx:
            if not self.simulado:
                return [dict(f) for f in cx.execute(
                    "SELECT t.pagina, t.texto, t.enlace, coalesce(t.foto, (SELECT sha FROM version_fotos f WHERE "
                    " f.borrador_id=p.borrador_id AND f.version=p.version ORDER BY orden LIMIT 1)) AS foto, "
                    "t.publicado AS terminado, t.medido, t.alcance, t.reacciones, t.comentarios, t.compartidos, "
                    "p.borrador_id, 0 AS es_ejemplo, 0 AS simulado FROM posts t LEFT JOIN publicaciones p "
                    "ON p.id=t.publicacion_id UNION ALL "
                    "SELECT p.pagina, v.texto, NULL, (SELECT sha FROM version_fotos f WHERE f.borrador_id=p.borrador_id "
                    " AND f.version=p.version ORDER BY orden LIMIT 1), p.terminado, NULL, NULL, NULL, NULL, NULL, "
                    "p.borrador_id, 0, 0 FROM publicaciones p JOIN borrador_versiones v ON v.borrador_id=p.borrador_id "
                    "AND v.version=p.version WHERE p.estado='publicado' AND p.id NOT IN "
                    "(SELECT publicacion_id FROM posts WHERE publicacion_id IS NOT NULL) "
                    "ORDER BY terminado DESC LIMIT 100")]
            return [dict(f) for f in cx.execute(
                "SELECT p.*, v.texto, b.es_ejemplo, r.alcance, r.reacciones, r.comentarios, r.compartidos, r.medido,"
                " (SELECT sha FROM version_fotos f WHERE f.borrador_id=p.borrador_id AND f.version=p.version"
                "  ORDER BY orden LIMIT 1) AS foto FROM publicaciones p JOIN borradores b ON b.id=p.borrador_id "
                "JOIN borrador_versiones v ON v.borrador_id=p.borrador_id AND v.version=p.version "
                "LEFT JOIN resultados r ON r.id=(SELECT id FROM resultados WHERE publicacion_id=p.id "
                "ORDER BY medido DESC LIMIT 1) WHERE p.estado='publicado' ORDER BY p.terminado DESC LIMIT 100")]


def todo_el_texto(v: dict) -> str:
    """El texto y lo que se lee en el video: los precios se revisan en los dos."""
    return "\n".join([v["texto"], *(v["video"]["frases"] if v.get("video") else [])])


def _corto(texto: str, n: int = 90) -> str:
    plano = " ".join(texto.split())
    return plano if len(plano) <= n else plano[:n - 1] + "…"


def _sentencias(sql: str):
    """Separa el SQL respetando los triggers. (executescript haría COMMIT a mitad de la migración.)"""
    pendiente = ""
    for linea in sql.splitlines(keepends=True):
        pendiente += linea
        if sqlite3.complete_statement(pendiente):
            yield pendiente
            pendiente = ""
