"""O campus completo cobre o inventário do mapa e respeita todas as invariantes."""
import importlib.util
from collections import Counter

from campus_domain import validar_modelo
from tests.comum import RAIZ, carregar

spec = importlib.util.spec_from_file_location("mapa", RAIZ / "tools/dados_mapa_campus.py")
MAPA = importlib.util.module_from_spec(spec); spec.loader.exec_module(MAPA)
COMPLETO = carregar("examples/valid/modelo-campus-completo.json")


def test_campus_completo_valido():
    assert validar_modelo(COMPLETO).valido


def test_inventario_do_mapa_presente():
    internas = {o["numeroMapa"] for o in COMPLETO["objetos"] if o.get("localizacao") == "interna"}
    externas = {o["numeroMapa"] for o in COMPLETO["objetos"] if o.get("localizacao") == "externa"}
    assert {n for n, *_ in MAPA.INTERNAS} | {9, 31, 40, 41} == internas
    assert {e[0] for e in MAPA.EXTERNAS} | {40, 358} == externas


def test_sete_portarias_e_contagens():
    portarias = sorted(o["numeroPortaria"] for o in COMPLETO["objetos"] if o.get("categoria") == "portaria")
    assert portarias == [1, 2, 3, 4, 5, 6, 7]
    assert Counter(o["tipo"] for o in COMPLETO["objetos"])["Edificacao"] == 53


def test_campus_pequeno_e_subconjunto_do_completo():
    pequeno = carregar("examples/valid/modelo-campus-higienopolis.json")
    ids = {o["id"] for o in COMPLETO["objetos"]}
    assert {o["id"] for o in pequeno["objetos"]} <= ids and pequeno["campus"] == COMPLETO["campus"]
