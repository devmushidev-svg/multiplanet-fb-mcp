"""Datos de EJEMPLO. Nombres, precios y números son inventados; solo se cargan en modo simulado."""

from __future__ import annotations

import io
import secrets
from datetime import timedelta

from PIL import Image, ImageDraw, ImageFont

from .datos import Almacen, iso
from .pedidos import Pedidos


def _dibujo(tema: str, fondo: str, color: str) -> bytes:
    im = Image.new("RGB", (1200, 1200), fondo)
    d = ImageDraw.Draw(im)
    if tema == "flores":
        for x, y in ((420, 430), (780, 430), (600, 300), (600, 560)):
            d.line((x, y, 600, 1000), fill="#3f7d52", width=16)
        for x, y in ((420, 430), (780, 430), (600, 300), (600, 560)):
            for dx, dy in ((-62, 0), (62, 0), (0, -62), (0, 62)):
                d.ellipse((x + dx - 62, y + dy - 62, x + dx + 62, y + dy + 62), fill=color)
            d.ellipse((x - 38, y - 38, x + 38, y + 38), fill="#f6d36b")
        d.polygon(((470, 760), (730, 760), (640, 1010), (560, 1010)), fill="#ffffff")
    elif tema == "globos":
        for x, y, c in ((400, 420, color), (790, 400, "#f6b73c"), (600, 290, "#ffffff")):
            d.line((x, y + 150, 600, 1000), fill="#5b6472", width=6)
            d.ellipse((x - 135, y - 165, x + 135, y + 165), fill=c)
    else:  # regalo
        d.rectangle((330, 480, 870, 960), fill=color)
        d.rectangle((290, 400, 910, 510), fill=color, outline=fondo, width=8)
        d.rectangle((560, 400, 640, 960), fill="#f6d36b")
        d.ellipse((430, 270, 600, 410), outline="#f6d36b", width=36)
        d.ellipse((600, 270, 770, 410), outline="#f6d36b", width=36)
    d.rectangle((0, 1070, 1200, 1200), fill="#17212b")
    d.text((600, 1135), "FOTO DE EJEMPLO", fill="#ffffff", anchor="mm", font=ImageFont.load_default(58))
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return buf.getvalue()


def cargar(a: Almacen) -> bool:
    """Solo en modo simulado y solo si la base está vacía."""
    if not a.simulado or a.listar(limite=1) or a.productos():
        return False
    ahora = a.reloj()
    hoy = ahora.astimezone(a.tz).date()
    flores, globos, regalo = (a.guardar_foto(_dibujo(*x)) for x in (
        ("flores", "#fbe9ef", "#c93f6e"), ("globos", "#dcecf7", "#2f6fb5"), ("regalo", "#eaf3e6", "#a03a3a")))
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
    p.agregar_foto(topper, _dibujo("flores", "#fbe9ef", "#c93f6e"), "referencia", yo)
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
