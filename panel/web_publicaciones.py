"""Páginas de las publicaciones. Es el ÚNICO lugar desde donde se aprueba, y siempre con la sesión del dueño."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import date, datetime

from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse

from . import vistas
from .cola import Cola
from .datos import ESTADOS, Almacen, Conflicto, NoExiste
from .medidor import Medidor
from .pedidos import Pedidos
from .precios import a_centavos
from .publicador import Publicador
from .vistas_chats import VistasChats
from .web_pedidos import AVISOS as DE_PEDIDOS
from .web import Sitio, ir, pagina, subir

AVISOS = {
    "aprobado": ("bien", "Aprobada."), "ya": ("ojo", "Ya estaba aprobada: no se hizo dos veces."),
    "corregido": ("bien", "Guardado. Quedó por aprobar."), "rechazado": ("bien", "Listo, no se publica."),
    "deshecho": ("bien", "Deshecho: no va a salir. Volvió a «Por aprobar»."),
    "reintento": ("bien", "Listo: revisala y aprobala de nuevo."), "aclarado": ("bien", "Anotado."),
    "producto": ("bien", "Producto guardado."),
    "encendido": ("bien", "Encendido. Las tareas se crean solas cada día."),
    "apagado": ("bien", "Apagado. No se crean tareas nuevas."),
    "creadas": ("bien", "Listo: el investigador ya tiene su tarea."), "ya-creadas": ("ojo", "Las de hoy ya existen."),
    "quitada": ("bien", "Listo: ese agente ya no puede entrar."), "otra": ("bien", "Vuelve a estar lista."),
    "regla": ("bien", "Regla guardada. El redactor la va a seguir desde la próxima."), "olvidada": ("bien", "Regla quitada."),
}


def registrar(sitio: Sitio, almacen: Almacen, publicador: Publicador, cola: Cola, pedidos: Pedidos,
              parse_fecha: Callable[[str], datetime], enlace: str, medidor: Medidor | None = None, ver_chats: VistasChats | None = None) -> None:
    ruta, ver = sitio.ruta, vistas.Vistas(almacen, cola, pedidos, sitio.vista, ver_chats)

    def aviso_de(request: Request, sesion=None):
        aviso, de = (AVISOS | DE_PEDIDOS).get(request.query_params.get("ok", "")), request.query_params.get("de", "")
        if aviso and re.fullmatch(r"\d{1,9}", de):  # después de decidir ya se ve la siguiente: decir qué pasó con la otra
            try:
                return ver.aviso_decidido(sesion, aviso, almacen.borrador(int(de)))
            except NoExiste:
                pass
        return aviso

    # -- vistas ----------------------------------------------------------------------------

    @ruta("/panel", ["GET"], equipo=True)
    async def hoy(request, sesion):
        if not sesion["dueno"]:
            return ir(sitio.vista.inicio(sesion))
        return pagina(ver.hoy(sesion, aviso_de(request, sesion)))

    @ruta("/panel/oficina.json", ["GET"])
    async def oficina(request, sesion):
        """Lo que la oficina pregunta cada tantos segundos para moverse. Solo lectura."""
        return JSONResponse(ver.oficina())

    @ruta("/panel/borradores", ["GET"])
    async def borradores(request, sesion):
        estado = request.query_params.get("estado")
        return pagina(ver.borradores(sesion, estado if estado in ESTADOS else None, aviso_de(request, sesion)))

    @ruta("/panel/revisar", ["GET"])
    async def revisar(request, sesion):
        """La siguiente que espera decisión. `despues` es la que acaba de ver o saltar."""
        cola_, despues = almacen.por_revisar(), request.query_params.get("despues", "")
        despues = int(despues) if re.fullmatch(r"\d{1,9}", despues) else None
        cola_ = cola_[cola_.index(despues) + 1:] if despues in cola_ else [x for x in cola_ if x != despues]
        ok = "&".join(f"{k}={v}" for k, v in request.query_params.items() if k in ("ok", "de") and re.fullmatch(r"[\w-]+", v))
        ruta_ = f"/panel/borradores/{cola_[0]}?revisar=1&" if cola_ else "/panel?"
        return ir((ruta_ + ok).rstrip("?&"))

    @ruta("/panel/calendario", ["GET"])
    async def calendario(request, sesion):
        m = re.fullmatch(r"(20\d\d)-(0[1-9]|1[0-2])", request.query_params.get("mes", ""))
        ahora = almacen.reloj().astimezone(almacen.tz)
        return pagina(ver.calendario(sesion, *(map(int, m.groups()) if m else (ahora.year, ahora.month))))

    @ruta("/panel/resultados", ["GET", "POST"])
    async def resultados(request, sesion, form=None):
        if form is not None:
            if medidor:
                medidor.despertar()
            return ir("/panel/resultados")
        return pagina(ver.resultados(sesion, bool(medidor and medidor.midiendo)))

    @ruta("/panel/actividad", ["GET"])
    async def actividad(request, sesion):
        return pagina(ver.actividad(sesion, request.query_params.get("quien")))

    # -- un borrador -----------------------------------------------------------------------

    def version_de(form) -> int:
        v = str(form.get("version", ""))
        if not re.fullmatch(r"\d{1,9}", v):
            raise Conflicto("Falta la versión que viste. Actualizá la página.")
        return int(v)

    def accion(nombre: str):
        """Botones de un borrador. Si algo cambió mientras tanto, muestra el estado actual y el motivo."""
        def decorador(fn):
            async def atender(request: Request, sesion, form):
                id = request.path_params["id"]
                try:
                    ok = fn(id, version_de(form), sesion["usuario"], form)
                except NoExiste:
                    raise
                except Conflicto as e:
                    return pagina(ver.detalle(sesion, almacen.borrador(id), ("error", str(e)), form.get("revisar") == "1"),
                                  409)
                publicador.despertar()
                if form.get("revisar") == "1" and nombre in ("aprobar", "rechazar"):
                    return ir(f"/panel/revisar?despues={id}&de={id}", ok)
                return ir(f"/panel/borradores/{id}", ok)
            atender.__name__ = nombre
            return ruta(f"/panel/borradores/{{id:int}}/{nombre}", ["POST"])(atender)
        return decorador

    @ruta("/panel/borradores/{id:int}", ["GET"])
    async def detalle(request, sesion):
        return pagina(ver.detalle(sesion, almacen.borrador(request.path_params["id"]), aviso_de(request, sesion),
                                  request.query_params.get("revisar") == "1"))

    @accion("aprobar")
    def _(id, version, usuario, form):
        if ver.hay_que_mirar(id, version) and form.get("visto") != "1":
            raise Conflicto("Marcá que ya revisaste lo que encontró el crítico.")
        return almacen.aprobar(id, version, usuario)

    @accion("deshacer")
    def _(id, version, usuario, form):
        almacen.deshacer(id, version, usuario)
        return "deshecho"

    @accion("rechazar")
    def _(id, version, usuario, form):
        partes = [str(form.get(c, "")).strip() for c in ("razon", "motivo")]
        almacen.rechazar(id, version, usuario, ": ".join(p for p in partes if p))
        return "rechazado"

    @accion("reintentar")
    def _(id, version, usuario, form):
        almacen.reintentar(id, version, usuario)
        return "reintento"

    @accion("aclarar")
    def _(id, version, usuario, form):
        if form.get("salio") not in ("si", "no"):
            raise Conflicto("Decí si salió o no.")
        almacen.aclarar(id, version, usuario, form["salio"] == "si")
        return "aclarado"

    @ruta("/panel/borradores/{id:int}/corregir", ["GET", "POST"])
    async def corregir(request: Request, sesion, form=None):
        id = request.path_params["id"]
        b = almacen.borrador(id)
        if form is None:
            return pagina(ver.corregir(sesion, b))
        texto, pag = str(form.get("texto", "")), str(form.get("pagina", ""))
        fecha = str(form.get("fecha", ""))
        try:
            version = version_de(form)
            productos = [int(p) for p in form.getlist("productos") if re.fullmatch(r"\d{1,9}", str(p))]
            conservar = [s for s in map(str, form.getlist("fotos")) if s in b["fotos"]]
            programado = None
            if fecha:
                try:
                    programado = parse_fecha(fecha)
                except (ValueError, OverflowError):
                    raise Conflicto("La fecha no se entiende.") from None
                if programado <= almacen.reloj():
                    raise Conflicto("Esa fecha ya pasó. Dejala vacía para que salga al aprobar.")
            almacen.corregir(id, version, sesion["usuario"], texto, pag,
                             conservar + await subir(form.getlist("nuevas"), almacen.guardar_foto), productos, programado,
                             con_video=form.get("video") == "1")
        except Conflicto as e:
            # Devuelve lo que la persona escribió, para no perderlo.
            b["texto"] = texto
            return pagina(ver.corregir(sesion, b, ("error", str(e))), 409)
        return ir(f"/panel/borradores/{id}", "corregido")

    # -- productos -------------------------------------------------------------------------

    @ruta("/panel/productos", ["GET", "POST"])
    async def productos(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.productos(sesion, aviso_de(request, sesion)))
        try:
            await guardar_producto(form, sesion, None)
        except Conflicto as e:
            return pagina(ver.productos(sesion, ("error", str(e))), 409)
        return ir("/panel/productos", "producto")

    @ruta("/panel/productos/{id:int}", ["GET", "POST"])
    async def producto(request: Request, sesion, form=None):
        p = almacen.producto(request.path_params["id"])
        if form is None:
            return pagina(ver.producto(sesion, p))
        try:
            await guardar_producto(form, sesion, p["id"])
        except Conflicto as e:
            return pagina(ver.producto(sesion, p, ("error", str(e))), 409)
        return ir("/panel/productos", "producto")

    async def guardar_producto(form, sesion, id: int | None) -> None:
        precio = re.sub(r"^(?:l|lps?)\.?\s*", "", str(form.get("precio", "")).strip(), flags=re.I)
        if not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{1,8}(?:\.\d{1,2})?", precio):
            raise Conflicto("El precio no se entiende. Escribilo así: 1250.00")
        fechas = []
        for campo in ("desde", "hasta"):
            valor = str(form.get(campo, "")).strip()
            try:
                fechas.append(date.fromisoformat(valor).isoformat() if valor else None)
            except ValueError:
                raise Conflicto("La fecha de vigencia no se entiende.") from None
        foto = await subir([form.get("foto")], almacen.guardar_foto)
        almacen.guardar_producto(str(form.get("nombre", "")), a_centavos(precio), foto[0] if foto else None, *fechas,
                                 activo=id is None or form.get("activo") == "1", id=id, usuario=sesion["usuario"])

    # -- agentes ---------------------------------------------------------------------------

    @ruta("/panel/agentes", ["GET", "POST"])
    async def agentes(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.agentes(sesion, aviso_de(request, sesion)))
        que, rol, usuario = str(form.get("que", "")), str(form.get("rol", "")), sesion["usuario"]
        try:
            if que == "direccion":  # se muestra una sola vez: en la base queda solo la huella
                codigo = cola.nueva_direccion(rol, usuario)
                return pagina(ver.agentes(sesion, nueva=(rol, f"{enlace}/agente/{codigo}")))
            if que == "quitar":
                cola.quitar_direccion(rol, usuario)
                return ir("/panel/agentes", "quitada")
            if que in ("encender", "apagar"):
                cola.encender(que == "encender", usuario)
                return ir("/panel/agentes", "encendido" if que == "encender" else "apagado")
            if que == "crear":
                return ir("/panel/agentes", "creadas" if cola.crear_hoy(usuario) else "ya-creadas")
            if que == "regla":
                almacen.agregar_regla(str(form.get("texto", "")), str(form.get("pagina", "")) or None, usuario)
                return ir("/panel/agentes", "regla")
            if que == "olvidar" and re.fullmatch(r"\d{1,9}", str(form.get("regla", ""))):
                almacen.quitar_aprendizaje(int(form["regla"]), usuario)
                return ir("/panel/agentes", "olvidada")
            if que == "reintentar" and re.fullmatch(r"\d{1,9}", str(form.get("tarea", ""))):
                cola.reintentar(int(form["tarea"]), usuario)
                return ir("/panel/agentes", "otra")
            raise Conflicto("Esa acción no existe.")
        except Conflicto as e:
            return pagina(ver.agentes(sesion, ("error", str(e))), 409)

    # -- archivos --------------------------------------------------------------------------

    @ruta("/panel/foto/{sha}", ["GET"])
    async def foto(request, sesion):
        archivo = almacen.ruta_foto(request.path_params["sha"], chica="m" in request.query_params)
        if not archivo.is_file():
            raise NoExiste("Esa foto no existe.")
        return FileResponse(archivo, media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @ruta("/panel/video/{sha}", ["GET"])
    async def video(request, sesion):
        archivo = almacen.ruta_video(request.path_params["sha"])
        if not archivo.is_file():
            raise NoExiste("Ese video no existe.")
        return FileResponse(archivo, media_type="video/mp4",
                            headers={"Cache-Control": "private, max-age=31536000, immutable"})
