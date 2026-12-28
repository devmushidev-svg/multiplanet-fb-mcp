"""Pedidos que se entregan después: qué piden, qué falta preguntar, para cuándo y cuánto deben.

Los muchachos siguen contestando en WhatsApp. Aquí queda solo el pedido, no la conversación.
Viven en su propio archivo (pedidos.db), aparte de las publicaciones: no tienen nada que ver con Facebook ni con
el modo simulado.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from . import acceso, precios
from .datos import DIAS_LARGOS, MESES, Base, Conflicto, NoExiste, desde_iso, escribir_foto, hora_12, iso, ruta_foto

ABIERTOS = ("nuevo", "haciendo", "listo")
CERRADOS = ("entregado", "cancelado")
NOMBRE_ESTADO = {"nuevo": "Por hacer", "haciendo": "Haciéndose", "listo": "Listo", "entregado": "Entregado",
                 "cancelado": "Cancelado"}
SIGUIENTE = {"nuevo": "haciendo", "haciendo": "listo", "listo": "entregado"}
ANTERIOR = {"haciendo": "nuevo", "listo": "haciendo", "entregado": "listo", "cancelado": "nuevo"}
ENTREGAS = {"retira": "Pasa por la tienda", "envio": "Se lo llevamos"}
METODOS = ("Efectivo", "Transferencia", "Tarjeta")
GUARDAR_FOTOS = timedelta(days=60)  # las fotos de clientes no se quedan para siempre
MAX_FOTOS = 8

MIGRACIONES = ["""
CREATE TABLE pedidos (
    id INTEGER PRIMARY KEY, llave TEXT NOT NULL UNIQUE,  -- un doble toque no crea dos
    tipo TEXT NOT NULL, estado TEXT NOT NULL DEFAULT 'nuevo'
        CHECK (estado IN ('nuevo','haciendo','listo','entregado','cancelado')),
    version INTEGER NOT NULL DEFAULT 1,
    cliente TEXT NOT NULL, telefono TEXT NOT NULL DEFAULT '', detalle TEXT NOT NULL DEFAULT '',
    datos TEXT NOT NULL DEFAULT '{}', enlace TEXT NOT NULL DEFAULT '', gusta TEXT NOT NULL DEFAULT '',
    dia TEXT, hora TEXT, entrega TEXT NOT NULL DEFAULT '', direccion TEXT NOT NULL DEFAULT '',
    responsable TEXT NOT NULL DEFAULT '', precio_centavos INTEGER CHECK (precio_centavos >= 0),
    confirmado TEXT,  -- huella de lo que el cliente confirmó: si algo cambia, deja de valer
    creado_por TEXT NOT NULL, creado TEXT NOT NULL, actualizado TEXT NOT NULL, cerrado TEXT
);
CREATE INDEX pedidos_estado ON pedidos(estado, dia, hora);
CREATE TABLE pedido_fotos (
    id INTEGER PRIMARY KEY, pedido_id INTEGER NOT NULL REFERENCES pedidos(id), sha TEXT NOT NULL,
    clase TEXT NOT NULL CHECK (clase IN ('referencia','diseno')), creado TEXT NOT NULL,
    UNIQUE (pedido_id, sha)
);
CREATE TABLE pagos (
    id INTEGER PRIMARY KEY, llave TEXT NOT NULL UNIQUE, pedido_id INTEGER NOT NULL REFERENCES pedidos(id),
    centavos INTEGER NOT NULL CHECK (centavos > 0), metodo TEXT NOT NULL, usuario TEXT NOT NULL,
    anulado_por TEXT, creado TEXT NOT NULL
);
CREATE INDEX pagos_pedido ON pagos(pedido_id);
CREATE TABLE historia (
    id INTEGER PRIMARY KEY, pedido_id INTEGER NOT NULL REFERENCES pedidos(id),
    usuario TEXT NOT NULL, que TEXT NOT NULL, detalle TEXT NOT NULL DEFAULT '', creado TEXT NOT NULL
);
CREATE INDEX historia_pedido ON historia(pedido_id);
CREATE TABLE tarifas (
    id INTEGER PRIMARY KEY, nombre TEXT NOT NULL COLLATE NOCASE, desde INTEGER NOT NULL CHECK (desde > 0),
    centavos INTEGER NOT NULL CHECK (centavos > 0), UNIQUE (nombre, desde)
);
CREATE TABLE usuarios (
    nombre TEXT PRIMARY KEY COLLATE NOCASE, clave_hash TEXT NOT NULL, activo INTEGER NOT NULL DEFAULT 1,
    creado TEXT NOT NULL
);
CREATE TABLE sesiones (
    token_sha TEXT PRIMARY KEY, usuario TEXT NOT NULL, csrf TEXT NOT NULL,
    credencial TEXT NOT NULL, vence TEXT NOT NULL
);
CREATE TABLE intentos (origen TEXT NOT NULL, creado TEXT NOT NULL);
""", """
CREATE TABLE respuestas (id INTEGER PRIMARY KEY, titulo TEXT NOT NULL, texto TEXT NOT NULL);
INSERT INTO respuestas (titulo, texto) VALUES
('Pedir los datos para imprimir', 'Con gusto. Me confirma por favor:
1. ¿Cuántas copias?
2. ¿A color o en blanco y negro?
3. ¿Tamaño carta, oficio o legal?
4. ¿Lo necesita anillado?
5. ¿A qué hora pasa y a nombre de quién?'),
('Ya está listo', 'Ya está listo su trabajo. El total a cancelar es de L {total}. Puede pasar a recogerlo.'),
('Estará para más tarde', 'Con gusto se lo hacemos. Ahorita tenemos varios pedidos y estaría listo a las {hora}. ¿Le sirve?'),
('Fotos o tarjetas', '¿Cuántas quiere en cada página, cuántas en total y en qué papel: bond, foto, sticker o cartoncillo?'),
('Datos para un currículum', 'Para hacerle el currículum me manda por favor:
1. Nombre completo, identidad, lugar y fecha de nacimiento
2. Estado civil, dirección, teléfono y correo
3. Dónde estudió y en qué años
4. Dónde ha trabajado, en qué puesto y en qué años
5. Dos o tres referencias con su teléfono
6. Una foto, si quiere que la lleve'),
('Revisar antes de imprimir', 'Le mando la muestra. Revise bien los nombres, las fechas y los números. Si todo está bien me confirma y lo imprimo.');
""", """
CREATE TABLE enlace (id INTEGER PRIMARY KEY CHECK (id=1), secreto TEXT NOT NULL);  -- el enlace con el que entra el equipo: siempre el mismo
""", """
CREATE TABLE ajustes (clave TEXT PRIMARY KEY, valor TEXT NOT NULL);
"""]


@dataclass(frozen=True)
class Campo:
    clave: str
    nombre: str
    pregunta: str                 # como se le pregunta al cliente
    opciones: tuple[str, ...] = ()
    numero: bool = False
    exigido: bool = True
    grande: bool = False          # lo que no puede salir mal: va resaltado al confirmar


CANTIDAD = Campo("cantidad", "Cantidad", "¿Cuántos necesitás?", numero=True)
COLORES = Campo("colores", "Colores", "¿Qué colores querés?")
TEMA = Campo("tema", "Tema", "¿De qué tema?")
TIPOS: dict[str, tuple[str, str, tuple[Campo, ...]]] = {  # clave: (nombre, cómo se menciona, campos)
    "impresion": ("Impresión o copias", "tu impresión", (
        Campo("paginas", "Páginas", "¿Cuántas páginas son?", numero=True),
        Campo("copias", "Copias", "¿Cuántas copias de cada una?", numero=True),
        Campo("color", "Color", "¿A color o en blanco y negro?", ("Blanco y negro", "Color")),
        Campo("tamano", "Tamaño", "¿En qué tamaño: carta, oficio u otro?", ("Carta", "Oficio", "Otro")),
        Campo("caras", "Caras", "¿Por un lado o por los dos?", ("Un lado", "Los dos lados"), exigido=False),
        Campo("acabado", "Acabado", "¿Engrapado, encuadernado o laminado?",
              ("Suelto", "Engrapado", "Encuadernado", "Laminado"), exigido=False))),
    "documento": ("Trabajo secretarial", "tu documento", (
        Campo("trabajo", "Qué hay que hacer", "¿Qué documento necesitás: carta, currículum, levantado de texto…?"),
        Campo("nombre", "Nombre completo", "¿A nombre de quién va? Escribilo tal como debe salir.", exigido=False,
              grande=True),
        Campo("copias", "Copias", "¿Cuántas copias impresas?", numero=True, exigido=False))),
    "topper": ("Topper", "tu topper", (
        Campo("nombre", "Nombre que lleva", "¿Qué nombre lleva? Escribilo tal como debe salir.", grande=True),
        Campo("edad", "Edad o número", "¿Qué edad o número lleva? Si no lleva, decime «no».", grande=True),
        TEMA, COLORES,
        Campo("tamano", "Tamaño del pastel", "¿De qué tamaño es el pastel?"),
        CANTIDAD)),
    "papeleria": ("Invitaciones y stickers", "tu pedido", (
        Campo("pieza", "Qué pieza", "¿Qué necesitás: invitaciones, stickers, etiquetas…?"),
        Campo("texto", "Texto que lleva", "¿Qué texto lleva? Escribilo tal como debe salir.", grande=True),
        Campo("medida", "Medida", "¿De qué medida?"), CANTIDAD,
        Campo("tema", "Tema y colores", "¿De qué tema y colores?", exigido=False))),
    "detalle": ("Regalo o detalle", "tu detalle", (
        Campo("que", "Qué lleva", "¿Qué querés que lleve?"),
        Campo("texto", "Nombre o dedicatoria", "¿Lleva nombre o dedicatoria? Escribilo tal como debe salir.",
              exigido=False, grande=True),
        COLORES, CANTIDAD)),
    "globos": ("Globos y decoración", "tus globos", (
        Campo("evento", "Evento", "¿Para qué evento es?"), COLORES,
        Campo("texto", "Nombre o número", "¿Lleva nombre o número?", exigido=False, grande=True),
        Campo("lugar", "Dónde va", "¿Va adentro o al aire libre, y qué espacio hay?"),
        Campo("montaje", "Montaje", "¿Hay que ir a montarlo?", ("Sí, montarlo", "No"), exigido=False))),
    "flores": ("Flores", "tu arreglo", (
        Campo("flores", "Qué flores", "¿Qué flores te gustan?"), COLORES,
        Campo("tarjeta", "Dedicatoria", "¿Qué dice la tarjeta? Si no lleva, decime «no».", grande=True),
        Campo("recibe", "Quién recibe", "¿Quién lo recibe?", exigido=False))),
    "otro": ("Otro", "tu pedido", (
        Campo("cantidad", "Cantidad", "¿Cuántos necesitás?", numero=True, exigido=False),)),
}


def ideas(p: dict) -> str:
    """Qué buscar para encontrar ideas parecidas: el tema y los colores, nunca el nombre ni el teléfono de nadie."""
    que = {"topper": "topper para pastel", "papeleria": "invitación", "detalle": "detalle personalizado", "globos": "decoración con globos",
           "flores": "arreglo floral"}.get(p["tipo"])
    datos = [p["datos"].get(k, "") for k in ("pieza", "tema", "evento", "flores", "que", "colores")]
    return " ".join(" ".join(filter(None, [que, *datos])).split())[:120] if que else ""


def telefono_limpio(crudo: str) -> str:
    """Solo dígitos con código de país. Los de Honduras (8 dígitos) llevan 504 adelante."""
    n = re.sub(r"\D", "", crudo)
    if not n:
        return ""
    n = n.removeprefix("00")
    if len(n) == 8:
        n = "504" + n
    if not 10 <= len(n) <= 15:
        raise Conflicto("El teléfono no se entiende. Los de Honduras llevan 8 números.")
    return n


def mostrar_telefono(n: str) -> str:
    return f"{n[3:7]}-{n[7:]}" if len(n) == 11 and n.startswith("504") else f"+{n}" if n else ""


def whatsapp(telefono: str, texto: str) -> str:
    """Abre el chat con el mensaje escrito. Siempre lo manda la persona."""
    return f"https://wa.me/{telefono}?text={quote(texto)}" if telefono else f"https://wa.me/?text={quote(texto)}"


class Pedidos(Base):
    def __init__(self, carpeta: Path, tz: ZoneInfo, reloj=None):
        self.tz, self.fotos = tz, carpeta / "pedidos-fotos"
        self.fotos.mkdir(parents=True, exist_ok=True)
        ruta = carpeta / "pedidos.db"
        ruta.touch(mode=0o600)
        ruta.chmod(0o600)  # guarda el enlace del equipo y la llave de la IA: que solo la lea el servicio
        super().__init__(ruta, reloj)

    def _migraciones(self) -> list[str]:
        return MIGRACIONES

    def local(self) -> datetime:
        return self.reloj().astimezone(self.tz)

    # -- guardar ---------------------------------------------------------------------------

    def _limpiar(self, c: dict) -> dict:
        """Valida lo que viene del formulario. Guarda aunque falten datos: para eso está la lista de lo que falta."""
        def texto(clave: str, maximo: int = 200) -> str:
            return str(c.get(clave) or "").replace("\r\n", "\n").strip()[:maximo]

        tipo = texto("tipo")
        if tipo not in TIPOS:
            raise Conflicto("Elegí qué tipo de pedido es.")
        telefono = telefono_limpio(texto("telefono"))
        cliente = texto("cliente", 80) or mostrar_telefono(telefono)
        if not cliente:
            raise Conflicto("Poné el nombre o el WhatsApp del cliente, para saber de quién es.")
        datos = {}
        for campo in TIPOS[tipo][2]:
            v = str((c.get("datos") or {}).get(campo.clave) or "").strip()[:300]
            if not v:
                continue
            if campo.numero and not (re.fullmatch(r"[0-9]{1,5}", v) and int(v)):
                raise Conflicto(f"«{campo.nombre}» lleva solo números, por ejemplo 2.")
            if campo.opciones and v not in campo.opciones:
                raise Conflicto(f"«{campo.nombre}» no es una de las opciones.")
            datos[campo.clave] = v
        dia, hora = texto("dia"), texto("hora")
        try:
            dia = date.fromisoformat(dia).isoformat() if dia else None
            hora = time.fromisoformat(hora).strftime("%H:%M") if hora else None
        except ValueError:
            raise Conflicto("La fecha o la hora no se entiende.") from None
        if hora and not dia:
            raise Conflicto("Pusiste la hora, pero falta el día.")
        enlace = texto("enlace", 500)
        if enlace and not re.match(r"https?://[^\s/]+\.[^\s]+$", enlace, re.I):
            raise Conflicto("El enlace debe empezar con https://")
        entrega = texto("entrega")
        if entrega and entrega not in ENTREGAS:
            raise Conflicto("Elegí si lo retira o se lo llevan.")
        precio = c.get("precio_centavos")
        if precio is not None and not 0 < precio < 10**9:
            raise Conflicto("El precio debe ser mayor que cero.")
        return {"tipo": tipo, "cliente": cliente, "telefono": telefono,
                "detalle": texto("detalle", 2000), "datos": json.dumps(datos, ensure_ascii=False), "enlace": enlace,
                "gusta": texto("gusta", 500), "dia": dia, "hora": hora, "entrega": entrega,
                "direccion": texto("direccion", 300) if entrega == "envio" else "",
                "responsable": texto("responsable", 40), "precio_centavos": precio}

    def crear(self, campos: dict, usuario: str, llave: str) -> int:
        c = self._limpiar(campos)
        if not re.fullmatch(r"[\w-]{10,60}", llave):
            raise Conflicto("La página venció. Abrila de nuevo.")
        with self.tx() as cx:
            ya = cx.execute("SELECT id FROM pedidos WHERE llave=?", (llave,)).fetchone()
            if ya:
                return ya["id"]
            ahora = self.ahora()
            c |= {"llave": llave, "creado_por": usuario, "creado": ahora, "actualizado": ahora}
            id = cx.execute(f"INSERT INTO pedidos ({', '.join(c)}) VALUES ({', '.join('?' * len(c))})",
                            tuple(c.values())).lastrowid
            self._anotar(cx, id, usuario, "Anotó el pedido")
        return id

    def cambiar(self, id: int, version: int, campos: dict, usuario: str) -> None:
        c = self._limpiar(campos)
        with self.tx() as cx:
            f = self._abrir(cx, id, version)
            if f["estado"] in CERRADOS:
                raise Conflicto(f"Ese pedido ya está {NOMBRE_ESTADO[f['estado']].lower()}. Devolvelo antes de cambiarlo.")
            cambios = self._diferencias(dict(f), c)
            if not cambios:
                return
            self._poner(cx, id, **c)
            self._anotar(cx, id, usuario, "Cambió el pedido", "; ".join(cambios)[:600])

    @staticmethod
    def _diferencias(antes: dict, despues: dict) -> list[str]:
        nombres = {"tipo": "Tipo", "cliente": "Cliente", "telefono": "Teléfono", "detalle": "Notas", "enlace": "Enlace",
                   "gusta": "Qué le gusta", "dia": "Día", "hora": "Hora", "entrega": "Entrega", "direccion": "Dirección",
                   "responsable": "Quién lo lleva", "precio_centavos": "Precio"}

        def ver(clave, v):
            return "nada" if v in (None, "") else precios.mostrar(v) if clave == "precio_centavos" else str(v)
        lista = [f"{n}: {ver(k, antes[k])} → {ver(k, despues[k])}" for k, n in nombres.items() if antes[k] != despues[k]]
        a, b = json.loads(antes["datos"]), json.loads(despues["datos"])
        campos = {c.clave: c.nombre for t in (antes["tipo"], despues["tipo"]) for c in TIPOS[t][2]}
        return lista + [f"{n}: {ver(k, a.get(k))} → {ver(k, b.get(k))}" for k, n in campos.items() if a.get(k) != b.get(k)]

    def _abrir(self, cx, id: int, version: int | None = None):
        f = cx.execute("SELECT * FROM pedidos WHERE id=?", (id,)).fetchone()
        if not f:
            raise NoExiste(f"No existe el pedido {id}.")
        if version is not None and f["version"] != version:
            raise Conflicto("Otra persona cambió este pedido mientras lo veías. Así quedó: revisalo y volvé a intentar.")
        return f

    def _poner(self, cx, id: int, **campos) -> None:
        campos["actualizado"] = self.ahora()
        cx.execute(f"UPDATE pedidos SET version=version+1, {', '.join(f'{k}=?' for k in campos)} WHERE id=?",
                   (*campos.values(), id))

    def _anotar(self, cx, id: int, usuario: str, que: str, detalle: str = "") -> None:
        cx.execute("INSERT INTO historia (pedido_id, usuario, que, detalle, creado) VALUES (?,?,?,?,?)",
                   (id, usuario, que, detalle, self.ahora()))

    # -- avanzar ---------------------------------------------------------------------------

    def avanzar(self, id: int, version: int, usuario: str, igual: bool = False) -> str:
        """Un toque para pasar al siguiente paso. Si algo no cuadra, avisa; con `igual` la persona decide."""
        with self.tx() as cx:
            p = self._completo(cx, self._abrir(cx, id, version))
            hacia = SIGUIENTE.get(p["estado"])
            if not hacia:
                raise Conflicto(f"Ese pedido ya está {NOMBRE_ESTADO[p['estado']].lower()}.")
            if p["reparo"] and not igual:
                raise Conflicto(p["reparo"])
            extra = {"cerrado": self.ahora()} if hacia == "entregado" else {}
            if hacia == "haciendo" and not p["responsable"]:
                extra["responsable"] = usuario
            self._poner(cx, id, estado=hacia, **extra)
            self._anotar(cx, id, usuario, NOMBRE_ESTADO[hacia], p["reparo"] and f"Siguió aunque: {p['reparo']}" or "")
        return hacia

    def devolver(self, id: int, version: int, usuario: str) -> None:
        with self.tx() as cx:
            f = self._abrir(cx, id, version)
            if f["estado"] not in ANTERIOR:
                raise Conflicto("Ese pedido está en el primer paso.")
            self._poner(cx, id, estado=ANTERIOR[f["estado"]], cerrado=None)
            self._anotar(cx, id, usuario, f"Lo devolvió a «{NOMBRE_ESTADO[ANTERIOR[f['estado']]]}»")

    def cancelar(self, id: int, version: int, usuario: str, motivo: str) -> None:
        with self.tx() as cx:
            f = self._abrir(cx, id, version)
            if f["estado"] in CERRADOS:
                raise Conflicto(f"Ese pedido ya está {NOMBRE_ESTADO[f['estado']].lower()}.")
            self._poner(cx, id, estado="cancelado", cerrado=self.ahora())
            self._anotar(cx, id, usuario, "Cancelado", motivo.strip()[:300])

    def confirmar(self, id: int, version: int, usuario: str) -> None:
        """El cliente contestó que sí al resumen."""
        with self.tx() as cx:
            p = self._completo(cx, self._abrir(cx, id, version))
            if p["estado"] in CERRADOS:
                raise Conflicto("Ese pedido ya está cerrado.")
            if p["falta"] or p["precio_centavos"] is None:
                raise Conflicto("Todavía faltan datos: el cliente no puede confirmar algo incompleto.")
            self._poner(cx, id, confirmado=_huella(p))
            self._anotar(cx, id, usuario, "El cliente confirmó")

    # -- dinero ----------------------------------------------------------------------------

    def pagar(self, id: int, centavos: int, metodo: str, usuario: str, llave: str) -> None:
        if metodo not in METODOS:
            raise Conflicto("Elegí cómo pagó.")
        if not 0 < centavos < 10**9 or not re.fullmatch(r"[\w-]{10,60}", llave):
            raise Conflicto("El pago debe ser mayor que cero.")
        with self.tx() as cx:
            p = self._completo(cx, self._abrir(cx, id))
            if cx.execute("SELECT 1 FROM pagos WHERE llave=?", (llave,)).fetchone():
                return
            if p["precio_centavos"] is None:
                raise Conflicto("Primero poné el precio del pedido.")
            if centavos > p["saldo"]:
                raise Conflicto(f"Solo debe {precios.mostrar(p['saldo'])}. Revisá la cantidad.")
            cx.execute("INSERT INTO pagos (llave, pedido_id, centavos, metodo, usuario, creado) VALUES (?,?,?,?,?,?)",
                       (llave, id, centavos, metodo, usuario, self.ahora()))
            self._anotar(cx, id, usuario, f"Recibió {precios.mostrar(centavos)}", metodo)

    def anular_pago(self, id: int, pago: int, usuario: str) -> None:
        with self.tx() as cx:
            f = cx.execute("SELECT * FROM pagos WHERE id=? AND pedido_id=? AND anulado_por IS NULL", (pago, id)).fetchone()
            if not f:
                raise Conflicto("Ese pago no existe o ya estaba anulado.")
            cx.execute("UPDATE pagos SET anulado_por=? WHERE id=?", (usuario, pago))
            self._anotar(cx, id, usuario, f"Anuló un pago de {precios.mostrar(f['centavos'])}")

    # -- fotos -----------------------------------------------------------------------------

    def agregar_foto(self, id: int, datos: bytes, clase: str, usuario: str) -> None:
        with self._conexion() as cx:
            self._abrir(cx, id)
        sha, _, _ = escribir_foto(datos, self.fotos)
        with self.tx() as cx:
            if cx.execute("SELECT count(*) FROM pedido_fotos WHERE pedido_id=?", (id,)).fetchone()[0] >= MAX_FOTOS:
                raise Conflicto(f"Máximo {MAX_FOTOS} fotos por pedido.")
            n = cx.execute("INSERT OR IGNORE INTO pedido_fotos (pedido_id, sha, clase, creado) VALUES (?,?,?,?)",
                           (id, sha, clase, self.ahora())).rowcount
            if n:
                self._anotar(cx, id, usuario, "Agregó una foto de referencia" if clase == "referencia"
                             else "Agregó el diseño")

    def ruta_foto(self, sha: str, chica: bool = False) -> Path:
        return ruta_foto(self.fotos, sha, chica)

    def limpiar(self) -> int:
        """Borra las fotos de pedidos cerrados hace rato. El pedido queda."""
        limite = iso(self.reloj() - GUARDAR_FOTOS)
        with self.tx() as cx:
            shas = {f[0] for f in cx.execute("SELECT f.sha FROM pedido_fotos f JOIN pedidos p ON p.id=f.pedido_id "
                                             "WHERE p.cerrado<?", (limite,))}
            cx.execute("DELETE FROM pedido_fotos WHERE pedido_id IN (SELECT id FROM pedidos WHERE cerrado<?)", (limite,))
            sobran = [s for s in shas if not cx.execute("SELECT 1 FROM pedido_fotos WHERE sha=?", (s,)).fetchone()]
        for sha in sobran:
            for chica in (False, True):
                self.ruta_foto(sha, chica).unlink(missing_ok=True)
        return len(sobran)

    # -- leer ------------------------------------------------------------------------------

    def pedido(self, id: int) -> dict:
        with self._conexion() as cx:
            return self._completo(cx, self._abrir(cx, id))

    def _completo(self, cx, fila) -> dict:
        p = dict(fila)
        p["datos"] = json.loads(p["datos"])
        p["fotos"] = [dict(f) for f in cx.execute("SELECT * FROM pedido_fotos WHERE pedido_id=? ORDER BY id", (p["id"],))]
        p["pagos"] = [dict(f) for f in cx.execute("SELECT * FROM pagos WHERE pedido_id=? ORDER BY id", (p["id"],))]
        p["pagado"] = sum(x["centavos"] for x in p["pagos"] if not x["anulado_por"])
        p["saldo"] = max((p["precio_centavos"] or 0) - p["pagado"], 0)
        p["falta"] = que_falta(p)
        p["confirmado_ok"] = bool(p["confirmado"]) and p["confirmado"] == _huella(p)
        p["cuando"] = self._cuando(p)
        p["reparo"] = _reparo(p)
        return p

    def _cuando(self, p: dict) -> str:
        """En qué grupo de la lista va: atrasado, hoy, manana, despues o sin_fecha."""
        if not p["dia"]:
            return "sin_fecha"
        ahora = self.local()
        dias = (date.fromisoformat(p["dia"]) - ahora.date()).days
        if dias < 0 or (dias == 0 and p["hora"] and p["hora"] < f"{ahora:%H:%M}"):
            return "atrasado"
        return {0: "hoy", 1: "manana"}.get(dias, "despues")

    def abiertos(self, responsable: str | None = None) -> list[dict]:
        with self._conexion() as cx:
            filas = cx.execute(
                "SELECT * FROM pedidos WHERE estado IN ('nuevo','haciendo','listo') AND (?1 IS NULL OR responsable=?1 "
                "COLLATE NOCASE) ORDER BY dia IS NULL, dia, hora IS NULL, hora, id LIMIT 500", (responsable,)).fetchall()
            return [self._completo(cx, f) for f in filas]

    def buscar(self, texto: str = "", limite: int = 60) -> list[dict]:
        """Todos los pedidos, también los cerrados: para encontrar uno viejo y repetirlo."""
        texto = texto.strip()[:80]
        como = "%" + re.sub(r"([%_\\])", r"\\\1", texto) + "%"
        numeros = re.sub(r"\D", "", texto)
        with self._conexion() as cx:
            filas = cx.execute(
                "SELECT * FROM pedidos WHERE cliente LIKE ?1 ESCAPE '\\' OR detalle LIKE ?1 ESCAPE '\\' OR datos LIKE ?1 "
                "ESCAPE '\\' OR (?2<>'' AND (telefono LIKE '%'||?2||'%' OR id=CAST(?2 AS INTEGER))) "
                "ORDER BY id DESC LIMIT ?3", (como, numeros, limite)).fetchall()
            return [self._completo(cx, f) for f in filas]

    def historia(self, id: int) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute("SELECT * FROM historia WHERE pedido_id=? ORDER BY id DESC", (id,))]

    def gente(self) -> list[str]:
        """Quién puede llevar un pedido: el equipo activo y quien ya lleva alguno."""
        with self._conexion() as cx:
            return [f[0] for f in cx.execute(
                "SELECT nombre FROM usuarios WHERE activo=1 UNION SELECT responsable FROM pedidos WHERE responsable<>'' "
                "AND estado IN ('nuevo','haciendo','listo') ORDER BY 1")]

    def numeros(self, dias: int = 30) -> dict:
        """Lo que sirve para saber qué mejorar. Un pedido tardó si se entregó después de lo prometido."""
        desde = iso(self.reloj() - timedelta(days=dias))
        with self._conexion() as cx:
            filas = [dict(f) for f in cx.execute("SELECT * FROM pedidos WHERE creado>=?", (desde,))]
            entregados = [dict(f) for f in cx.execute("SELECT * FROM pedidos WHERE estado='entregado' AND cerrado>=?",
                                                      (desde,))]
            sin_confirmar = cx.execute(
                "SELECT count(DISTINCT pedido_id) FROM historia WHERE creado>=? AND detalle LIKE 'Siguió aunque:%'",
                (desde,)).fetchone()[0]
        con_fecha = [p for p in entregados if p["dia"]]
        tarde = [p for p in con_fecha if self._tarde(p)]
        por_tipo = {t: sum(p["tipo"] == t for p in filas) for t in TIPOS}
        return {"dias": dias, "anotados": len(filas), "entregados": len(entregados), "con_fecha": len(con_fecha),
                "tarde": len(tarde), "cancelados": sum(p["estado"] == "cancelado" for p in filas),
                "con_reparo": sin_confirmar,
                "por_tipo": sorted(((TIPOS[t][0], n) for t, n in por_tipo.items() if n), key=lambda x: -x[1])}

    def _tarde(self, p: dict) -> bool:
        fin = desde_iso(p["cerrado"]).astimezone(self.tz)
        return f"{fin:%Y-%m-%d %H:%M}" > f"{p['dia']} {p['hora'] or '23:59'}"

    # -- tarifas ---------------------------------------------------------------------------

    def tarifas(self) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute("SELECT * FROM tarifas ORDER BY nombre COLLATE NOCASE, desde")]

    def guardar_tarifa(self, nombre: str, desde: int, centavos: int) -> None:
        nombre = " ".join(nombre.split())[:60]
        if not nombre or not 0 < desde <= 100_000 or not 0 < centavos < 10**8:
            raise Conflicto("La tarifa necesita nombre, cantidad y precio.")
        with self.tx() as cx:
            cx.execute("INSERT INTO tarifas (nombre, desde, centavos) VALUES (?,?,?) ON CONFLICT(nombre, desde) "
                       "DO UPDATE SET centavos=excluded.centavos", (nombre, desde, centavos))

    def quitar_tarifa(self, id: int) -> None:
        with self.tx() as cx:
            cx.execute("DELETE FROM tarifas WHERE id=?", (id,))

    def cotizar(self, nombre: str, paginas: int, copias: int) -> dict:
        """La cuenta la hace el código: páginas × copias × el precio que toca por cantidad."""
        if not (0 < paginas <= 100_000 and 0 < copias <= 10_000):
            raise Conflicto("Poné cuántas páginas y cuántas copias.")
        total = paginas * copias
        escalones = [t for t in self.tarifas() if t["nombre"].lower() == nombre.lower()]
        sirve = [t for t in escalones if t["desde"] <= total]
        if not escalones:
            raise Conflicto("Elegí una tarifa.")
        if not sirve:
            raise Conflicto(f"Esa tarifa empieza desde {escalones[0]['desde']} páginas.")
        t = sirve[-1]
        return {"tarifa": t["nombre"], "paginas": paginas, "copias": copias, "impresiones": total,
                "centavos_cada_una": t["centavos"], "centavos": total * t["centavos"]}

    # -- respuestas listas -----------------------------------------------------------------

    def respuestas(self) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute("SELECT * FROM respuestas ORDER BY id")]

    def guardar_respuesta(self, id: int, titulo: str, texto: str) -> None:
        """Con id 0 agrega una nueva."""
        titulo, texto = " ".join(titulo.split())[:60], texto.replace("\r\n", "\n").strip()[:1500]
        if not titulo or not texto:
            raise Conflicto("La respuesta necesita título y mensaje.")
        with self.tx() as cx:
            if id and not cx.execute("UPDATE respuestas SET titulo=?, texto=? WHERE id=?", (titulo, texto, id)).rowcount:
                raise Conflicto("Esa respuesta ya no existe.")
            if not id:
                if cx.execute("SELECT count(*) FROM respuestas").fetchone()[0] >= 60:
                    raise Conflicto("Ya hay 60 respuestas. Quitá alguna que no usen.")
                cx.execute("INSERT INTO respuestas (titulo, texto) VALUES (?,?)", (titulo, texto))

    def quitar_respuesta(self, id: int) -> None:
        with self.tx() as cx:
            cx.execute("DELETE FROM respuestas WHERE id=?", (id,))

    # -- equipo ----------------------------------------------------------------------------

    def equipo(self) -> list[dict]:
        with self._conexion() as cx:
            return [dict(f) for f in cx.execute("SELECT nombre, activo, creado FROM usuarios ORDER BY activo DESC, nombre")]

    def ajuste(self, clave: str) -> str:
        with self._conexion() as cx:
            f = cx.execute("SELECT valor FROM ajustes WHERE clave=?", (clave,)).fetchone()
        return f[0] if f else ""

    def ajustar(self, **valores: str) -> None:
        with self.tx() as cx:
            cx.executemany("INSERT OR REPLACE INTO ajustes VALUES (?,?)", valores.items())

    def enlace(self, nuevo: bool = False) -> str:
        """La parte secreta del enlace del equipo. Se crea una vez y no cambia, salvo que el dueño lo pida."""
        with self.tx() as cx:
            f = cx.execute("SELECT secreto FROM enlace").fetchone()
            if f and not nuevo:
                return f[0]
            secreto = secrets.token_urlsafe(18)
            cx.execute("INSERT OR REPLACE INTO enlace VALUES (1, ?)", (secreto,))
            return secreto

    def agregar_persona(self, nombre: str) -> None:
        """Alguien del equipo sin contraseña: entra por el enlace y toca su nombre."""
        nombre = " ".join(nombre.split())
        if self.usuario(nombre):
            raise Conflicto("Ya hay alguien con ese nombre.")
        self.guardar_usuario(nombre, secrets.token_urlsafe(24))

    def guardar_usuario(self, nombre: str, clave: str) -> None:
        nombre = " ".join(nombre.split())
        if not re.fullmatch(r"[^\W\d_][\w .-]{1,29}", nombre):
            raise Conflicto("El nombre lleva de 2 a 30 letras.")
        if len(clave) < 8:
            raise Conflicto("La contraseña lleva al menos 8 caracteres.")
        hash_ = acceso.crear_hash(clave)
        with self.tx() as cx:
            cx.execute("INSERT INTO usuarios (nombre, clave_hash, creado) VALUES (?,?,?) ON CONFLICT(nombre) DO UPDATE "
                       "SET clave_hash=excluded.clave_hash, activo=1", (nombre, hash_, self.ahora()))

    def desactivar_usuario(self, nombre: str) -> None:
        with self.tx() as cx:
            cx.execute("UPDATE usuarios SET activo=0 WHERE nombre=?", (nombre,))

    def usuario(self, nombre: str) -> dict | None:
        with self._conexion() as cx:
            f = cx.execute("SELECT * FROM usuarios WHERE nombre=? AND activo=1", (" ".join(nombre.split()),)).fetchone()
        return dict(f) if f else None


# -- reglas sobre un pedido -----------------------------------------------------------------------

def que_falta(p: dict) -> list[tuple[str, str]]:
    """(nombre corto, pregunta para el cliente) de cada dato que falta. El precio no se le pregunta."""
    if p["estado"] == "listo":  # ya está hecho: lo único que todavía estorba es no saber a dónde llevarlo
        return [("Dirección", "¿A qué dirección te lo llevamos?")] if p["entrega"] == "envio" and not p["direccion"] else []
    con_foto = bool(p["enlace"]) or any(f["clase"] == "referencia" for f in p["fotos"])
    se_ve = ("tema", "colores") if p["tipo"] == "topper" and con_foto else ()  # la foto del topper ya lo dice: se hace igual, con otro nombre
    falta = [(c.nombre, c.pregunta) for c in TIPOS[p["tipo"]][2] if c.exigido and c.clave not in se_ve and not p["datos"].get(c.clave)]
    if p["tipo"] == "otro" and not p["detalle"]:
        falta.insert(0, ("Qué necesita", "¿Qué necesitás exactamente?"))
    if con_foto and p["tipo"] != "topper" and not p["gusta"]:
        falta.append(("Qué le gusta de la foto", "¿Qué es lo que más te gusta de la foto? ¿Lo querés igual o parecido?"))
    if not p["dia"]:
        falta.append(("Para cuándo", "¿Para qué día y a qué hora lo necesitás?"))
    elif not p["hora"]:
        falta.append(("A qué hora", f"¿A qué hora lo necesitás el {dia_largo(p['dia'])}?"))
    if not p["entrega"]:
        falta.append(("Cómo se entrega", "¿Pasás por él a la tienda o te lo llevamos?"))
    elif p["entrega"] == "envio" and not p["direccion"]:
        falta.append(("Dirección", "¿A qué dirección te lo llevamos?"))
    return falta


def _reparo(p: dict) -> str:
    """Por qué convendría esperar antes del siguiente paso. Vacío si todo está bien."""
    if p["estado"] == "nuevo":
        if p["falta"]:
            return "Falta preguntar: " + ", ".join(n.lower() for n, _ in p["falta"]) + "."
        if p["precio_centavos"] is None:
            return "Falta el precio."
        if not p["confirmado_ok"] and p["tipo"] != "impresion":
            return "El cliente confirmó otra cosa: algo cambió después." if p["confirmado"] else \
                "El cliente todavía no confirmó."
    elif p["estado"] == "listo":
        if p["precio_centavos"] is None:
            return "No tiene precio."
        if p["saldo"]:
            return f"Todavía debe {precios.mostrar(p['saldo'])}."
    return ""


def _huella(p: dict) -> str:
    return hashlib.sha256(_lineas(p).encode()).hexdigest()


def dia_largo(iso_dia: str) -> str:
    d = date.fromisoformat(iso_dia)
    return f"{DIAS_LARGOS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def _lineas(p: dict) -> str:
    """Lo que el cliente confirma. Nombres, textos y fecha van en negrita de WhatsApp."""
    r = [f"*{TIPOS[p['tipo']][0]}*"]
    for c in TIPOS[p["tipo"]][2]:
        if v := p["datos"].get(c.clave):
            r.append(f"{c.nombre}: *{v}*" if c.grande else f"{c.nombre}: {v}")
    if p["detalle"]:
        r.append(p["detalle"])
    if p["dia"]:
        r.append(f"Para: *{dia_largo(p['dia'])}" + (f", {hora_12(p['hora'])}*" if p["hora"] else "*"))
    if p["entrega"]:
        r.append(ENTREGAS[p["entrega"]] if p["entrega"] == "retira" else f"Se lleva a: {p['direccion']}")
    if p["precio_centavos"] is not None:
        r.append(f"Total: *{precios.mostrar(p['precio_centavos'])}*")
    return "\n".join(r)


def _hola(p: dict) -> str:
    nombre = p["cliente"].split()[0]
    return f"Hola {nombre}" if nombre[0].isalpha() else "Hola"


def mensaje_falta(p: dict) -> str:
    preguntas = [q for _, q in p["falta"]]
    inicio = f"{_hola(p)}, para {TIPOS[p['tipo']][1]} me falta "
    if len(preguntas) == 1:
        return f"{inicio}un dato: {preguntas[0]}"
    return inicio + "saber:\n" + "\n".join(f"{i}. {q}" for i, q in enumerate(preguntas, 1))


def mensaje_resumen(p: dict) -> str:
    r = f"{_hola(p)}, así quedó {TIPOS[p['tipo']][1]}:\n\n{_lineas(p)}"
    if p["pagado"]:
        r += f"\nYa pagaste {precios.mostrar(p['pagado'])}. Quedan {precios.mostrar(p['saldo'])}."
    return r + "\n\nRevisalo bien, sobre todo nombres y fecha. ¿Lo hacemos así?"


def mensaje_listo(p: dict) -> str:
    r = f"{_hola(p)}, {TIPOS[p['tipo']][1]} ya está listo." if p["entrega"] != "envio" else \
        f"{_hola(p)}, {TIPOS[p['tipo']][1]} ya está listo y va para {p['direccion']}."
    r = r.replace("tu impresión ya está listo", "tu impresión ya está lista").replace("tus globos ya está listo",
                                                                                    "tus globos ya están listos")
    if p["saldo"]:
        r += f" Quedan pendientes {precios.mostrar(p['saldo'])}."
    return r + (" Te esperamos." if p["entrega"] != "envio" else "")
