"""Datos de EJEMPLO. Nombres, precios y números son inventados; solo se cargan en modo simulado."""

from __future__ import annotations

import json
import secrets
from datetime import timedelta
from pathlib import Path

from .cola import ROLES, Cola
from .datos import Almacen, iso
from .pedidos import Pedidos


def _foto(tema: str) -> bytes:
    """Imágenes en 3D hechas para probar (arte/dibujar.mjs). No son productos de la tienda."""
    return (Path(__file__).parent / "ejemplos" / f"{tema}.jpg").read_bytes()


def cargar(a: Almacen) -> bool:
    """Solo en modo simulado y solo si la base está vacía."""
    if not a.simulado or a.listar(limite=1) or a.productos():
        return False
    ahora = a.reloj()
    hoy = ahora.astimezone(a.tz).date()
    flores, globos, regalo = (a.guardar_foto(_foto(x)) for x in ("flores", "globos", "regalo"))
    ramo = a.guardar_producto("[EJEMPLO] Ramo de rosas", 111_00, flores, es_ejemplo=True)
    globo = a.guardar_producto("[EJEMPLO] Arreglo de globos", 222_00, globos, es_ejemplo=True)
    caja = a.guardar_producto("[EJEMPLO] Caja sorpresa", 333_00, regalo, hasta=(hoy - timedelta(days=2)).isoformat(),
                              es_ejemplo=True)

    def manana(dias: int, hora: int):
        return ahora.astimezone(a.tz).replace(hour=hora, minute=0, second=0, microsecond=0) + timedelta(days=dias)

    def crear(texto, pagina, autor, foto, producto=None, cuando=None, listo=True) -> int:
        return a.crear_borrador(f"[EJEMPLO] {texto}", pagina, autor, [foto] if foto else [],
                                [producto] if producto else [], cuando, listo, es_ejemplo=True)

    crear("Texto sin terminar para el fin de semana.", "tocoa", "ChatGPT", None, listo=False)
    crear("La caja sorpresa sigue en oferta a L 333.00 🎁", "tocoa", "ChatGPT", regalo, caja)
    crear("Arreglo de globos por solo L 199.00 🎈 Escribinos y lo preparamos hoy.", "tocoa", "ChatGPT", globos, globo,
          manana(2, 10))
    crear("Rosas frescas para sorprender a esa persona especial 🌹\n\nRamo de rosas: L 111.00\nEscribinos por mensaje "
          "y te lo dejamos listo.", "floristeria", "Claude", flores, ramo, manana(1, 9))
    a_tiempo = crear("Globos para tu fiesta: L 222.00 🎈", "tocoa", "Claude", globos, globo, manana(3, 9))
    a.aprobar(a_tiempo, 1, "Ejemplo")
    rechazado = crear("Texto que no gustó.", "floristeria", "ChatGPT", flores)
    a.rechazar(rechazado, 1, "Ejemplo", "Muy parecido al de ayer")

    # Publicaciones terminadas: se escriben directo, no pasan por Facebook.
    terminadas = (
        ("Gracias por acompañarnos esta semana 💐", "floristeria", flores, "publicado", 30, None, (1200, 85, 14, 9)),
        ("Nuevos colores de globos en la tienda.", "tocoa", globos, "publicado", 54, None, (860, 41, 6, 3)),
        ("Abrimos hasta las 6 de la tarde.", "tocoa", None, "fallido", 5,
         "[EJEMPLO] Meta respondió que falta un permiso.", None),
        ("Ideas de regalo para el fin de semana.", "floristeria", regalo, "desconocido", 3,
         "[EJEMPLO] Facebook no confirmó a tiempo. Puede que haya salido.", None),
    )
    for texto, pagina, foto, estado, horas, error, medidas in terminadas:
        id = crear(texto, pagina, "Claude", foto)
        cuando = iso(ahora - timedelta(hours=horas))
        a.aprobar(id, 1, "Ejemplo")
        with a.tx() as cx:
            pub = cx.execute("UPDATE publicaciones SET estado=?, sale=?, iniciado=?, terminado=?, post_id=?, error=? "
                             "WHERE borrador_id=? RETURNING id",
                             (estado, cuando, cuando, cuando, f"ejemplo_{id}" if estado == "publicado" else None, error,
                              id)).fetchone()[0]
            cx.execute("UPDATE borradores SET estado=?, creado=?, actualizado=? WHERE id=?", (estado, cuando, cuando, id))
            if medidas:
                cx.execute("INSERT INTO resultados (publicacion_id, medido, alcance, reacciones, comentarios, "
                           "compartidos, es_ejemplo) VALUES (?,?,?,?,?,?,1)", (pub, a.ahora(), *medidas))
    with a.tx() as cx:
        cx.execute("DELETE FROM actividad")  # se reemplaza por una historia de ejemplo legible
        for horas, tipo, actor, tarea, detalle, estado in (
            (1, "agente", "Claude", "Propuso 2 publicaciones", "[EJEMPLO] Una para cada página", "terminada"),
            (2, "agente", "ChatGPT", "Está preparando imágenes", "[EJEMPLO]", "en_curso"),
            (3, "sistema", "Sistema", "Quedó en duda", "[EJEMPLO] Facebook no confirmó a tiempo", "fallida"),
            (6, "agente", "ChatGPT", "Escribió 3 textos", "[EJEMPLO] Globos, caja sorpresa y uno sin terminar",
             "terminada"),
            (30, "persona", "Ejemplo", "Aprobó un borrador", "[EJEMPLO]", "terminada")):
            a._anotar(cx, tipo, actor, tarea, detalle, estado, es_ejemplo=True, creado=iso(ahora - timedelta(hours=horas)))
    return True


def cargar_pedidos(p: Pedidos) -> bool:
    """Pedidos inventados, para probar (los pide probar.sh). El servidor nunca los carga solo."""
    if p.abiertos() or p.tarifas():
        return False
    hoy, yo = p.local().date(), "Ejemplo"

    def crear(tipo, cliente, dias=None, hora="", **mas) -> int:
        dia = (hoy + timedelta(days=dias)).isoformat() if dias is not None else ""
        return p.crear({"tipo": tipo, "cliente": f"{cliente} (ejemplo)", "dia": dia, "hora": hora, **mas}, yo,
                       secrets.token_urlsafe(16))

    def paso(id: int) -> None:
        p.avanzar(id, p.pedido(id)["version"], yo, igual=True)

    topper = crear("topper", "Ana", 1, "15:00", datos={"nombre": "Sofía", "edad": "5", "tema": "Mariposas"},
                   precio_centavos=111_00, enlace="https://example.com/idea")
    p.agregar_foto(topper, _foto("flores"), "referencia", yo)
    paso(crear("impresion", "Colegio", 0, "17:00", detalle="Guías de matemática, engrapadas", precio_centavos=222_00))
    globos = crear("globos", "Don Luis", -1, "10:00", detalle="Arco dorado y blanco para graduación", precio_centavos=333_00)
    p.pagar(globos, 111_00, "Transferencia", yo, secrets.token_urlsafe(16))
    crear("documento", "Marta", detalle="Constancia de trabajo")
    crear("flores", "Carlos", 2, "09:00", detalle="Ramo de 12 rosas rojas")
    listo = crear("papeleria", "Rosa", 0, "18:00", detalle="20 invitaciones de cumpleaños", precio_centavos=111_00)
    paso(listo)
    paso(listo)
    for nombre, desde, centavos in (("Ejemplo: carta en negro", 1, 111), ("Ejemplo: carta en negro", 50, 99),
                                    ("Ejemplo: carta a color", 1, 999)):
        p.guardar_tarifa(nombre, desde, centavos)
    return True


def cargar_dia(cola: Cola) -> bool:
    """Un día de trabajo a medias, para que la oficina se vea viva al probar (lo pide probar.sh). Las direcciones que crea
    no las conoce nadie: ningún agente de verdad puede entrar con ellas."""
    a, dia = cola.a, cola.hoy()
    if not a.simulado or cola.tareas():
        return False
    cola.encender(True, "Ejemplo")
    for rol in ROLES:
        cola.nueva_direccion(rol, "Ejemplo")
    por_texto = {b["texto"].split()[1]: b for b in a.listar(("pendiente", "borrador"))}
    rosas, caja, nueva = (por_texto.get(x) for x in ("Rosas", "La", "Texto"))
    pasos = [("investigar", None, None, "hecha", {}), ("escribir", "floristeria", rosas, "hecha", {}),
             ("imagen", "floristeria", rosas, "hecha", {}), ("criticar", "floristeria", rosas, "hecha", {"fallas": []}),
             ("escribir", "tocoa", nueva, "hecha", {}), ("imagen", "tocoa", nueva, "reservada", None),
             ("criticar", "tocoa", caja, "reservada", None), ("video", "floristeria", None, "reservada", None),
             ("analizar", None, None, "lista", None)]
    ahora, limite = a.ahora(), iso(a.reloj() + timedelta(days=1))
    with a.tx() as cx:
        for tipo, pagina, b, estado, salida in pasos:
            cx.execute("INSERT INTO tareas (clave, dia, tipo, pagina, borrador_id, version, salida, estado, limite, creado, actualizado) "
                       "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                       (f"{dia}:{tipo}:{pagina or ''}:0", dia, tipo, pagina, b and b["id"], b and b["version"],
                        json.dumps(salida) if salida is not None else None, estado, limite, ahora, ahora))
    return True
