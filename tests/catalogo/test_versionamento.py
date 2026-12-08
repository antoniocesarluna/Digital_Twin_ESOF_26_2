"""Política de versionamento do contrato do catálogo (A-01): o detector exige o incremento correto."""

import copy
import importlib.util
import subprocess
import sys

import pytest

from tests.catalogo.apoio import CONTRATO, RAIZ

_spec = importlib.util.spec_from_file_location("detector_g4", RAIZ / "tools" / "detectar_breaking_change_catalogo.py")
detector = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(detector)
MAJOR, MINOR, PATCH = detector.MAJOR, detector.MINOR, detector.PATCH

BUSCA = CONTRATO["paths"]["/v1/objetos"]["get"]


def com_versao(doc, versao):
    doc = copy.deepcopy(doc)
    doc["info"]["version"] = versao
    return doc


def test_contrato_aprovado_e_a_versao_1_0_0():
    assert CONTRATO["info"]["version"] == "1.0.0"
    assert "aprovado" in CONTRATO["info"]["description"]


def test_sem_mudanca_nao_exige_versao():
    nivel, achados, ok = detector.avaliar(CONTRATO, copy.deepcopy(CONTRATO))
    assert (nivel, achados, ok) == (0, [], True)


def _remover_parametro_q(doc):
    op = doc["paths"]["/v1/objetos"]["get"]
    op["parameters"] = [p for p in op["parameters"] if p != {"$ref": "#/components/parameters/Q"}]


def _remover_rota_de_versao(doc):
    del doc["paths"]["/v1/objetos/{objetoId}/versoes/{versao}"]


def _parametro_obrigatorio(doc):
    doc["components"]["parameters"]["Tipo"]["required"] = True


def _restringir_enum(doc):
    doc["components"]["schemas"]["CategoriaUso"]["enum"].remove("misto")


def _exigir_credencial_na_saude(doc):
    del doc["paths"]["/saude"]["get"]["security"]


def _remover_resposta(doc):
    del doc["paths"]["/v1/objetos"]["get"]["responses"]["503"]


def _novo_campo_obrigatorio(doc):
    doc["components"]["schemas"]["Paginacao"]["required"].append("pagina")


@pytest.mark.parametrize("mudar", [_remover_parametro_q, _remover_rota_de_versao, _parametro_obrigatorio, _restringir_enum,
                                   _exigir_credencial_na_saude, _remover_resposta, _novo_campo_obrigatorio])
def test_mudanca_incompativel_exige_major(mudar):
    novo = copy.deepcopy(CONTRATO)
    mudar(novo)
    nivel, achados, ok = detector.avaliar(CONTRATO, com_versao(novo, "1.1.0"))
    assert nivel == MAJOR and achados and not ok
    assert detector.avaliar(CONTRATO, com_versao(novo, "2.0.0"))[2]


def _parametro_opcional(doc):
    doc["paths"]["/v1/objetos"]["get"]["parameters"].append(
        {"name": "ordem", "in": "query", "schema": {"type": "string", "enum": ["iri", "nome"]}})


def _valor_novo_no_enum(doc):
    doc["components"]["schemas"]["Revestimento"]["enum"].append("saibro")


def _rota_nova(doc):
    doc["paths"]["/v1/categorias"] = {"get": {"responses": {"200": {"description": "ok"}}}}


@pytest.mark.parametrize("mudar", [_parametro_opcional, _valor_novo_no_enum, _rota_nova])
def test_mudanca_compativel_exige_minor(mudar):
    novo = copy.deepcopy(CONTRATO)
    mudar(novo)
    nivel, _, ok = detector.avaliar(CONTRATO, com_versao(novo, "1.0.1"))
    assert nivel == MINOR and not ok
    assert detector.avaliar(CONTRATO, com_versao(novo, "1.1.0"))[2]


def test_so_descricao_exige_patch():
    novo = copy.deepcopy(CONTRATO)
    novo["paths"]["/v1/objetos"]["get"]["summary"] = "Buscar objetos publicados no catálogo"
    assert detector.avaliar(CONTRATO, novo)[:1] == (PATCH,) and not detector.avaliar(CONTRATO, novo)[2]
    assert detector.avaliar(CONTRATO, com_versao(novo, "1.0.1"))[2]


def test_versao_fora_do_formato_e_recusada():
    with pytest.raises(ValueError):
        detector.versao(com_versao(CONTRATO, "1.0"))


def test_cli_sem_contrato_na_base_nao_bloqueia():
    base_vazia = subprocess.run(["git", "hash-object", "-t", "tree", "/dev/null"], cwd=RAIZ, capture_output=True, text=True).stdout.strip()
    resultado = subprocess.run([sys.executable, "tools/detectar_breaking_change_catalogo.py", "--base", base_vazia],
                               cwd=RAIZ, capture_output=True, text=True)
    assert resultado.returncode == 0 and "nada a comparar" in resultado.stdout
