"""Publicar y leer resultados con Facebook de verdad, contra un Meta de mentira: nada sale a internet."""

import asyncio
import json
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import httpx
import pytest
from conftest import CLAVE, foto

import server
from panel import NoConectada, NoSePudo
from panel.datos import Almacen
from panel.medidor import Medidor
from panel.publicador import Publicador

POST = "111_222"


@pytest.fixture
def real(tmp_path, reloj):
    a = Almacen(tmp_path, ZoneInfo("America/Tegucigalpa"), False, reloj)
    a.arrepentirse = timedelta(0)
    return a


@pytest.fixture
def meta(monkeypatch, real):
    """Contesta como la Graph API y guarda lo que le piden."""
    class Meta:
        pedidos, alcance, posts = [], {"post_total_media_view_unique": 340}, []
        falla_alcance = falla_posts = None

        async def pedir(self, metodo, url, params=None, data=None, files=None):
            ruta = str(url).split("/v", 1)[1].split("/", 1)[1]
            Meta.pedidos.append((metodo, ruta, data or params))
            cuerpo = {"id": "foto_1"}
            if ruta.endswith("/feed"):
                cuerpo = {"id": POST}
            elif ruta.endswith("/videos"):
                cuerpo = {"id": "987"}
            elif ruta.endswith("/posts"):
                cuerpo = self.falla_posts or {"data": self.posts}
            elif ruta.endswith("/insights"):
                clave = params["metric"]
                cuerpo = self.falla_alcance or (
                    {"data": [{"name": clave, "values": [{"value": self.alcance[clave]}]}]} if clave in self.alcance else
                    {"error": {"code": 100, "message": "(#100) The value must be a valid insights metric"}})
            return httpx.Response(400 if "error" in cuerpo else 200, json=cuerpo)

    m = Meta()
    Meta.pedidos = []

    class Panel:
        almacen = real
    monkeypatch.setattr(server, "PANEL", Panel)
    monkeypatch.setattr(server, "PAGINAS", {"tocoa": ("111", "ficha-inventada")})
    monkeypatch.setattr(server, "DRY_RUN", False)
    monkeypatch.setattr(server, "PANEL_PUBLICAR", True)

    async def pedir(self, metodo, url, **k):
        return await m.pedir(metodo, url, **k)
    monkeypatch.setattr(httpx.AsyncClient, "request", pedir)
    return m


def en_meta(id=POST, dias=3, **mas):
    cuando = datetime(2030, 5, 10, 18, tzinfo=timezone.utc) - timedelta(days=dias)
    return {"id": id, "message": f"Texto {id}", "created_time": f"{cuando:%Y-%m-%dT%H:%M:%S}+0000",
            "permalink_url": f"https://www.facebook.com/{id}", "reactions": {"summary": {"total_count": 12}},
            "comments": {"summary": {"total_count": 3}}, **mas}


def publicar(a, **k):
    id = a.crear_borrador("Hola Tocoa", "tocoa", "Claude", [a.guardar_foto(foto())], **k)
    a.aprobar(id, 1, "mario")
    asyncio.run(Publicador(a, server._publicar_aprobado).una_vuelta())
    return id


def medir(a, leer=None):
    async def sin_foto(url):
        return None
    return asyncio.run(Medidor(a, leer or server._leer_posts, sin_foto).una_vuelta())


def test_lo_aprobado_sale_en_la_pagina(real, meta):
    id = publicar(real)
    b = real.borrador(id)
    assert b["estado"] == "publicado" and b["publicacion"]["post_id"] == POST and not b["publicacion"]["simulado"]
    assert [(m, r) for m, r, _ in meta.pedidos] == [("POST", "111/photos"), ("POST", "111/feed")]
    datos = meta.pedidos[-1][2]
    assert datos["message"] == "Hola Tocoa" and json.loads(datos["attached_media[0]"]) == {"media_fbid": "foto_1"}
    asyncio.run(Publicador(real, server._publicar_aprobado).una_vuelta())
    assert len(meta.pedidos) == 2  # nunca dos veces


def test_sin_el_interruptor_no_sale_nada(real, meta, monkeypatch):
    monkeypatch.setattr(server, "PANEL_PUBLICAR", False)
    assert real.borrador(publicar(real))["estado"] == "fallido" and not meta.pedidos


def test_lo_aprobado_en_prueba_no_sale_de_verdad(meta):
    from panel import Rechazada
    with pytest.raises(Rechazada):
        asyncio.run(server._publicar_aprobado({"simulado": 1}))
    assert not meta.pedidos


def test_trae_los_numeros_de_todo_lo_publicado(real, meta):
    id = publicar(real)
    meta.posts = [en_meta(shares={"count": 4}), en_meta("111_333", 5)]  # la segunda salió desde ChatGPT
    assert medir(real) == 2 and medir(real) == 2  # repetir no duplica
    mia, otra = real.resultados()
    assert (mia["borrador_id"], mia["alcance"], mia["reacciones"], mia["comentarios"], mia["compartidos"]) == (id, 340, 12, 3, 4)
    assert mia["foto"] and otra["borrador_id"] is None and otra["compartidos"] == 0 and otra["enlace"].endswith("111_333")
    assert real.medicion()["falla"] == ""


def test_el_video_se_reconoce_por_su_numero(real, meta):
    id = publicar(real)
    with real.tx() as cx:
        cx.execute("UPDATE publicaciones SET post_id='987'")
    meta.posts = [en_meta("111_555", attachments={"data": [{"target": {"id": "987"}}]})]
    medir(real)
    assert [r["borrador_id"] for r in real.resultados()] == [id]


def test_usa_la_medida_vieja_si_no_hay_nueva(real, meta):
    meta.posts, meta.alcance = [en_meta()], {"post_impressions_unique": 77}
    medir(real)
    assert real.resultados()[0]["alcance"] == 77


def test_sin_permiso_de_alcance_quedan_los_demas_numeros(real, meta):
    meta.posts = [en_meta(), en_meta("111_333")]
    meta.falla_alcance = {"error": {"code": 200, "message": "falta permiso"}}
    medir(real)
    assert [(r["alcance"], r["reacciones"]) for r in real.resultados()] == [(None, 12)] * 2
    assert "cuánta gente" in real.medicion()["falla"] and "read_insights" in real.medicion()["falla"]
    assert sum(r.endswith("/insights") for _, r, _ in meta.pedidos) == 1  # no insiste


def test_si_facebook_falla_no_se_borra_lo_que_habia(real, meta):
    meta.posts = [en_meta()]
    medir(real)
    meta.falla_posts = {"error": {"code": 190, "message": "venció ficha-inventada"}}
    assert medir(real) == 0
    assert real.resultados()[0]["alcance"] == 340 and "venció" in real.medicion()["falla"]


def test_pagina_sin_conectar_no_es_un_error(real):
    async def leer(pagina):
        raise NoConectada if pagina == "tocoa" else NoSePudo("explicación")
    medir(real, leer)
    assert real.medicion()["falla"] == "Multiplanet Floristería: explicación"


@pytest.mark.parametrize("url", ["http://x.fbcdn.net/a.jpg", "https://example.com/a.jpg", "https://fbcdn.net.example.com/a",
                                 "https://169.254.169.254/"])
def test_solo_baja_fotos_de_facebook(url):
    assert asyncio.run(server._bajar_foto(url)) is None


def test_los_agentes_ven_que_funciono(real, meta, reloj):
    from panel.cola import Cola
    c = Cola(real)
    with real._conexion() as cx:
        assert c._en_facebook(cx, "tocoa") == {}
    meta.posts = [en_meta(f"111_{i}", 3 + i) for i in range(9)] + [en_meta("111_99", 1)]
    medir(real)
    with real._conexion() as cx:
        d = c._en_facebook(cx, "tocoa")
        assert d["medidas"] == 9 and len(d["mejores"]) == 5 and len(d["peores"]) == 3  # la de ayer todavía no cuenta
        assert c._en_facebook(cx, "floristeria") == {}


def test_pantallas_en_modo_real(tmp_path, monkeypatch):
    """El servidor entero en modo real con el interruptor: sin ejemplos, y Resultados dice de dónde sale."""
    from test_servidor import HASH, correr
    r = correr(DATA_DIR=str(tmp_path), **HASH, FB_DRY_RUN="0", FB_PAGE_ID="1", FB_PAGE_TOKEN="inventado", PANEL_PUBLICAR="1")
    assert r["panel"] is True and "/panel/revisar" in r["rutas"] and "crear_borrador" in r["tools"]
    assert not [t for t in r["tools"] if "aprobar" in t]
    assert sorted(x.name for x in tmp_path.glob("*.db")) == ["chats.db", "panel.db", "pedidos.db"]
    assert not Almacen(tmp_path, ZoneInfo("America/Tegucigalpa"), False).listar()
