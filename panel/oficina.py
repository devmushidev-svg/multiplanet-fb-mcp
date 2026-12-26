"""Qué está haciendo cada agente ahora mismo, para dibujarlo en la oficina. Solo mira: no cambia nada."""

from __future__ import annotations

import json
from datetime import datetime

from .archivos import url
from .cola import DESDE, ROLES, Cola
from .datos import PAGINAS, Almacen
from .html import Html, h
from .pedidos import Pedidos

HACIENDO = {"investigar": "Buscando ideas", "escribir": "Escribiendo", "imagen": "Haciendo la imagen",
            "criticar": "Buscando errores", "video": "Armando el video", "analizar": "Sacando cuentas",
            "atender": "Leyendo chats"}
HECHO = {"investigar": "Ideas listas", "escribir": "Texto listo", "imagen": "Imagen lista", "criticar": "Ya la revisé",
         "video": "Video listo", "analizar": "Reglas nuevas", "atender": "Chats leídos"}
ORDEN = ("reservada", "fallida", "lista", "hecha")  # si tiene varias tareas, se muestra lo más urgente
ANIMO = {"reservada": "trabaja", "fallida": "falla", "lista": "espera", "hecha": "hecho"}


def hora_del_cielo(ahora: datetime) -> str:
    """El color del cielo según la hora de Honduras."""
    return "alba" if 5 <= ahora.hour < 7 else "dia" if 7 <= ahora.hour < 17 else "tarde" if 17 <= ahora.hour < 19 else "noche"


def _agente(rol: str, tareas: list[dict], con_direccion: bool, encendida: bool, ahora: datetime) -> dict:
    suyas = [t for t in tareas if t["tipo"] == ROLES[rol][1]]
    for estado in ORDEN:
        ts = [t for t in suyas if t["estado"] == estado]
        if not ts:
            continue
        t = ts[-1]
        dice = {"reservada": HACIENDO[t["tipo"]], "fallida": "Algo falló", "lista": "Esperando su turno",
                "hecha": HECHO[t["tipo"]]}[estado]
        detalle = t["error"] if estado == "fallida" else t["pagina"] and PAGINAS[t["pagina"]]
        borrador = next((x["borrador_id"] for x in reversed(ts) if x["borrador_id"]), None)
        return {"estado": ANIMO[estado], "dice": dice, "detalle": detalle or "", "borrador": borrador}
    if not con_direccion:
        dice = "Falta conectarlo"
    elif rol == "atencion":  # no depende del trabajo diario
        dice = "Sin chats nuevos"
    elif not encendida:
        dice = "Descansando"
    elif rol == "analista" and ahora.weekday():
        dice = "Vuelve el lunes"
    elif ahora.time() < DESDE:
        dice = "Durmiendo"
    else:
        return {"estado": "libre", "dice": "Hoy no tiene tareas", "detalle": "", "borrador": None}
    return {"estado": "duerme", "dice": dice, "detalle": "", "borrador": None}


def estado(almacen: Almacen, cola: Cola, pedidos: Pedidos) -> dict:
    ahora = almacen.reloj().astimezone(almacen.tz)
    tareas, direcciones, encendida = cola.tareas(), cola.direcciones(), cola.encendida()
    pendientes = almacen.listar(("pendiente",))
    foto = next((b["fotos"][0] for b in pendientes if b["fotos"]), None)
    return {"hora": hora_del_cielo(ahora), "bandeja": len(pendientes), "pedidos": len(pedidos.abiertos()),
            "foto": foto and f"/panel/foto/{foto}?m=1",
            "agentes": {r: _agente(r, tareas, r in direcciones, encendida, ahora) for r in ROLES}}


def resumen(e: dict) -> str:
    cuenta = {a: sum(x["estado"] == a for x in e["agentes"].values()) for a in ("trabaja", "falla", "espera", "hecho")}
    partes = [f"{cuenta[a]} {uno if cuenta[a] == 1 else varios}" for a, uno, varios in (
        ("trabaja", "trabajando", "trabajando"), ("falla", "con problemas", "con problemas"),
        ("espera", "esperando", "esperando"), ("hecho", "listo", "listos")) if cuenta[a]]
    return ", ".join(partes[:2]) or "Todos descansando"


def retrato(rol: str, clase: str = "retrato") -> Html:
    return h("img", src=url(f"{rol}.webp"), alt="", width=240, height=240, class_=clase)


def escena(e: dict, *encima) -> Html:
    """El 3D es un adorno de esto: sin JavaScript quedan el dibujo fijo y los mismos enlaces."""
    noche = e["hora"] == "noche"
    return h(
        "section",
        h("div",
          h("img", src=url(f"oficina-{'noche' if noche else 'dia'}.webp"), width=1000, height=800, class_="oficina-fija",
            alt="La oficina de Multiplanet, con un escritorio para cada agente"),
          (h("a", h("span", h("b", ROLES[r][0]), h("small", x["dice"]), class_="globito"), href=f"/panel/agentes#{r}", data_rol=r,
             data_animo=x["estado"], class_="marca-agente") for r, x in e["agentes"].items()),
          h("a", h("b", e["bandeja"]), h("span", "por aprobar"), href="/panel/revisar", data_lugar="bandeja", class_="marca-lugar"),
          h("a", h("b", e["pedidos"]), h("span", "pedidos"), href="/panel/pedidos", data_lugar="pedidos", class_="marca-lugar"),
          class_="oficina-escena"),
        encima,
        h("div", h("p", resumen(e), class_="oficina-dice", aria_live="polite"),
          h("button", "Ver un día", type="button", data_simular=True, class_="solo-js"), class_="oficina-pie"),
        class_="oficina", data_estado=json.dumps(e, ensure_ascii=False), data_fuente="/panel/oficina.json", data_hora=e["hora"],
        data_aire=104, aria_label="La oficina de los agentes")


def hojas(e: dict) -> list[Html]:
    """Lo que se abre al tocar a un agente."""
    def hoja(rol: str, x: dict) -> Html:
        return h("div", retrato(rol),
                 h("div", h("h2", ROLES[rol][0]), h("p", ROLES[rol][2]),
                   h("p", h("b", x["dice"]), x["detalle"] and f" · {x['detalle']}", class_=f"animo {x['estado']}")),
                 h("div", x["borrador"] is not None and h("a", "Ver lo que hizo", href=f"/panel/borradores/{x['borrador']}",
                                                          class_="boton principal"),
                   h("a", "Conectarlo" if x["dice"] == "Falta conectarlo" else "Ajustarlo", href=f"/panel/agentes#{rol}",
                     class_="boton" + ("" if x["borrador"] is not None else " principal")),
                   h("button", "Cerrar", type="button", popovertarget=f"hoja-{rol}", popovertargetaction="hide"), class_="botones"),
                 class_="hoja-agente", id=f"hoja-{rol}", popover="auto")
    return [hoja(r, x) for r, x in e["agentes"].items()]
