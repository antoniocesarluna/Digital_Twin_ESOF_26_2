"""Georreferência do campus: prédios medidos no lugar certo, ruas medidas e quarteirão real."""
import ast

from pyproj import Transformer
from shapely.geometry import LineString, Point, Polygon, shape

from tests.comum import RAIZ, carregar

PARA_UTM = Transformer.from_crs("EPSG:4326", "EPSG:31983", always_xy=True)


def _constante(nome):
    arvore = ast.parse((RAIZ / "tools/build_contract.py").read_text("utf-8"))
    for no in arvore.body:
        if isinstance(no, ast.Assign) and getattr(no.targets[0], "id", "") == nome:
            return ast.literal_eval(no.value)
    raise AssertionError(f"{nome} não encontrado em tools/build_contract.py")


def _utm(pontos): return [PARA_UTM.transform(*ll) for ll in pontos]


MEDIDOS = {n: Point(PARA_UTM.transform(*ll)) for n, ll in _constante("EXTERNOS_MEDIDOS").items()}
RUAS = {k: LineString(_utm(v)) for k, v in _constante("RUAS_MEDIDAS").items()}
QUARTEIRAO = Polygon(_utm(_constante("PERIMETRO_MEDIDO")))
MODELO = carregar("examples/valid/modelo-campus-completo.json")
EDIFICACOES = [o for o in MODELO["objetos"] if o["tipo"] == "Edificacao"]
VIAS = {o["id"].rsplit(":", 1)[1]: shape(o["geometria"]) for o in MODELO["objetos"] if o["tipo"] == "Via"}


def test_predios_medidos_contem_o_ponto_medido():
    for o in EDIFICACOES:
        if o["localizacao"] == "externa" and o["numeroMapa"] in MEDIDOS:
            assert shape(o["geometria"]).distance(MEDIDOS[o["numeroMapa"]]) < 3, o["numeroMapa"]  # ponto na fachada ou na calçada
    medidos = {o["numeroMapa"] for o in EDIFICACOES if o["localizacao"] == "externa"} & set(MEDIDOS)
    assert medidos == set(MEDIDOS)


def test_vias_seguem_o_tracado_medido():
    for slug, rua in RUAS.items():
        assert VIAS[slug].hausdorff_distance(rua) < 1, slug


def test_perimetro_e_o_quarteirao_medido():
    assert shape(MODELO["campus"]["perimetro"]).symmetric_difference(QUARTEIRAO).area < 5


def test_internas_dentro_e_externas_fora_do_quarteirao():
    for o in EDIFICACOES:
        g = shape(o["geometria"])
        if o["localizacao"] == "interna":
            assert QUARTEIRAO.buffer(0.5).covers(g), o["numeroMapa"]
        else:
            assert g.intersection(QUARTEIRAO).area < 0.5, o["numeroMapa"]


def test_nenhuma_edificacao_invade_rua():
    for o in EDIFICACOES:
        g = shape(o["geometria"])
        for slug, rua in RUAS.items():
            assert not g.intersects(rua), (o["numeroMapa"], slug)
