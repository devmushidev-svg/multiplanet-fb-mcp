from datetime import date

import pytest

from panel.precios import buscar, revisar

DIA = date(2030, 5, 10)


def producto(precio=350_00, **k):
    return {"nombre": "Ramo", "precio_centavos": precio, "activo": 1, "vigente_desde": None, "vigente_hasta": None, **k}


@pytest.mark.parametrize("texto,esperado", [
    ("Ramo a L 350", [350_00]), ("L.350.00", [350_00]), ("Lps. 1,250.50 hoy", [1250_50]), ("lps 1250", [1250_00]),
    ("L 1.250", [1250_00]), ("350 lempiras", [350_00]), ("Solo 350 Lps!", [350_00]), ("HNL 99", [99_00]),
    ("L 100 y L 200", [100_00, 200_00]), ("de L 100 a 200", [100_00, 200_00]), ("L 2 mil", [2000_00]),
    ("𝗟 𝟯𝟱𝟬", [350_00]), ("Ｌ３５０", [350_00]), ("L\u200b3\u200b50", [350_00]), ("*L 350*", [350_00]),
    ("Precio: 350", [350_00]), ("a solo 350 🎉", [350_00]), ("350 c/u", [350_00]), ("hoy 350.00", [350_00]),
])
def test_encuentra_precios(texto, esperado):
    assert buscar(texto).precios == esperado


@pytest.mark.parametrize("texto", [
    "Consultá el precio al 9999-9999", "Llamá al +504 9999-9999", "Abierto de 8:00 a 17:00", "Faltan solo 3 días",
    "A solo 2 cuadras del parque", "Sábado 14 de mayo 2030", "Tallas S, M, L 3 colores", "Medida 1.50 m",
    "Más de 200 globos", "Vale la pena visitarnos 2 veces",
])
def test_no_confunde_otros_numeros(texto):
    h = buscar(texto)
    assert (h.precios, h.problemas) == ([], [])


def test_precio_igual_pasa_y_distinto_no():
    assert revisar("Ramo L 350", [producto()], DIA).ok
    r = revisar("Ramo L 300", [producto()], DIA)
    assert not r.ok and "L 300.00" in r.problemas[0] and "L 350.00" in r.problemas[0]


def test_un_precio_bueno_no_tapa_uno_malo():
    assert not revisar("Antes L 500, ahora L 350", [producto()], DIA).ok


@pytest.mark.parametrize("texto", ["Ramo $20", "20 dólares", "trescientos lempiras", "mil quinientos lempiras"])
def test_lo_que_no_se_puede_comprobar_se_marca(texto):
    assert not revisar(texto, [producto()], DIA).ok


def test_precio_sin_producto_ligado():
    assert not revisar("Ramo L 350", [], DIA).ok


@pytest.mark.parametrize("cambios,ok", [
    ({"vigente_hasta": "2030-05-09"}, False), ({"vigente_hasta": "2030-05-10"}, True),
    ({"vigente_desde": "2030-05-11"}, False), ({"activo": 0}, False)])
def test_vigencia(cambios, ok):
    assert revisar("Ramo sin precio en el texto", [producto(**cambios)], DIA).ok is ok
