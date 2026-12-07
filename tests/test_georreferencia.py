"""Georreferenciamento do mapa oficial: os pontos de controle medidos no satélite ficam onde devem ficar."""
import ast

from conftest import RAIZ, carregar
from pyproj import Transformer
from shapely.geometry import LineString, Point, shape

PARA_UTM = Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)


def _pontos_controle():
    arvore = ast.parse((RAIZ / "tools/build_contract.py").read_text("utf-8"))
    for no in arvore.body:
        if isinstance(no, ast.Assign) and getattr(no.targets[0], "id", "") == "PONTOS_CONTROLE":
            return {ref: Point(PARA_UTM.transform(*lonlat)) for _, lonlat, ref in ast.literal_eval(no.value)}
    raise AssertionError("PONTOS_CONTROLE não encontrado em tools/build_contract.py")


PONTOS = _pontos_controle()
MODELO = carregar("examples/valid/modelo-campus-completo.json")
OBJETOS = {o["id"]: o for o in MODELO["objetos"]}
U = "urn:upm:campus-hig:"


def test_ha_pontos_de_controle_suficientes_para_o_ajuste_afim():
    assert len(PONTOS) >= 4


def test_edificios_de_referencia_ficam_sobre_o_ponto_medido():
    for ref, objeto in (("telhado piramidal do Ed. 01 (CHCM)", "edificacao:01"),
                        ("telhado piramidal do Ed. 03 (FDIR)", "edificacao:03")):
        assert shape(OBJETOS[U + objeto]["geometria"]).centroid.distance(PONTOS[ref]) < 15, ref


def test_cruzamentos_medidos_ficam_junto_a_rua_da_consolacao():
    consolacao = LineString(OBJETOS[U + "via:rua-da-consolacao"]["geometria"]["coordinates"])
    for ref in ("cruzamento R. Maria Antônia x R. da Consolação", "cruzamento R. Piauí x R. da Consolação"):
        assert consolacao.distance(PONTOS[ref]) < 25, ref


def test_perimetro_contem_os_pontos_internos():
    perimetro = shape(MODELO["campus"]["perimetro"])
    for ref in ("telhado piramidal do Ed. 01 (CHCM)", "telhado piramidal do Ed. 03 (FDIR)", "centro das quadras esportivas 52"):
        assert perimetro.contains(PONTOS[ref]), ref
