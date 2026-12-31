"""Páginas de los pedidos, la calculadora y el equipo. Entra cualquiera con cuenta; lo del dueño va aparte."""

from __future__ import annotations

import asyncio
import re
import secrets

from starlette.requests import Request
from starlette.responses import FileResponse

from . import paginas
from .datos import Conflicto, NoExiste
from .pedidos import MAX_FOTOS, METODOS, TIPOS, Pedidos
from .precios import a_centavos
from .vistas_chats import VistasChats
from .vistas_pedidos import VistasPedidos
from .web import Sitio, ir, pagina, subir

AVISOS = {
    "anotado": ("bien", "Pedido anotado."), "guardado": ("bien", "Guardado."), "haciendo": ("bien", "Ya se está haciendo."),
    "listo": ("bien", "Listo. Avisale al cliente."), "entregado": ("bien", "Entregado."),
    "devuelto": ("bien", "Volvió al paso anterior."), "cancelado": ("bien", "Pedido cancelado."),
    "confirmado": ("bien", "Confirmado por el cliente."), "pago": ("bien", "Pago anotado."),
    "anulado": ("bien", "Pago anulado."), "foto": ("bien", "Foto guardada."), "tarifa": ("bien", "Tarifa guardada."),
    "sin-tarifa": ("bien", "Tarifa quitada."), "usuario": ("bien", "Listo: ya sale su nombre al abrir el enlace."), "enlace": ("bien", "Enlace nuevo. El anterior ya no sirve."),
    "fuera": ("bien", "Listo: ya no puede entrar."),
}


def dinero(crudo, vacio: bool = True) -> int | None:
    """'1,250.50' o 'L 80' → centavos. Vacío → None."""
    s = re.sub(r"^(?:l|lps?)\.?\s*", "", str(crudo or "").strip(), flags=re.I)
    if not s and vacio:
        return None
    if not re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d{1,7}(?:\.\d{1,2})?", s):
        raise Conflicto("La cantidad de dinero no se entiende. Escribila así: 250.00")
    return a_centavos(s)


def registrar(sitio: Sitio, pedidos: Pedidos, ver_chats: VistasChats | None = None) -> None:
    ruta, ver = sitio.ruta, VistasPedidos(pedidos, sitio.vista)

    def aviso_de(request: Request):
        return AVISOS.get(request.query_params.get("ok", ""))

    def campos_de(form) -> dict:
        # Cada tipo manda los suyos como «d_<tipo>_<campo>»; los demás no molestan.
        c = {k: str(form.get(k, "")) for k in ("tipo", "cliente", "telefono", "detalle", "enlace", "gusta", "dia", "hora",
                                               "entrega", "direccion", "responsable")}
        if c["tipo"] in TIPOS:
            c["datos"] = {x.clave: str(form.get(f"d_{c['tipo']}_{x.clave}", "")) for x in TIPOS[c["tipo"]][2]}
        return c

    def numero(form, clave: str, falta: str) -> int:
        v = str(form.get(clave, "")).strip()
        if not re.fullmatch(r"\d{1,9}", v):
            raise Conflicto(falta)
        return int(v)

    def del_chat(sesion, v) -> tuple[dict, str]:
        """Si el pedido sale de un chat: lo que ya se sabe y la llave que evita anotarlo dos veces."""
        def id(clave):
            x = str(v.get(clave) or "")
            return int(x) if re.fullmatch(r"\d{1,9}", x) else None
        if not ver_chats or not (id("chat") or id("propuesta")):
            return {}, secrets.token_urlsafe(16)
        p = ver_chats.c.propuesta(id("propuesta")) if id("propuesta") else None
        sabe = ver_chats.prellenar(ver_chats.c.chat(p["chat_id"] if p else id("chat")), p)
        # las que la persona escogió en el chat van en lugar de las que se adivinan
        elegidas = [s for s in dict.fromkeys(v.getlist("foto") + v.getlist("foto_chat")) if ver_chats.c.es_foto_de(sabe["chat"], str(s))]
        return (sabe | ({"fotos_chat": elegidas[:MAX_FOTOS]} if elegidas else {}),
                f"propuesta-{p['id']}-{p['creado'].translate(str.maketrans('', '', ':-.+TZ'))}"[:60] if p else secrets.token_urlsafe(16))

    # -- lista y ficha ---------------------------------------------------------------------

    @ruta("/panel/pedidos", ["GET"], equipo=True)
    async def pedidos_lista(request, sesion):
        q, quien = (request.query_params.get(k, "").strip()[:80] for k in ("q", "quien"))
        return pagina(ver.lista(sesion, q, quien, aviso_de(request)))

    @ruta("/panel/pedidos/nuevo", ["GET", "POST"], equipo=True)
    async def pedido_nuevo(request: Request, sesion, form=None):
        if form is None:
            sabe, llave = del_chat(sesion, request.query_params)
            return pagina(ver.nuevo(sesion, dict(request.query_params) | sabe, llave))
        c = campos_de(form)
        llave, sabe = str(form.get("llave", "")), del_chat(sesion, form)[0]
        try:
            c["dia"], c["hora"] = ver.cuando_de(form)
            c["precio_centavos"] = dinero(form.get("precio"))
            fotos = await subir(form.getlist("fotos"), lambda b: b)
            id = pedidos.crear(c, sesion["usuario"], llave)
        except Conflicto as e:
            return pagina(ver.nuevo(sesion, dict(form) | {k: sabe[k] for k in ("fotos_chat", "chat", "propuesta") if k in sabe}, llave,
                                    ("error", str(e))), 409)
        if sabe:
            fotos += [ver_chats.c.ruta_foto(s).read_bytes() for s in sabe["fotos_chat"] if s in form.getlist("foto_chat")]
            if "propuesta" in sabe:
                ver_chats.c.cerrar_propuesta(sabe["propuesta"], "anotada", id)
        try:
            for f in fotos:
                await asyncio.to_thread(pedidos.agregar_foto, id, f, "referencia", sesion["usuario"])
        except Conflicto as e:  # el pedido ya quedó: solo falló la foto
            return pagina(ver.ficha(sesion, pedidos.pedido(id), ("error", f"El pedido quedó anotado, pero la foto no: {e}")))
        return ir(f"/panel/pedidos/{id}", "anotado")

    @ruta("/panel/pedidos/{id:int}", ["GET"], equipo=True)
    async def pedido(request, sesion):
        return pagina(ver.ficha(sesion, pedidos.pedido(request.path_params["id"]), aviso_de(request)))

    @ruta("/panel/pedidos/{id:int}/editar", ["GET", "POST"], equipo=True)
    async def pedido_editar(request: Request, sesion, form=None):
        p = pedidos.pedido(request.path_params["id"])
        if form is None:
            return pagina(ver.editar(sesion, p))
        c = campos_de(form)
        try:
            c["precio_centavos"] = dinero(form.get("precio"))
            pedidos.cambiar(p["id"], numero(form, "version", "Actualizá la página."), c, sesion["usuario"])
        except Conflicto as e:
            return pagina(ver.editar(sesion, p | c | {"version": form.get("version")}, ("error", str(e)),
                                     str(form.get("precio", ""))), 409)
        return ir(f"/panel/pedidos/{p['id']}", "guardado")

    @ruta("/panel/pedidos/{id:int}/hacer", ["POST"], equipo=True)
    async def pedido_hacer(request: Request, sesion, form):
        """Todos los botones de la ficha. Si algo no cuadra, muestra cómo quedó y por qué."""
        id, que, usuario = request.path_params["id"], str(form.get("que", "")), sesion["usuario"]
        ok = {"devolver": "devuelto", "cancelar": "cancelado", "confirmar": "confirmado", "pagar": "pago",
              "anular": "anulado", "foto": "foto"}.get(que)
        try:
            version = 0 if que in ("pagar", "anular", "foto") else numero(form, "version", "Actualizá la página.")
            if que == "avanzar":
                ok = pedidos.avanzar(id, version, usuario, form.get("igual") == "1")
            elif que == "cobrar":  # cobra lo que falta y entrega, en un toque
                p = pedidos.pedido(id)
                saldo = p["saldo"]
                if p["version"] != version or saldo != numero(form, "saldo", "Actualizá la página."):
                    raise Conflicto("El pedido cambió mientras lo veías. Revisalo antes de cobrar.")
                if saldo:
                    pedidos.pagar(id, saldo, str(form.get("metodo", "")), usuario, str(form.get("llave", "")))
                ok = pedidos.avanzar(id, version, usuario)
            elif que == "devolver":
                pedidos.devolver(id, version, usuario)
            elif que == "cancelar":
                pedidos.cancelar(id, version, usuario, str(form.get("motivo", "")))
            elif que == "confirmar":
                pedidos.confirmar(id, version, usuario)
            elif que == "pagar":
                metodo = str(form.get("metodo", ""))
                if metodo not in METODOS:
                    raise Conflicto("Elegí cómo pagó.")
                pedidos.pagar(id, dinero(form.get("monto"), vacio=False), metodo, usuario, str(form.get("llave", "")))
            elif que == "anular":
                pedidos.anular_pago(id, numero(form, "pago", "Falta el pago."), usuario)
            elif que == "foto":
                archivos = await subir(form.getlist("fotos"), lambda b: b)
                if not archivos:
                    raise Conflicto("Elegí una foto.")
                for f in archivos:
                    await asyncio.to_thread(pedidos.agregar_foto, id, f, "diseno" if form.get("clase") == "diseno"
                                            else "referencia", usuario)
            else:
                raise Conflicto("Esa acción no existe.")
        except Conflicto as e:
            return pagina(ver.ficha(sesion, pedidos.pedido(id), ("error", str(e))), 409)
        return ir({"mostrador": "/panel/mostrador", "pedidos": "/panel/pedidos", "hoy": sitio.vista.inicio(sesion)}.get(str(form.get("volver")), f"/panel/pedidos/{id}"), ok)

    @ruta("/panel/pedidos/foto/{sha}", ["GET"], equipo=True)
    async def pedido_foto(request, sesion):
        archivo = pedidos.ruta_foto(request.path_params["sha"], chica="m" in request.query_params)
        if not archivo.is_file():
            raise NoExiste("Esa foto ya no está: se borran 60 días después de cerrar el pedido.")
        return FileResponse(archivo, media_type="image/jpeg",
                            headers={"Cache-Control": "private, max-age=86400"})

    # -- calculadora -----------------------------------------------------------------------

    @ruta("/panel/calcular", ["GET", "POST"], equipo=True, maximo=paginas.MAX_MB * 1024 * 1024)
    async def calcular(request: Request, sesion, form=None):
        if form is None:
            return pagina(ver.calcular(sesion, {"paginas": request.query_params.get("paginas", "")[:6]}, aviso=aviso_de(request)))
        que = str(form.get("que", ""))
        try:
            if que in ("tarifa", "quitar"):
                if not sesion["dueno"]:
                    raise Conflicto("Los precios los cambia solo el dueño.")
                if que == "quitar":
                    pedidos.quitar_tarifa(numero(form, "tarifa", "Falta la tarifa."))
                    return ir("/panel/calcular", "sin-tarifa")
                pedidos.guardar_tarifa(str(form.get("nombre", "")), numero(form, "desde", "¿Desde cuántas páginas vale?"),
                                       dinero(form.get("precio"), vacio=False))
                return ir("/panel/calcular", "tarifa")
            archivo = form.get("pdf")
            if getattr(archivo, "filename", None):
                # Pasa por un archivo temporal que desaparece al terminar: el documento del cliente no se guarda.
                cuantas = await asyncio.to_thread(paginas.contar, archivo.file)
            else:
                cuantas = numero(form, "paginas", "Escribí cuántas páginas son o subí el PDF.")
            r = pedidos.cotizar(str(form.get("nombre", "")), cuantas, numero(form, "copias", "¿Cuántas copias?"))
        except Conflicto as e:
            return pagina(ver.calcular(sesion, dict(form), aviso=("error", str(e))), 409)
        return pagina(ver.calcular(sesion, dict(form), r))

    # -- del dueño -------------------------------------------------------------------------

    @ruta("/panel/ajustes", ["GET"], equipo=True)
    async def ajustes(request, sesion):
        return pagina(ver.ajustes(sesion))

    @ruta("/panel/pedidos/numeros", ["GET"])
    async def pedidos_numeros(request, sesion):
        return pagina(ver.numeros(sesion))

    @ruta("/panel/equipo", ["GET", "POST"])
    async def equipo(request: Request, sesion, form=None):
        def ver_equipo(aviso):
            casa = f"https://{sitio.propio}" if sitio.propio and sitio.segura else str(request.base_url).rstrip("/")
            return ver.equipo(sesion, f"{casa}/panel/turno/{pedidos.enlace()}", aviso)
        if form is None:
            return pagina(ver_equipo(aviso_de(request)))
        que, nombre = form.get("que"), str(form.get("nombre", ""))
        try:
            if que == "sacar":
                pedidos.desactivar_usuario(nombre)
                return ir("/panel/equipo", "fuera")
            if que == "enlace":
                pedidos.enlace(nuevo=True)
                return ir("/panel/equipo", "enlace")
            if sitio.acceso.es_dueno(nombre):
                raise Conflicto("Ese es tu propio usuario. Elegí otro nombre.")
            await asyncio.to_thread(pedidos.agregar_persona, nombre)
        except Conflicto as e:
            return pagina(ver_equipo(("error", str(e))), 409)
        return ir("/panel/equipo", "usuario")

    if not sitio.vista.con_publicaciones:
        @ruta("/panel", ["GET"], equipo=True)
        async def raiz(request, sesion):
            return ir(sitio.vista.inicio(sesion))
