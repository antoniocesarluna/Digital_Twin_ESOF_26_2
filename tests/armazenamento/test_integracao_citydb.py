"""G2 de ponta a ponta: G3 carrega e grava no 3DCityDB, G4 lê dele.

    G2_DSN_TESTE=postgresql://citydb:citydb@localhost:5432/citydb pytest tests/armazenamento

Atenção: apaga os objetos do campus nesse banco.
"""

import copy
import os
from pathlib import Path

import psycopg
import pytest
import yaml
from fastapi.testclient import TestClient

DSN = os.getenv("G2_DSN_TESTE")
pytestmark = [
    pytest.mark.integracao,
    pytest.mark.skipif(not DSN, reason="defina G2_DSN_TESTE com um 3DCityDB v5 (SRID 31983)"),
]

RAIZ = Path(__file__).resolve().parents[2]
EXEMPLOS = yaml.safe_load((RAIZ / "openapi/ingestao.openapi.yaml").read_text("utf-8"))["components"]["examples"]
CADASTRO = EXEMPLOS["CadastroPonto"]["value"]
AUTOR = {"Authorization": "Bearer token-autor"}
REVISOR = {"Authorization": "Bearer token-revisor", "If-Match": '"1"'}
LEITOR = {"Authorization": "Bearer token-leitor"}


@pytest.fixture
def servicos(tmp_path, monkeypatch):
    from campus_catalog.api import criar_app as criar_g4
    from campus_ingestao.api import criar_app as criar_g3

    with psycopg.connect(DSN) as conexao:
        conexao.execute("SELECT citydb_pkg.delete_feature(array_agg(id)) FROM citydb.feature")
    monkeypatch.setenv("G2_DSN", DSN)
    tokens = {"token-autor": {"usuario": "autora", "perfil": "autor"}, "token-revisor": {"usuario": "revisor", "perfil": "revisor"}}
    g3 = TestClient(criar_g3(caminho_db=tmp_path / "g3.sqlite3", identidades=tokens, origens=[]))
    g4 = TestClient(criar_g4(identidades={"token-leitor": {"usuario": "leitor", "perfil": "autor"}}, origens=[]))
    return g3, g4


def ids(resposta):
    return [f["id"] for f in resposta.json()["features"]]


def test_g3_carrega_o_g2_e_o_g4_le_dele_com_o_mesmo_resultado_da_memoria(servicos):
    from campus_catalog.api import criar_app
    from campus_catalog.repositorio import RepositorioEmMemoria

    _, g4 = servicos
    objetos = yaml.safe_load((RAIZ / "examples/valid/modelo-campus-higienopolis.json").read_text("utf-8"))["objetos"]
    memoria = TestClient(criar_app(repositorio=RepositorioEmMemoria(objetos),
                                   identidades={"token-leitor": {"usuario": "leitor", "perfil": "autor"}}, origens=[]))
    for consulta in ["", "q=fci", "q=rua", "tipo=Via", "tipo=Edificacao&categoriaUso=ensino", "tipo=Edificacao&numeroMapa=31",
                     "bbox=-46.6535,-23.5485,-46.6505,-23.5460", "centro=-46.6517,-23.5477&raio=80", "limite=3&deslocamento=2"]:
        esperado, obtido = memoria.get(f"/v1/objetos?{consulta}", headers=LEITOR), g4.get(f"/v1/objetos?{consulta}", headers=LEITOR)
        assert obtido.status_code == 200, consulta
        assert ids(obtido) == ids(esperado) and obtido.json()["paginacao"] == esperado.json()["paginacao"], consulta
    with psycopg.connect(DSN) as conexao:
        classes = dict(conexao.execute("SELECT o.classname, count(*) FROM citydb.feature f JOIN citydb.objectclass o"
                                       " ON o.id = f.objectclass_id GROUP BY 1").fetchall())
    assert classes == {"Building": 6, "Road": 2, "GenericOccupiedSpace": 3, "PlantCover": 1}


def test_aprovacao_no_g3_aparece_no_g4_com_historico(servicos):
    g3, g4 = servicos
    envio = g3.post("/v1/submissoes", json=copy.deepcopy(CADASTRO), headers=AUTOR | {"Idempotency-Key": "a"})
    objeto_id = envio.json()["objetoId"]
    assert g4.get(f"/v1/objetos/{objeto_id}", headers=LEITOR).status_code == 404
    assert g3.post(f"/v1/submissoes/{envio.json()['id']}/aprovar", headers=REVISOR).status_code == 200
    assert g4.get(f"/v1/objetos/{objeto_id}", headers=LEITOR).status_code == 200

    proposta = copy.deepcopy(CADASTRO) | {"operacao": "ATUALIZACAO", "objetoId": objeto_id, "versaoEsperada": 1}
    proposta["feature"]["properties"]["nome"] = "Nome atualizado pelo G3"
    segunda = g3.post("/v1/submissoes", json=proposta, headers=AUTOR | {"Idempotency-Key": "b"})
    assert g3.post(f"/v1/submissoes/{segunda.json()['id']}/aprovar", headers=REVISOR).status_code == 200
    assert g4.get(f"/v1/objetos/{objeto_id}", headers=LEITOR).json()["properties"]["nome"] == "Nome atualizado pelo G3"
    versoes = g4.get(f"/v1/objetos/{objeto_id}/versoes", headers=LEITOR).json()["versoes"]
    assert [v["versao"] for v in versoes] == [2, 1] and versoes[1]["validoAte"] == versoes[0]["validoDe"]
    assert g4.get(f"/v1/objetos/{objeto_id}/versoes/1", headers=LEITOR).json()["feature"]["properties"]["nome"] != "Nome atualizado pelo G3"
    assert ids(g4.get("/v1/objetos?q=atualizado pelo g3", headers=LEITOR)) == [objeto_id]


def test_g2_fora_do_ar_e_503_no_g4(monkeypatch):
    from campus_catalog.api import criar_app

    monkeypatch.setenv("G2_DSN", "postgresql://citydb:citydb@127.0.0.1:1/citydb")
    g4 = TestClient(criar_app(identidades={"token-leitor": {"usuario": "leitor", "perfil": "autor"}}, origens=[]))
    assert g4.get("/v1/objetos", headers=LEITOR).json()["codigo"] == "DEPENDENCIA_INDISPONIVEL"


@pytest.mark.parametrize(("exemplo", "tipo", "geometria"), [
    ("CadastroVia", "Via", "LineString"),
    ("CadastroAreaVerde", "AreaVerde", "Polygon"),
])
def test_novos_tipos_aprovados_no_g3_sao_consultados_no_citydb(servicos, exemplo, tipo, geometria):
    g3, g4 = servicos
    envio = g3.post(
        "/v1/submissoes", json=copy.deepcopy(EXEMPLOS[exemplo]["value"]), headers=AUTOR | {"Idempotency-Key": exemplo}
    )
    assert envio.status_code == 201, envio.text
    objeto_id = envio.json()["objetoId"]
    assert g4.get(f"/v1/objetos/{objeto_id}", headers=LEITOR).status_code == 404
    aprovacao = g3.post(f"/v1/submissoes/{envio.json()['id']}/aprovar", headers=REVISOR)
    assert aprovacao.status_code == 200, aprovacao.text
    consulta = g4.get(f"/v1/objetos/{objeto_id}", headers=LEITOR)
    assert consulta.status_code == 200, consulta.text
    assert consulta.json()["properties"]["tipo"] == tipo
    assert consulta.json()["geometry"]["type"] == geometria
    historico = g4.get(f"/v1/objetos/{objeto_id}/versoes", headers=LEITOR)
    assert historico.status_code == 200
    assert [v["versao"] for v in historico.json()["versoes"]] == [1]
