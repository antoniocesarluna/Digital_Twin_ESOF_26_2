import json
import os
import sqlite3
from contextlib import closing, nullcontext
from unittest.mock import Mock
from uuid import uuid4

import pika
import pytest

from campus_ingestao import publicador
from campus_ingestao.repositorio import RepositorioSQLite, Transacao

EVENTO = {"idEvento": "evento-1", "tipo": "ObjetoUrbanoCadastrado", "nome": "Área central"}
CHAVE = "campus.ObjetoUrbanoCadastrado"
URL = "amqp://guest:guest@localhost:5672/%2F"


def _criar_repositorio(db):
    return RepositorioSQLite(db, {"objetos": []})


def _registrar(repositorio, evento=EVENTO):
    with repositorio.transacao() as tx:
        tx.registrar_evento(CHAVE, evento)


def _pendentes(db):
    with closing(sqlite3.connect(db)) as conexao:
        return [id_evento for (id_evento,) in conexao.execute("SELECT id FROM eventos_pendentes ORDER BY rowid")]


@pytest.fixture
def repositorio(tmp_path, monkeypatch):
    monkeypatch.delenv("G2_DSN", raising=False)
    return _criar_repositorio(tmp_path / "campus # teste.sqlite3")


def test_publica_evento_persistente_e_so_remove_apos_confirmacao(repositorio):
    _registrar(repositorio)

    def confirmar(*, exchange, routing_key, body, properties, mandatory):
        assert _pendentes(repositorio.caminho) == ["evento-1"]
        assert (exchange, routing_key, json.loads(body)) == ("campus", CHAVE, EVENTO)
        assert (properties.message_id, properties.delivery_mode, properties.content_type) == ("evento-1", 2, "application/json")
        assert mandatory is True

    conexao = Mock(spec=pika.BlockingConnection)
    canal = publicador.preparar_canal(conexao, "campus.demonstracao")
    canal.basic_publish.side_effect = confirmar

    canal.exchange_declare.assert_called_once_with(exchange="campus", exchange_type="topic", durable=True)
    canal.queue_declare.assert_called_once_with(queue="campus.demonstracao", durable=True)
    canal.queue_bind.assert_called_once_with(queue="campus.demonstracao", exchange="campus", routing_key="campus.*")
    canal.confirm_delivery.assert_called_once_with()
    assert publicador.publicar_proximo(repositorio.caminho, canal)
    assert _pendentes(repositorio.caminho) == []


@pytest.mark.parametrize("erro", [pika.exceptions.UnroutableError([]), pika.exceptions.NackError([])])
def test_falha_de_entrega_preserva_o_evento_e_a_identidade_no_reenvio(repositorio, erro):
    _registrar(repositorio)
    canal = Mock()
    canal.basic_publish.side_effect = [erro, None]

    with pytest.raises(type(erro)):
        publicador.publicar_proximo(repositorio.caminho, canal)
    assert _pendentes(repositorio.caminho) == ["evento-1"]
    assert publicador.publicar_proximo(repositorio.caminho, canal)
    assert [chamada.kwargs["properties"].message_id for chamada in canal.basic_publish.call_args_list] == ["evento-1", "evento-1"]
    assert _pendentes(repositorio.caminho) == []


def test_evento_so_fica_visivel_apos_commit(repositorio):
    canal = Mock()
    with repositorio.transacao() as tx:
        tx.registrar_evento(CHAVE, EVENTO)
        assert not publicador.publicar_proximo(repositorio.caminho, canal)
        canal.basic_publish.assert_not_called()

    assert publicador.publicar_proximo(repositorio.caminho, canal)


def test_nova_transacao_pode_confirmar_enquanto_o_broker_responde(repositorio):
    _registrar(repositorio)
    canal = Mock()

    def registrar_durante_publicacao(**_):
        with closing(sqlite3.connect(repositorio.caminho, timeout=0.1)) as conexao, conexao:
            Transacao(conexao).registrar_evento(CHAVE, {**EVENTO, "idEvento": "evento-2"})

    canal.basic_publish.side_effect = registrar_durante_publicacao
    assert publicador.publicar_proximo(repositorio.caminho, canal)
    assert _pendentes(repositorio.caminho) == ["evento-2"]


def test_reconecta_apos_falha_do_broker(repositorio, monkeypatch):
    _registrar(repositorio)
    conexao = Mock(spec=pika.BlockingConnection)
    conexao.sleep.side_effect = KeyboardInterrupt
    broker = Mock(side_effect=[pika.exceptions.AMQPConnectionError(), nullcontext(conexao)])

    def aguardar(intervalo):
        assert intervalo > 0
        assert _pendentes(repositorio.caminho) == ["evento-1"]

    espera = Mock(side_effect=aguardar)
    monkeypatch.setattr(publicador.pika, "BlockingConnection", broker)
    monkeypatch.setattr(publicador.time, "sleep", espera)

    with pytest.raises(KeyboardInterrupt):
        publicador.executar(repositorio.caminho, pika.URLParameters(URL))

    espera.assert_called_once()
    assert _pendentes(repositorio.caminho) == []
    conexao.channel.return_value.queue_declare.assert_not_called()


def test_aguarda_api_criar_o_banco(tmp_path, monkeypatch):
    monkeypatch.delenv("G2_DSN", raising=False)
    db = tmp_path / "campus.sqlite3"
    conexao = Mock(spec=pika.BlockingConnection)

    def iniciar_api(_):
        if db.exists():
            raise KeyboardInterrupt
        _registrar(_criar_repositorio(db))

    conexao.sleep.side_effect = iniciar_api
    monkeypatch.setattr(publicador.pika, "BlockingConnection", lambda _: nullcontext(conexao))

    with pytest.raises(KeyboardInterrupt):
        publicador.executar(db, pika.URLParameters(URL))

    assert conexao.sleep.call_count == 2
    assert all(chamada.args[0] > 0 for chamada in conexao.sleep.call_args_list)
    assert _pendentes(db) == []


@pytest.mark.parametrize("url", ["", "esta-nao-e-uma-url", "amqp://[host-invalido"])
def test_cli_rejeita_url_ausente_ou_invalida(monkeypatch, url):
    monkeypatch.setenv("INGESTAO_AMQP_URL", url)
    executar = Mock()
    monkeypatch.setattr(publicador, "executar", executar)

    with pytest.raises(SystemExit, match="INGESTAO_AMQP_URL"):
        publicador.main()
    executar.assert_not_called()


def test_cli_encaminha_configuracao_de_ambiente(monkeypatch):
    monkeypatch.setenv("INGESTAO_AMQP_URL", "amqp://usuario@broker:5673/ingestao")
    monkeypatch.setenv("INGESTAO_AMQP_FILA", "campus.demonstracao")
    monkeypatch.delenv("INGESTAO_DB", raising=False)
    executar = Mock(side_effect=KeyboardInterrupt)
    monkeypatch.setattr(publicador, "executar", executar)

    publicador.main()
    caminho, parametros, fila = executar.call_args.args
    assert (caminho, parametros.host, parametros.port, parametros.virtual_host, fila) == (
        ".ingestao/campus.sqlite3", "broker", 5673, "ingestao", "campus.demonstracao"
    )

    monkeypatch.setenv("INGESTAO_DB", "/tmp/outro.sqlite3")
    publicador.main()
    assert executar.call_args.args[0] == "/tmp/outro.sqlite3"


@pytest.mark.integracao
def test_rabbitmq_retem_sem_fila_e_entrega_apos_binding(repositorio):
    url = os.getenv("G3_AMQP_URL_TESTE")
    if not url:
        pytest.skip("Defina G3_AMQP_URL_TESTE com acesso a um vhost RabbitMQ dedicado ao teste.")

    _registrar(repositorio)
    fila = f"campus.teste.{uuid4()}"
    with pika.BlockingConnection(pika.URLParameters(url)) as conexao:
        canal = publicador.preparar_canal(conexao)
        with pytest.raises(pika.exceptions.UnroutableError):
            publicador.publicar_proximo(repositorio.caminho, canal)
        assert _pendentes(repositorio.caminho) == ["evento-1"]

        canal = publicador.preparar_canal(conexao, fila)
        try:
            assert publicador.publicar_proximo(repositorio.caminho, canal)
            quadro, propriedades, corpo = canal.basic_get(queue=fila, auto_ack=True)
            assert quadro.routing_key == CHAVE
            assert (propriedades.message_id, propriedades.delivery_mode) == ("evento-1", 2)
            assert json.loads(corpo) == EVENTO
            assert _pendentes(repositorio.caminho) == []
        finally:
            canal.queue_delete(queue=fila)
