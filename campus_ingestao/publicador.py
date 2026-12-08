"""Publica os eventos confirmados da ingestão com entrega pelo menos uma vez."""

import logging
import os
import sqlite3
import time
from contextlib import closing
from pathlib import Path

import pika

_LOG = logging.getLogger(__name__)
_EXCHANGE = "campus"
_INTERVALO_OCIOSO = 1
_INTERVALO_REPETICAO = 5


def preparar_canal(conexao, fila=None):
    canal = conexao.channel()
    canal.exchange_declare(exchange=_EXCHANGE, exchange_type="topic", durable=True)
    if fila:
        canal.queue_declare(queue=fila, durable=True)
        canal.queue_bind(queue=fila, exchange=_EXCHANGE, routing_key="campus.*")
    canal.confirm_delivery()
    return canal


def publicar_proximo(caminho_db, canal):
    uri = Path(caminho_db).resolve().as_uri() + "?mode=rw"
    with closing(sqlite3.connect(uri, uri=True, timeout=5, isolation_level=None)) as conexao:
        # Termine a leitura antes de aguardar o RabbitMQ para liberar o bloqueio do SQLite.
        linhas = conexao.execute("SELECT id, chave_roteamento, evento FROM eventos_pendentes ORDER BY rowid LIMIT 1").fetchall()
        if not linhas:
            return False

        identificador, chave, evento = linhas[0]
        canal.basic_publish(
            exchange=_EXCHANGE,
            routing_key=chave,
            body=evento.encode("utf-8"),
            properties=pika.BasicProperties(content_type="application/json", delivery_mode=2, message_id=identificador),
            mandatory=True,
        )
        # Em modo de confirmação, o Pika só retorna sem erro depois de um ACK de mensagem roteada.
        conexao.execute("DELETE FROM eventos_pendentes WHERE id = ?", (identificador,))
        return True


def executar(caminho_db, parametros, fila=None):
    while True:
        try:
            with pika.BlockingConnection(parametros) as conexao:
                canal = preparar_canal(conexao, fila)
                while True:
                    try:
                        publicou = publicar_proximo(caminho_db, canal)
                    except sqlite3.OperationalError as exc:
                        _LOG.warning("Não foi possível acessar o outbox (%s). Tentando novamente.", exc)
                        conexao.sleep(_INTERVALO_REPETICAO)
                    else:
                        if not publicou:
                            conexao.sleep(_INTERVALO_OCIOSO)
        except (pika.exceptions.AMQPError, OSError) as exc:
            _LOG.warning("Falha de comunicação ou entrega no RabbitMQ (%s). Tentando novamente.", type(exc).__name__)
            time.sleep(_INTERVALO_REPETICAO)


def main():
    logging.basicConfig(level=logging.WARNING)
    url = os.getenv("INGESTAO_AMQP_URL")
    if not url:
        raise SystemExit("Defina INGESTAO_AMQP_URL para iniciar o publicador.")
    if not url.lower().startswith(("amqp://", "amqps://")):
        raise SystemExit("Informe uma URL AMQP válida em INGESTAO_AMQP_URL.")
    try:
        parametros = pika.URLParameters(url)
    except (TypeError, ValueError):
        raise SystemExit("Informe uma URL AMQP válida em INGESTAO_AMQP_URL.") from None
    if parametros.blocked_connection_timeout is None:
        parametros.blocked_connection_timeout = 10
    caminho_db = os.getenv("INGESTAO_DB", ".ingestao/campus.sqlite3")
    try:
        executar(caminho_db, parametros, os.getenv("INGESTAO_AMQP_FILA"))
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
