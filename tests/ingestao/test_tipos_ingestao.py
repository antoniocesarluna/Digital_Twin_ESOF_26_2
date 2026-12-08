import json
from contextlib import closing
from copy import deepcopy
from sqlite3 import connect

import pytest

from campus_domain import validar_evento, validar_historico
from tests.ingestao.test_ingestao import AUTOR, DECISAO, REVISOR, ROTA, criar, registros, verificar_resposta
from tests.ingestao.test_ingestao import ambiente as ambiente

CASOS = {
    "via": (
        "rua-da-consolacao",
        {
            "type": "Feature",
            "geometry": {
                "type": "LineString",
                "coordinates": [
                    [-46.65259696, -23.54907504],
                    [-46.65236803, -23.54899602],
                    [-46.64917296, -23.54788896],
                ],
            },
            "properties": {"tipo": "Via", "nome": "Via de demonstração", "classe": "publica", "revestimento": "asfalto"},
        },
        "classe",
        [331316.07, 7394723.54],
    ),
    "area-verde": (
        "bosque-norte",
        {
            "type": "Feature",
            "geometry": {
                "type": "Polygon",
                "coordinates": [[
                    [-46.6525017, -23.54585903],
                    [-46.65221675, -23.54580282],
                    [-46.65215278, -23.54606104],
                    [-46.6525017, -23.54585903],
                ]],
            },
            "properties": {"tipo": "AreaVerde", "nome": "Jardim de demonstração", "cobertura": "jardim"},
        },
        "cobertura",
        [331321.69, 7395079.79],
    ),
}


@pytest.fixture(params=CASOS)
def caso(request):
    identificador, feature, campo, primeira_posicao = CASOS[request.param]
    prefixo = f"urn:upm:campus-hig:{request.param}:"
    return prefixo, prefixo + identificador, deepcopy(feature), campo, primeira_posicao


def objeto_gravado(db, objeto_id):
    with closing(connect(db)) as conexao:
        documento, historico = conexao.execute(
            "SELECT documento, historico FROM objetos WHERE id = ?", (objeto_id,),
        ).fetchone()
    return json.loads(documento), json.loads(historico)


def test_cadastro_e_aprovacao_gravam_tipo_e_evento(ambiente, caso):
    api, db = ambiente
    prefixo, _, feature, campo, primeira_posicao = caso
    envio = criar(api, {"operacao": "CADASTRO", "feature": feature})
    verificar_resposta(envio, ROTA, "post", 201)
    objeto_id = envio.json()["objetoId"]
    assert objeto_id.startswith(prefixo)
    assert registros(db, "SELECT evento FROM eventos_pendentes") == []

    lista = api.get(ROTA, headers=REVISOR)
    verificar_resposta(lista, ROTA, "get", 200)
    assert lista.json()["itens"][0]["objetoId"] == objeto_id
    destino = envio.headers["Location"]
    consulta = api.get(destino, headers=AUTOR)
    verificar_resposta(consulta, ROTA + "/{id}", "get", 200)
    assert consulta.json()["proposta"] == feature

    aprovacao = api.post(destino + "/aprovar", headers=DECISAO)
    verificar_resposta(aprovacao, ROTA + "/{id}/aprovar", "post", 200)
    assert aprovacao.json()["resultado"] == {"objetoId": objeto_id, "versao": 1}
    [(chave, conteudo)] = registros(db, "SELECT chave_roteamento, evento FROM eventos_pendentes")
    evento = json.loads(conteudo)
    assert chave == "campus.ObjetoUrbanoCadastrado"
    assert evento["objetoId"] == objeto_id
    assert evento["dados"] == {"tipoObjeto": feature["properties"]["tipo"], "versao": 1}
    assert validar_evento(evento).valido

    documento, historico = objeto_gravado(db, objeto_id)
    assert documento["crs"] == "EPSG:31983"
    assert documento["tipo"] == feature["properties"]["tipo"]
    assert documento[campo] == feature["properties"][campo]
    geometria = documento["geometria"]
    assert geometria["type"] == feature["geometry"]["type"]
    coordenadas = geometria["coordinates"][0]
    assert (coordenadas[0] if geometria["type"] == "Polygon" else coordenadas) == primeira_posicao
    assert validar_historico(historico).valido


def test_atualizacao_grava_segunda_versao_e_evento_de_geometria(ambiente, caso):
    api, db = ambiente
    _, objeto_id, feature, campo, _ = caso
    original, _ = objeto_gravado(db, objeto_id)
    pedido = {"operacao": "ATUALIZACAO", "objetoId": objeto_id, "versaoEsperada": 1, "feature": feature}
    envio = criar(api, pedido)
    verificar_resposta(envio, ROTA, "post", 201)
    assert envio.json()["objetoId"] == objeto_id

    aprovacao = api.post(envio.headers["Location"] + "/aprovar", headers=DECISAO)
    verificar_resposta(aprovacao, ROTA + "/{id}/aprovar", "post", 200)
    assert aprovacao.json()["resultado"] == {"objetoId": objeto_id, "versao": 2}
    atualizado, historico = objeto_gravado(db, objeto_id)
    assert validar_historico(historico).valido
    assert atualizado["geometria"] != original["geometria"]
    assert atualizado[campo] == feature["properties"][campo]
    assert [versao["objeto"] for versao in historico["versoes"]] == [original, atualizado]
    [(chave, conteudo)] = registros(db, "SELECT chave_roteamento, evento FROM eventos_pendentes")
    evento = json.loads(conteudo)
    assert chave == "campus.GeometriaAtualizada"
    assert evento["objetoId"] == objeto_id
    assert evento["dados"] == {"versaoAnterior": 1, "versaoNova": 2}
    assert validar_evento(evento).valido


def test_campo_com_vocabulario_invalido_preserva_erro_do_g1(ambiente, caso):
    api, db = ambiente
    _, _, feature, campo, _ = caso
    feature["properties"][campo] = "desconhecido"
    resposta = criar(api, {"operacao": "CADASTRO", "feature": feature})
    verificar_resposta(resposta, ROTA, "post", 422)
    assert resposta.json()["codigo"] == "OBJETO_INVALIDO"
    assert resposta.json()["detalhes"][0].items() >= {
        "codigo": "G1-SCH-001", "regra": "INV-09", "local": f"/{campo}",
    }.items()
    assert registros(db, "SELECT id FROM submissoes") == []


def test_atualizacao_exige_prefixo_correspondente_ao_tipo(ambiente, caso):
    api, db = ambiente
    prefixo, objeto_id, feature, _, _ = caso
    outro_id = "urn:upm:campus-hig:poi:achados-e-perdidos"
    assert not outro_id.startswith(prefixo)
    pedido = {"operacao": "ATUALIZACAO", "objetoId": outro_id, "versaoEsperada": 1, "feature": feature}
    original, _ = objeto_gravado(db, outro_id)

    resposta = criar(api, pedido)
    verificar_resposta(resposta, ROTA, "post", 422)
    assert resposta.json()["detalhes"][0]["codigo"] == "FORMATO_INVALIDO"
    assert objeto_gravado(db, outro_id)[0] == original

    pedido["objetoId"] = objeto_id
    verificar_resposta(criar(api, pedido), ROTA, "post", 201)


def test_campo_de_dominio_e_geometria_do_tipo_sao_obrigatorios(ambiente, caso):
    api, db = ambiente
    _, _, feature, campo, _ = caso
    sem_campo = deepcopy(feature)
    sem_campo["properties"].pop(campo)
    geometria_incorreta = deepcopy(feature)
    geometria_incorreta["geometry"] = {"type": "Point", "coordinates": [-46.6525, -23.546]}
    for invalida in (sem_campo, geometria_incorreta):
        resposta = criar(api, {"operacao": "CADASTRO", "feature": invalida})
        verificar_resposta(resposta, ROTA, "post", 422)
        assert resposta.json()["detalhes"][0]["codigo"] == "FORMATO_INVALIDO"
    assert registros(db, "SELECT id FROM submissoes") == []
    verificar_resposta(criar(api, {"operacao": "CADASTRO", "feature": feature}), ROTA, "post", 201)
