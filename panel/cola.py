"""La cola de trabajo diario. El servidor reparte; cada agente toma lo suyo, lo entrega y se va.

    investigar → escribir (una por página) → imagen → criticar → «Por aprobar» → una persona
                                                                       └→ video (uno al día, aparte)
    los lunes: analizar lo que la persona aprobó, corrigió y rechazó

Los agentes no se hablan entre ellos ni deciden quién sigue. Si uno falla o no aparece, la cadena sigue
sin él hasta donde se pueda, y queda avisado en el panel. Nada de aquí aprueba ni publica.
"""

from __future__ import annotations

import hashlib
import json
import secrets
from datetime import date, time, timedelta
from urllib.parse import urlsplit, urlunsplit

from . import precios
from .chats import AREAS, CLASES, Chats
from .datos import DIAS_LARGOS, PAGINAS, Almacen, Conflicto, desde_iso, iso
from .pedidos import TIPOS

ROLES = {  # rol: (nombre, tipo de tarea, qué hace)
    "investigador": ("Investigador", "investigar", "Busca ideas y tendencias, con enlace y cita."),
    "redactor": ("Redactor", "escribir", "Elige la idea, escribe el texto y pide la imagen."),
    "imagenes": ("Imágenes", "imagen", "Hace la imagen que pidió el redactor."),
    "critico": ("Crítico", "criticar", "Busca errores antes de que te llegue a vos."),
    "video": ("Video", "video", "Arma un video corto con la foto y el texto ya revisados. Es un programa, no una IA."),
    "analista": ("Analista", "analizar", "Los lunes mira qué aprobaste, corregiste y rechazaste, y saca reglas."),
    "atencion": ("Atención", "atender", "Lee los chats de WhatsApp: primero aprende cómo trabajan y después propone. No contesta."),
}
OPCIONALES = ("video", "analista", "atencion")  # sin dirección no se les crea trabajo; el resto sigue igual
NOMBRE_TIPO = {"investigar": "Investigar", "escribir": "Escribir", "imagen": "Hacer imagen", "criticar": "Revisar",
               "video": "Hacer video", "analizar": "Sacar aprendizajes", "atender": "Leer chats"}
ROL_DE = {tipo: rol for rol, (_, tipo, _) in ROLES.items()}
DESDE, HASTA = time(4, 50), time(18, 0)   # a qué horas (Honduras) se crean las tareas del día
RESERVA = timedelta(minutes=45)           # tiempo para entregar una tarea tomada
ESPERA = timedelta(hours=2)               # tiempo para que alguien la tome
ESPERA_VIDEO = timedelta(hours=8)         # su programa pasa pocas veces al día
MAX_INTENTOS = 2
MAX_VUELTAS = 2                           # correcciones pedidas por el crítico; después decide la persona
MEMORIA = timedelta(days=90)
MAX_LECTURAS = 60                         # tandas de chats al día
MAX_FRASE = 60                            # lo que se alcanza a leer en unos segundos de video
DECISIONES_MINIMAS = 8                    # con menos, cualquier «aprendizaje» es casualidad
MIRAR = timedelta(days=28)


def nombre(rol: str) -> str:
    return {"imagenes": "Agente de imágenes", "video": "Agente de video",
            "atencion": "Agente de atención"}.get(rol) or f"Agente {ROLES[rol][0].lower()}"


def limpiar_url(url: str) -> str:
    """Quita lo que cambia entre dos enlaces a lo mismo (www, ?utm=…, #…). Rechaza lo que no sea web."""
    try:
        p = urlsplit(url.strip())
        host = (p.hostname or "").removeprefix("www.")
    except ValueError:
        host = ""
    if not host or "." not in host or p.scheme not in ("http", "https"):
        raise Conflicto(f"El enlace no es válido: {url[:80]!r}. Usá la dirección completa de la página que abriste.")
    consulta = "&".join(x for x in p.query.split("&")
                        if x and not x.lower().startswith(("utm_", "fbclid", "igsh", "si=", "gclid")))
    return urlunsplit(("https", host, p.path.rstrip("/"), consulta, ""))


class Cola:
    def __init__(self, almacen: Almacen, chats: Chats | None = None):
        self.a, self.chats = almacen, chats

    # -- direcciones de los agentes --------------------------------------------------------

    def nueva_direccion(self, rol: str, usuario: str) -> str:
        """Devuelve el código una sola vez. El anterior de ese agente deja de servir."""
        self._existe(rol)
        token = secrets.token_urlsafe(32)
        with self.a.tx() as cx:
            cx.execute("INSERT OR REPLACE INTO direcciones (rol, token_sha, creado) VALUES (?,?,?)",
                       (rol, _huella(token), self.a.ahora()))
            self.a._anotar(cx, "persona", usuario, f"Creó la dirección del {nombre(rol).lower()}")
        return token

    def quitar_direccion(self, rol: str, usuario: str) -> None:
        self._existe(rol)
        with self.a.tx() as cx:
            if cx.execute("DELETE FROM direcciones WHERE rol=?", (rol,)).rowcount:
                self.a._anotar(cx, "persona", usuario, f"Quitó la dirección del {nombre(rol).lower()}")

    def rol_de(self, token: str) -> str | None:
        with self.a._conexion() as cx:
            f = cx.execute("SELECT rol FROM direcciones WHERE token_sha=?", (_huella(token),)).fetchone()
        return f["rol"] if f and f["rol"] in ROLES else None

    def direcciones(self) -> dict[str, dict]:
        with self.a._conexion() as cx:
            return {f["rol"]: dict(f) for f in cx.execute("SELECT rol, creado, visto FROM direcciones")}

    @staticmethod
    def _existe(rol: str) -> None:
        if rol not in ROLES:
            raise Conflicto("Ese agente no existe.")

    # -- encender y crear el día -----------------------------------------------------------

    def encendida(self) -> bool:
        with self.a._conexion() as cx:
            return self._encendida(cx)

    @staticmethod
    def _encendida(cx) -> bool:
        f = cx.execute("SELECT valor FROM ajustes WHERE clave='diario'").fetchone()
        return bool(f and f["valor"] == "1")

    def encender(self, si: bool, usuario: str) -> None:
        with self.a.tx() as cx:
            cx.execute("INSERT OR REPLACE INTO ajustes VALUES ('diario', ?)", ("1" if si else "0",))
            self.a._anotar(cx, "persona", usuario, "Encendió el trabajo diario" if si else "Apagó el trabajo diario")

    def hoy(self) -> str:
        return self.a.reloj().astimezone(self.a.tz).date().isoformat()

    def crear_hoy(self, usuario: str) -> bool:
        """A mano, para probar. False si las de hoy ya existen."""
        with self.a.tx() as cx:
            creada = self._crear(cx, self.hoy(), "investigar")
            if creada:
                self.a._anotar(cx, "persona", usuario, "Creó las tareas de hoy")
        return creada

    def _crear(self, cx, dia: str, tipo: str, pagina: str | None = None, vuelta: int = 0,
               borrador_id: int | None = None, version: int | None = None, **entrada) -> bool:
        ahora = self.a.ahora()
        return cx.execute(
            "INSERT OR IGNORE INTO tareas (clave, dia, tipo, pagina, vuelta, borrador_id, version, entrada, limite,"
            " creado, actualizado) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (f"{dia}:{tipo}:{pagina or ''}:{vuelta}", dia, tipo, pagina, vuelta, borrador_id, version,
             _json(entrada), iso(self.a.reloj() + (ESPERA_VIDEO if tipo == "video" else ESPERA)), ahora, ahora)).rowcount == 1

    def vuelta(self) -> None:
        """La corre el servidor cada pocos segundos: crea el día y cierra lo que se quedó sin hacer."""
        with self.a.tx() as cx:
            local = self.a.reloj().astimezone(self.a.tz)
            if self._encendida(cx) and DESDE <= local.time() < HASTA:
                self._crear(cx, local.date().isoformat(), "investigar")
                if local.weekday() == 0 and self._tiene_direccion(cx, "analista") and self._ya_hay_que_analizar(cx):
                    self._crear(cx, local.date().isoformat(), "analizar")
            for t in cx.execute("SELECT * FROM tareas WHERE estado IN ('lista','reservada') AND limite<=? ORDER BY id",
                                (self.a.ahora(),)).fetchall():
                if not self._vigente(cx, t):
                    continue
                if t["estado"] == "lista":
                    self._fallo(cx, t, "Ningún agente la tomó a tiempo.")
                elif t["intentos"] < MAX_INTENTOS:
                    self._poner(cx, t, "lista", error="El agente la tomó y no la entregó.",
                                limite=iso(self.a.reloj() + ESPERA))
                else:
                    self._fallo(cx, t, f"Se tomó {t['intentos']} veces y nunca se entregó.")

    @staticmethod
    def _tiene_direccion(cx, rol: str) -> bool:
        return cx.execute("SELECT 1 FROM direcciones WHERE rol=?", (rol,)).fetchone() is not None

    def _ya_hay_que_analizar(self, cx) -> bool:
        return len(self._decisiones(cx)) >= DECISIONES_MINIMAS

    # -- estados ---------------------------------------------------------------------------

    def _poner(self, cx, t, estado: str, **campos) -> None:
        campos |= {"estado": estado, "actualizado": self.a.ahora()}
        cx.execute(f"UPDATE tareas SET {', '.join(f'{k}=?' for k in campos)} WHERE id=?", (*campos.values(), t["id"]))

    def _vigente(self, cx, t) -> bool:
        """Si una persona ya corrigió, aprobó o rechazó el borrador, la tarea sobra."""
        if t["tipo"] == "video":
            motivo = self._sobra_video(cx, t)
            if motivo:
                self._poner(cx, t, "cancelada", error=motivo)
            return not motivo
        if t["borrador_id"] is None:
            return True
        b = cx.execute("SELECT estado, version FROM borradores WHERE id=?", (t["borrador_id"],)).fetchone()
        if b["estado"] == "borrador" and b["version"] == t["version"]:
            return True
        self._poner(cx, t, "cancelada", error="Una persona se encargó del borrador.")
        return False

    def _sobra_video(self, cx, t) -> str:
        """El video sale de una publicación: si la persona la cambió o la rechazó, ya no sirve."""
        origen = json.loads(t["entrada"])
        b = self.a._fila(cx, origen["origen"])
        if b["estado"] == "rechazado":
            return "Rechazaste la publicación de donde salía."
        return "Corregiste la publicación de donde salía." if self._texto_en(cx, b["id"], b["version"]) != \
            self._texto_en(cx, b["id"], origen["de_version"]) else ""

    @staticmethod
    def _texto_en(cx, id: int, version: int) -> str:
        return cx.execute("SELECT texto FROM borrador_versiones WHERE borrador_id=? AND version=?", (id, version)).fetchone()[0]

    def _fallo(self, cx, t, motivo: str) -> None:
        """Cierra la tarea y sigue sin ella: una pieza hecha a medias igual le llega a la persona."""
        self._poner(cx, t, "fallida", error=motivo)
        self.a._anotar(cx, "sistema", "Sistema", f"Falló: {NOMBRE_TIPO[t['tipo']].lower()}", motivo, estado="fallida",
                       ref=("borrador", t["borrador_id"]) if t["borrador_id"] else (None, None))
        if t["borrador_id"] is None:
            if t["tipo"] == "investigar" and t["dia"] == self.hoy():
                self._crear_escribir(cx, t["dia"])
        elif t["tipo"] != "imagen" or t["vuelta"] or t["dia"] != self.hoy():
            self._a_la_persona(cx, t["borrador_id"])
        else:  # sin imagen, pero el texto todavía se puede revisar
            self._crear(cx, t["dia"], "criticar", t["pagina"], t["vuelta"], t["borrador_id"], t["version"])

    def _crear_escribir(self, cx, dia: str) -> None:
        for pagina in PAGINAS:
            self._crear(cx, dia, "escribir", pagina)

    def _a_la_persona(self, cx, borrador_id: int) -> None:
        self.a._mover(cx, borrador_id, ("borrador",), "pendiente")
        self._crear_video(cx, borrador_id)

    def _crear_video(self, cx, borrador_id: int) -> None:
        """Un video al día, un día para cada página. Va aparte: si falla, la publicación con foto ya llegó."""
        b = self.a._version(cx, borrador_id, self.a._fila(cx, borrador_id)["version"])
        dia = self.hoy()
        toca = list(PAGINAS)[date.fromisoformat(dia).toordinal() % len(PAGINAS)]
        f = cx.execute("SELECT salida FROM tareas WHERE borrador_id=? AND tipo='escribir' AND estado='hecha' "
                       "ORDER BY id DESC LIMIT 1", (borrador_id,)).fetchone()
        frases = json.loads(f["salida"]).get("frases_video") if f else None
        if b["pagina"] == toca and b["fotos"] and frases and self._tiene_direccion(cx, "video"):
            self._crear(cx, dia, "video", toca, origen=borrador_id, de_version=b["version"], frases=frases)

    # -- lo que hacen los agentes ----------------------------------------------------------

    def tomar(self, rol: str) -> dict | None:
        """La próxima tarea de ese agente. Si ya tenía una sin entregar, le devuelve la misma."""
        tipo = ROLES[rol][1]
        if tipo == "atender":
            self._crear_lectura()
        with self.a.tx() as cx:
            cx.execute("UPDATE direcciones SET visto=? WHERE rol=?", (self.a.ahora(), rol))
            for t in cx.execute("SELECT * FROM tareas WHERE tipo=? AND estado IN ('reservada','lista') AND limite>? "
                                "ORDER BY estado DESC, vuelta DESC, id", (tipo, self.a.ahora())).fetchall():
                if not self._vigente(cx, t):
                    continue
                if t["estado"] == "lista":
                    self._poner(cx, t, "reservada", intentos=t["intentos"] + 1, error=None,
                                limite=iso(self.a.reloj() + RESERVA))
                return self._encargo(cx, t)
        return None

    def _crear_lectura(self) -> None:
        """Los chats no esperan al trabajo diario: hay tarea cuando el agente llega y hay algo sin leer."""
        lote = self.chats.armar_lectura() if self.chats else []
        with self.a.tx() as cx:
            if lote and not cx.execute("SELECT 1 FROM tareas WHERE tipo='atender' AND estado IN ('lista','reservada')").fetchone():
                parte = cx.execute("SELECT count(*) FROM tareas WHERE tipo='atender' AND dia=?", (self.hoy(),)).fetchone()[0]
                if parte < MAX_LECTURAS:
                    self._crear(cx, self.hoy(), "atender", None, parte, lote=lote)

    def _encargo_chats(self, lote: list[dict]) -> dict:
        ahora = self.a.reloj().astimezone(self.a.tz)
        lectura = self.chats.lectura(lote)
        return {"hoy": f"{DIAS_LARGOS[ahora.weekday()]} {ahora:%Y-%m-%d, %H:%M}",
                "datos_por_tipo_de_pedido": {k: {c.clave: c.nombre for c in v[2]} for k, v in TIPOS.items()},
                "clases_de_idea": CLASES, "areas_de_costumbre": AREAS, "chats": lectura["chats"], "fotos_chats": lectura["fotos"], **self.chats.ideas_para_agente()}

    def _encargo(self, cx, t) -> dict:
        """Todo lo que el agente necesita saber, leído en el momento."""
        d = {"tarea_id": t["id"], "tipo": t["tipo"], "dia": t["dia"]}
        entrada = json.loads(t["entrada"])
        if t["tipo"] == "investigar":
            return d | {"paginas": PAGINAS, "aprendizajes": self._reglas(None)}
        if t["tipo"] == "analizar":
            return d | {"paginas": PAGINAS, "decisiones": self._decisiones(cx), "resultados": self._medidas(cx),
                        "en_facebook": {p: self._en_facebook(cx, p) for p in PAGINAS}, "aprendizajes_actuales": self._reglas(None)}
        if t["tipo"] == "atender":
            return d | self._encargo_chats(entrada["lote"])
        if t["tipo"] == "video":
            v = self.a._version(cx, entrada["origen"], entrada["de_version"])
            return d | {"pagina": t["pagina"], "nombre_pagina": PAGINAS[t["pagina"]], "frases": entrada["frases"],
                        "fotos": v["fotos"]}
        d |= {"pagina": t["pagina"], "nombre_pagina": PAGINAS[t["pagina"]], "correccion_numero": t["vuelta"]}
        b = self.a._version(cx, t["borrador_id"], t["version"]) if t["borrador_id"] else None
        if t["tipo"] == "escribir":
            d["productos"] = [_producto(p) for p in cx.execute(
                "SELECT * FROM productos WHERE activo=1 AND es_ejemplo=0 ORDER BY nombre")]
            d["hallazgos_de_la_web"] = [dict(f) for f in cx.execute(
                "SELECT h.id, h.titulo, h.url, h.cita, h.idea, h.publicado_en FROM hallazgos h JOIN tareas t "
                "ON t.id=h.tarea_id WHERE t.dia=? AND h.pagina=?", (t["dia"], t["pagina"]))]
            d["ultimos_textos"] = [f[0] for f in cx.execute(
                "SELECT v.texto FROM borradores b JOIN borrador_versiones v ON v.borrador_id=b.id AND "
                "v.version=b.version WHERE v.pagina=? AND b.es_ejemplo=0 AND b.id IS NOT ? ORDER BY b.id DESC LIMIT 12",
                (t["pagina"], t["borrador_id"]))]
            d["aprendizajes"] = self._reglas(t["pagina"])
            d["en_facebook"] = self._en_facebook(cx, t["pagina"])
            d["por_whatsapp"] = self.chats.para_redactor() if self.chats else {}
            d["rechazos_recientes"] = [f[0] for f in cx.execute(
                "SELECT a.motivo FROM aprobaciones a JOIN borrador_versiones v ON v.borrador_id=a.borrador_id AND "
                "v.version=a.version WHERE a.decision='rechazado' AND a.motivo<>'' AND v.pagina=? "
                "ORDER BY a.id DESC LIMIT 8", (t["pagina"],))]
        if b:
            d |= {"texto": b["texto"], "productos_ligados": [_producto(p) for p in b["productos"]],
                  "fotos": b["fotos"] if t["tipo"] != "escribir" else [],
                  "frases_video": self._frases(cx, t["borrador_id"]),
                  "fotos_producto": [p["foto"] for p in b["productos"] if p["foto"]] if t["tipo"] != "escribir" else []}
        return d | entrada

    @staticmethod
    def _frases(cx, borrador_id: int) -> list[str]:
        f = cx.execute("SELECT salida FROM tareas WHERE borrador_id=? AND tipo='escribir' AND estado='hecha' "
                       "ORDER BY id DESC LIMIT 1", (borrador_id,)).fetchone()
        return json.loads(f["salida"]).get("frases_video", []) if f else []

    def _reglas(self, pagina: str | None) -> list[str]:
        return [x["texto"] + (f" (solo {x['pagina']})" if x["pagina"] and not pagina else "")
                for x in self.a.aprendizajes(pagina)]

    def _decisiones(self, cx) -> list[dict]:
        """Qué hizo la persona con cada propuesta en las últimas semanas."""
        filas = cx.execute(
            "SELECT b.id, b.version, v.pagina, v.texto, v.autor, a.decision, a.motivo, a.creado, a.version AS vista "
            "FROM aprobaciones a JOIN borradores b ON b.id=a.borrador_id JOIN borrador_versiones v "
            "ON v.borrador_id=a.borrador_id AND v.version=a.version WHERE a.creado>=? AND b.es_ejemplo=0 AND a.id=("
            "SELECT max(id) FROM aprobaciones WHERE borrador_id=b.id) ORDER BY a.id DESC LIMIT 60",
            (iso(self.a.reloj() - MIRAR),)).fetchall()
        r = []
        for f in filas:
            x = {"borrador": f["id"], "pagina": f["pagina"], "decision": f["decision"], "motivo": f["motivo"],
                 "texto": f["texto"][:600]}
            # Lo que la persona cambió a mano enseña más que un sí o un no.
            de_agente = cx.execute(
                "SELECT texto FROM borrador_versiones WHERE borrador_id=? AND version<? AND autor LIKE 'Agente%' "
                "ORDER BY version DESC LIMIT 1", (f["id"], f["vista"])).fetchone()
            if de_agente and not f["autor"].startswith("Agente") and de_agente["texto"] != f["texto"]:
                x["antes_de_la_correccion"] = de_agente["texto"][:600]
            r.append(x)
        return r

    def _medidas(self, cx) -> list[dict]:
        """Lo que salió del panel y ya tiene números de Facebook."""
        return [dict(f) for f in cx.execute(
            "SELECT p.borrador_id AS borrador, p.pagina, t.alcance, t.reacciones, t.comentarios, t.compartidos "
            "FROM posts t JOIN publicaciones p ON p.id=t.publicacion_id WHERE t.publicado>=? "
            "ORDER BY t.publicado DESC LIMIT 60", (iso(self.a.reloj() - MIRAR),))]

    def _en_facebook(self, cx, pagina: str) -> dict:
        """Las que mejor y peor les fue, salgan de donde salgan. Lo de menos de 2 días todavía está sumando."""
        filas = [dict(f) for f in cx.execute(
            "SELECT texto, alcance, reacciones, comentarios, compartidos FROM posts WHERE pagina=? AND alcance IS NOT NULL "
            "AND publicado BETWEEN ? AND ? ORDER BY alcance DESC", (
                pagina, iso(self.a.reloj() - timedelta(days=90)), iso(self.a.reloj() - timedelta(days=2))))]
        for f in filas:
            f["texto"] = f["texto"][:300]
        return {"medidas": len(filas), "mejores": filas[:5], "peores": filas[-3:]} if len(filas) >= 8 else {}

    def _abrir(self, cx, rol: str, tarea_id: int):
        """La tarea lista para entregar, o None si ya estaba entregada (repetir no hace nada)."""
        t = cx.execute("SELECT * FROM tareas WHERE id=? AND tipo=?", (tarea_id, ROLES[rol][1])).fetchone()
        if not t:
            raise Conflicto(f"No tenés una tarea {tarea_id}. Usá tomar_tarea.")
        if t["estado"] == "hecha":
            return None
        if t["estado"] in ("fallida", "cancelada") or t["intentos"] == 0:
            raise Conflicto(f"La tarea {tarea_id} ya no se puede entregar: "
                            f"{t['error'] or 'primero hay que tomarla con tomar_tarea.'}")
        return t

    def _exigir_vigente(self, cx, t) -> None:
        b = t["borrador_id"] and cx.execute("SELECT estado, version FROM borradores WHERE id=?",
                                            (t["borrador_id"],)).fetchone()
        if b and (b["estado"] != "borrador" or b["version"] != t["version"]):
            raise Conflicto("Una persona ya se encargó de ese borrador. No hace falta entregar nada.")

    def _cerrar(self, cx, t, rol: str, detalle: str, borrador_id: int | None = None, **salida) -> None:
        id = borrador_id or t["borrador_id"]
        self._poner(cx, t, "hecha", salida=_json(salida), error=None, borrador_id=id)
        self.a._anotar(cx, "agente", nombre(rol), f"Terminó: {NOMBRE_TIPO[t['tipo']].lower()}", detalle,
                       ref=("borrador", id) if id else (None, None))

    def comprobar(self, rol: str, tarea_id: int) -> bool:
        """Antes de bajar archivos. False si ya estaba entregada."""
        with self.a._conexion() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if t:
                self._exigir_vigente(cx, t)
            return t is not None

    def fotos_de(self, rol: str, tarea_id: int) -> list[str]:
        with self.a._conexion() as cx:
            t = self._abrir(cx, rol, tarea_id)
            return self._encargo(cx, t)["fotos"] if t else []

    def fallar(self, rol: str, tarea_id: int, motivo: str) -> None:
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if t and self._vigente(cx, t):
                self._fallo(cx, t, f"{nombre(rol)}: {motivo.strip()[:300]}")

    def hallazgos(self) -> list[dict]:
        with self.a._conexion() as cx:
            return [dict(f) for f in cx.execute(
                "SELECT titulo, url, pagina, substr(creado, 1, 10) AS dia FROM hallazgos WHERE creado>=? "
                "ORDER BY id DESC LIMIT 150", (iso(self.a.reloj() - MEMORIA),))]

    def entregar_investigacion(self, rol: str, tarea_id: int, fuentes: list[dict], hallazgos: list[dict]) -> str:
        if not any(f["estado"] in ("ok", "vacia") for f in fuentes):
            raise Conflicto("No pudiste mirar ninguna fuente. Eso no es «no hay nada nuevo»: usá fallar_tarea.")
        if len(hallazgos) > 3:
            raise Conflicto("Máximo 3 hallazgos: dejá los mejores.")
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            repetidos, limite = 0, iso(self.a.reloj() - MEMORIA)
            for x in hallazgos:
                url = limpiar_url(x["url"])
                if x["publicado_en"]:
                    try:
                        if date.fromisoformat(x["publicado_en"]).isoformat() > self.hoy():
                            raise ValueError
                    except ValueError:
                        raise Conflicto("publicado_en va como AAAA-MM-DD y no puede ser futura. Si no sabés la "
                                        "fecha, dejalo vacío; no la inventés.") from None
                if cx.execute("SELECT 1 FROM hallazgos WHERE url=? AND creado>=?", (url, limite)).fetchone():
                    repetidos += 1
                    continue
                cx.execute("INSERT INTO hallazgos (tarea_id, titulo, url, cita, idea, pagina, publicado_en, creado)"
                           " VALUES (?,?,?,?,?,?,?,?)", (t["id"], x["titulo"], url, x["cita"], x["idea"], x["pagina"],
                                                         x["publicado_en"] or None, self.a.ahora()))
            nuevos = len(hallazgos) - repetidos
            caidas = [f["nombre"] for f in fuentes if f["estado"] in ("bloqueada", "error")]
            detalle = f"{nuevos} ideas nuevas" + (f". No pudo mirar: {', '.join(caidas)}"[:300] if caidas else "")
            self._cerrar(cx, t, rol, detalle, fuentes=fuentes, nuevos=nuevos, repetidos=repetidos)
            if t["dia"] == self.hoy():
                self._crear_escribir(cx, t["dia"])
        return f"Entregado: {nuevos} nuevos, {repetidos} repetidos que no se guardaron."

    def entregar_lectura(self, rol: str, tarea_id: int, chats: list[dict], ideas: list[dict], costumbres: list[dict] = ()) -> str:
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            # Van en dos bases: primero se guarda la lectura, que repetida no hace nada, y después se cierra la tarea.
            r = self.chats.guardar_lectura(t["id"], json.loads(t["entrada"])["lote"], chats, ideas, costumbres)
            self._cerrar(cx, t, rol, f"{len(chats)} chats leídos")
        return r

    def entregar_texto(self, rol: str, tarea_id: int, texto: str, encargo_imagen: str, productos: list[int],
                       frases_video: list[str] = ()) -> str:
        frases = [f for f in (" ".join(x.split()) for x in frases_video) if f]
        if len(frases) > 4 or any(len(f) > MAX_FRASE for f in frases):
            raise Conflicto(f"En frases_video van de 2 a 4 frases de hasta {MAX_FRASE} letras.")
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            self._exigir_vigente(cx, t)
            fila = self.a._fila(cx, t["borrador_id"]) if t["borrador_id"] else None
            if fila is None:
                id, version = self.a._crear_borrador(cx, texto, t["pagina"], nombre(rol), productos=productos,
                                                     listo=False), 1
            else:
                id = fila["id"]
                version = self.a._nueva_version(
                    cx, fila, ("borrador",), "borrador", texto=texto, pagina=t["pagina"], autor=nombre(rol),
                    fotos=self.a._version(cx, id, fila["version"])["fotos"], productos=productos, programado=None,
                    nota="Corregido por pedido del crítico")
            # El precio lo compara el código, no una IA. Si está mal, no se guarda nada y el agente corrige.
            v = self.a._version(cx, id, version)
            problemas = precios.revisar("\n".join([v["texto"], *frases]), v["productos"], self.a._dia(None), True).problemas
            if problemas:
                raise Conflicto("No se guardó. " + " ".join(problemas))
            self._cerrar(cx, t, rol, " ".join(texto.split())[:90], id, encargo_imagen=encargo_imagen,
                         frases_video=frases)
            if fila is None:
                self._crear(cx, t["dia"], "imagen", t["pagina"], 0, id, version, encargo_imagen=encargo_imagen)
            else:
                self._crear(cx, t["dia"], "criticar", t["pagina"], t["vuelta"], id, version)
        return f"Entregado: borrador {id}. Sigue el próximo agente."

    def entregar_imagen(self, rol: str, tarea_id: int, fotos: list[str]) -> str:
        if not fotos:
            raise Conflicto("Falta la imagen.")
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            self._exigir_vigente(cx, t)
            v = self.a._version(cx, t["borrador_id"], t["version"])
            version = self.a._nueva_version(
                cx, self.a._fila(cx, t["borrador_id"]), ("borrador",), "borrador", texto=v["texto"],
                pagina=v["pagina"], autor=nombre(rol), fotos=fotos, productos=[p["id"] for p in v["productos"]],
                programado=None, nota="Con la imagen" if t["vuelta"] == 0 else "Imagen corregida")
            self._cerrar(cx, t, rol, f"{len(fotos)} {'imagen' if len(fotos) == 1 else 'imágenes'}")
            self._crear(cx, t["dia"], "criticar", t["pagina"], t["vuelta"], t["borrador_id"], version)
        return "Entregado. Sigue el crítico."

    def entregar_critica(self, rol: str, tarea_id: int, veredicto: str, fallas: list[str],
                         arreglar: str | None) -> str:
        fallas = [f.strip()[:300] for f in fallas if f.strip()][:6]
        if veredicto == "corregir" and not (fallas and arreglar):
            raise Conflicto("Para pedir una corrección decí qué fallas hay y si se arregla el 'texto' o la 'imagen'.")
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            self._exigir_vigente(cx, t)
            otra = veredicto == "corregir" and t["vuelta"] < MAX_VUELTAS and t["dia"] == self.hoy()
            self._cerrar(cx, t, rol, "Pasa" if veredicto == "pasa" else f"Pidió corregir: {' '.join(fallas)}"[:300],
                         veredicto=veredicto, fallas=fallas)
            if not otra:
                self._a_la_persona(cx, t["borrador_id"])
                return "Entregado. Ahora decide una persona."
            entrada = {"fallas_por_corregir": fallas}
            if arreglar == "imagen":
                entrada["encargo_imagen"] = self._ultimo_encargo(cx, t["borrador_id"])
            self._crear(cx, t["dia"], "imagen" if arreglar == "imagen" else "escribir", t["pagina"], t["vuelta"] + 1,
                        t["borrador_id"], t["version"], **entrada)
        return "Entregado. Vuelve a corrección."

    def entregar_video(self, rol: str, tarea_id: int, sha: str) -> str:
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            if not self._vigente(cx, t):
                return "Ya no hacía falta: la publicación cambió."
            e = json.loads(t["entrada"])
            v = self.a._version(cx, e["origen"], e["de_version"])
            id = self.a._crear_borrador(
                cx, v["texto"], v["pagina"], nombre(rol), v["fotos"][:1], [p["id"] for p in v["productos"]],
                video={"sha": sha, "frases": e["frases"]}, nota=f"Video hecho con la publicación {e['origen']}")
            self._cerrar(cx, t, rol, "Video listo", id)
        return f"Entregado: borrador {id}. Ahora decide una persona."

    def entregar_aprendizajes(self, rol: str, tarea_id: int, aprendizajes: list[dict]) -> str:
        """Reemplaza los del analista. Los que escribió una persona no se tocan."""
        if len(aprendizajes) > 5:
            raise Conflicto("Máximo 5: dejá solo los que tengan mejores pruebas.")
        with self.a.tx() as cx:
            t = self._abrir(cx, rol, tarea_id)
            if not t:
                return "Ya estaba entregada."
            vistos = {x["borrador"] for x in self._decisiones(cx)} | {x["borrador"] for x in self._medidas(cx)}
            for x in aprendizajes:
                pruebas = set(x["evidencia"])
                if len(pruebas) < 2 or not pruebas <= vistos:
                    raise Conflicto("Cada aprendizaje necesita al menos 2 borradores distintos de los que recibiste.")
            cx.execute("DELETE FROM aprendizajes WHERE de_persona=0")
            cx.executemany("INSERT INTO aprendizajes (texto, pagina, autor, de_persona, evidencia, creado) "
                           "VALUES (?,?,?,0,?,?)", [(" ".join(x["texto"].split())[:300], x["pagina"], nombre(rol),
                                                     _json(sorted(set(x["evidencia"]))), self.a.ahora())
                                                    for x in aprendizajes])
            self._cerrar(cx, t, rol, f"{len(aprendizajes)} aprendizajes", cantidad=len(aprendizajes))
        return "Entregado. El redactor ya los tiene en cuenta."

    @staticmethod
    def _ultimo_encargo(cx, borrador_id: int) -> str:
        f = cx.execute("SELECT entrada FROM tareas WHERE borrador_id=? AND tipo='imagen' ORDER BY id LIMIT 1",
                       (borrador_id,)).fetchone()
        return json.loads(f["entrada"]).get("encargo_imagen", "") if f else ""

    # -- para el panel ---------------------------------------------------------------------

    def reintentar(self, tarea_id: int, usuario: str) -> None:
        """Solo lo que se cortó sin dejar nada: el texto, el video o el análisis."""
        with self.a.tx() as cx:
            t = cx.execute("SELECT * FROM tareas WHERE id=?", (tarea_id,)).fetchone()
            if not t or not se_puede_reintentar(t, self.hoy()):
                raise Conflicto("Esa tarea no se puede volver a intentar.")
            self._poner(cx, t, "lista", intentos=0, error=None, limite=iso(self.a.reloj() + ESPERA))
            self.a._anotar(cx, "persona", usuario, "Pidió otro intento", NOMBRE_TIPO[t["tipo"]])

    def tareas(self, dia: str | None = None) -> list[dict]:
        with self.a._conexion() as cx:
            return [dict(f) for f in cx.execute("SELECT * FROM tareas WHERE dia=? ORDER BY id", (dia or self.hoy(),))]

    def critica(self, borrador_id: int) -> dict | None:
        """La última revisión de ese borrador, con la versión que miró el crítico."""
        with self.a._conexion() as cx:
            f = cx.execute("SELECT * FROM tareas WHERE borrador_id=? AND tipo='criticar' AND estado IN "
                           "('hecha','fallida') ORDER BY id DESC LIMIT 1", (borrador_id,)).fetchone()
        return f and {"version": f["version"], "estado": f["estado"], "error": f["error"],
                      **json.loads(f["salida"] or "{}")}


def se_puede_reintentar(t, hoy: str) -> bool:
    return t["tipo"] in ("escribir", "video", "analizar") and t["estado"] == "fallida" and t["dia"] == hoy \
        and t["borrador_id"] is None


def _producto(p) -> dict:
    return {"id": p["id"], "nombre": p["nombre"], "precio": precios.mostrar(p["precio_centavos"]),
            "vigente_desde": p["vigente_desde"], "vigente_hasta": p["vigente_hasta"]}


def _huella(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _json(x) -> str:
    return json.dumps(x, ensure_ascii=False)
