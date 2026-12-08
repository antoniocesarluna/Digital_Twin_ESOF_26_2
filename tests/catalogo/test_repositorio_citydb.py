"""RepositorioCityDB sem banco: as funções do G2 são substituídas por dublês.

O CI do G2 cobre a leitura contra um 3DCityDB real (tests_g2). Aqui ficam a
paginação, a busca textual feita no G4 e a tradução de falhas do driver.
"""

import contextlib

import psycopg
import psycopg.errors
import pytest

import campus_armazenamento as g2
from campus_catalog.filtros import Filtros
from campus_catalog.repositorio import RepositorioCityDB, carregar_padrao
from campus_catalog.texto import termos
from tests.catalogo.apoio import ED41, LEITOR, carregar, criar_cliente, verificar_resposta

MODELO = carregar("examples/valid/modelo-campus-higienopolis.json")
HISTORICO_41 = carregar("examples/valid/historico-edificacao-41.json")


@pytest.fixture
def banco(monkeypatch):
    """G2 simulado: correntes em ordem de IRI e histórico em ordem decrescente, como em campus_armazenamento."""
    chamadas = []

    @contextlib.contextmanager
    def conectar(dsn):
        chamadas.append(dsn)
        yield "conexao"

    def buscar(conexao, tipo=None, atributos=(), bbox=None, centro=None, raio=None, objeto_id=None):
        objetos = sorted(MODELO["objetos"], key=lambda o: o["id"])
        if objeto_id is not None:
            objetos = [o for o in objetos if o["id"] == objeto_id]
        if tipo is not None:
            objetos = [o for o in objetos if o["tipo"] == tipo]
        return [o for o in objetos if all(o.get(n) == v for n, v in atributos)]

    def historico(conexao, objeto_id):
        if objeto_id != ED41:
            return []
        return sorted(HISTORICO_41["versoes"], key=lambda v: v["versao"], reverse=True)

    monkeypatch.setattr(g2, "conectar", conectar)
    monkeypatch.setattr(g2, "buscar", buscar)
    monkeypatch.setattr(g2, "historico", historico)
    return chamadas


def test_busca_textual_e_paginacao_rodam_no_g4_sobre_o_resultado_do_g2(banco):
    repo = RepositorioCityDB("postgresql://teste")
    pagina = repo.buscar(Filtros(termos=termos("consolacao")), 1, 1)
    assert pagina.total == 3
    assert [o["id"] for o in pagina.itens] == ["urn:upm:campus-hig:poi:portaria-07"]
    assert banco == ["postgresql://teste"]


def test_tipo_e_atributos_seguem_para_o_g2(banco):
    repo = RepositorioCityDB("dsn")
    pagina = repo.buscar(Filtros(tipo="Edificacao", atributos=(("numeroMapa", 40),)), 20, 0)
    assert [o["id"] for o in pagina.itens] == ["urn:upm:campus-hig:edificacao:40", "urn:upm:campus-hig:edificacao:ext-maria-borba-40"]


def test_obter_e_versoes(banco):
    repo = RepositorioCityDB("dsn")
    assert repo.obter(ED41)["id"] == ED41
    assert repo.obter("urn:upm:campus-hig:edificacao:999") is None
    versoes = repo.listar_versoes(ED41, 1, 0)
    assert versoes.total == 2 and [v["versao"] for v in versoes.itens] == [2]
    assert repo.listar_versoes("urn:upm:campus-hig:edificacao:999", 20, 0) is None
    assert repo.obter_versao(ED41, 1)["versao"] == 1
    assert repo.obter_versao(ED41, 7) is None


@pytest.mark.parametrize("excecao", [
    psycopg.OperationalError("conexão recusada"),
    psycopg.errors.QueryCanceled("statement_timeout"),
    psycopg.InterfaceError("conexão perdida"),
])
def test_falhas_do_driver_viram_503(monkeypatch, excecao):
    def conectar(dsn):
        raise excecao

    monkeypatch.setattr(g2, "conectar", conectar)
    with criar_cliente(RepositorioCityDB("dsn")) as api:
        resposta = api.get("/v1/objetos", headers=LEITOR)
        assert verificar_resposta(resposta, "/v1/objetos", 503)["codigo"] == "DEPENDENCIA_INDISPONIVEL"
        assert verificar_resposta(api.get("/saude"), "/saude", 503)["codigo"] == "DEPENDENCIA_INDISPONIVEL"


def test_erro_de_programacao_nao_e_mascarado_como_indisponibilidade(monkeypatch):
    def conectar(dsn):
        raise psycopg.errors.UndefinedTable("tabela inexistente")

    monkeypatch.setattr(g2, "conectar", conectar)
    with criar_cliente(RepositorioCityDB("dsn")) as api:
        assert api.get("/v1/objetos", headers=LEITOR).status_code == 500


def test_carregar_padrao_escolhe_o_g2_quando_ha_dsn(monkeypatch):
    monkeypatch.setenv("G2_DSN", "postgresql://citydb@g2/citydb")
    repo = carregar_padrao()
    assert isinstance(repo, RepositorioCityDB) and repo.dsn == "postgresql://citydb@g2/citydb"


def test_carregar_padrao_aceita_o_campus_completo(monkeypatch):
    monkeypatch.delenv("G2_DSN", raising=False)
    monkeypatch.setenv("CATALOGO_MODELO", "examples/valid/modelo-campus-completo.json")
    assert carregar_padrao().buscar(Filtros(), 1, 0).total == 73


def test_saude_no_g2_e_uma_leitura_minima_sem_carregar_o_catalogo(monkeypatch):
    executados = []

    class Conexao:
        def execute(self, sql):
            executados.append(sql)
            return self

        def fetchone(self):
            return (1,)

    @contextlib.contextmanager
    def conectar(dsn):
        yield Conexao()

    def buscar(*args, **kwargs):
        raise AssertionError("a saúde não deve buscar objetos")

    monkeypatch.setattr(g2, "conectar", conectar)
    monkeypatch.setattr(g2, "buscar", buscar)
    with criar_cliente(RepositorioCityDB("dsn")) as api:
        assert verificar_resposta(api.get("/saude"), "/saude", 200)["status"] == "ok"
    assert executados == ["SELECT 1"]


def test_saude_usa_a_busca_em_repositorio_sem_verificar():
    class RepositorioAntigo:
        def __init__(self):
            self.interno = carregar_padrao()
            self.chamadas = []

        def buscar(self, filtros, limite, deslocamento):
            self.chamadas.append(limite)
            return self.interno.buscar(filtros, limite, deslocamento)

    repo = RepositorioAntigo()
    with criar_cliente(repo) as api:
        assert api.get("/saude").status_code == 200
    assert repo.chamadas == [1]
