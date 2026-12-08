import base64
import binascii
import json
import math
import os
import re
from pathlib import Path
from typing import Annotated
from uuid import UUID

import yaml
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from jsonschema import Draft202012Validator
from jsonschema.exceptions import best_match
from psycopg import OperationalError

from .conversao import LIMITE_VETORIAL, converter_vetorial
from .repositorio import RepositorioSQLite
from .servico import ErroIngestao, Identidade, ServicoIngestao

_RAIZ = Path(__file__).resolve().parents[1]
_ROTA = "/v1/submissoes"
_ROTA_CONVERSAO = "/v1/arquivos/converter"
_CABECALHO_CHAVE = "Idempotency-Key"
_LIMITE_BASE64 = 4 * ((LIMITE_VETORIAL + 2) // 3)


def _requisicao_invalida(mensagem):
    return ErroIngestao(400, "REQUISICAO_INVALIDA", mensagem)


def _numero_finito(valor):
    numero = float(valor)
    if not math.isfinite(numero):
        raise ValueError("Número fora do formato JSON")
    return numero


def _exigir_json(request: Request):
    tipo = request.headers.get("Content-Type", "").partition(";")[0].strip().lower()
    if tipo != "application/json":
        raise _requisicao_invalida("Envie o corpo em application/json.")


def _decodificar_json(corpo: bytes | bytearray):
    try:
        dados = json.loads(corpo.decode("utf-8"), parse_float=_numero_finito, parse_constant=_numero_finito)
        # Impede que uma string impossível de serializar seja gravada antes da resposta.
        json.dumps(dados, ensure_ascii=False).encode("utf-8")
        return dados
    except (UnicodeError, ValueError, RecursionError) as exc:
        raise _requisicao_invalida("O corpo não contém JSON válido.") from exc


async def _ler_json(request: Request):
    _exigir_json(request)
    return _decodificar_json(await request.body())


def _arquivo_muito_grande():
    return ErroIngestao(413, "ARQUIVO_MUITO_GRANDE", "O arquivo vetorial pode ter até 1 MiB.")


async def _ler_json_vetorial(request: Request):
    _exigir_json(request)
    corpo = bytearray()
    async for parte in request.stream():
        if len(corpo) + len(parte) > _LIMITE_BASE64 + 4096:
            raise _arquivo_muito_grande()
        corpo.extend(parte)
    return _decodificar_json(corpo)


def _id_submissao(id):
    try:
        return str(UUID(id))
    except ValueError as exc:
        raise ErroIngestao(404, "SUBMISSAO_NAO_ENCONTRADA", "A submissão não foi encontrada.") from exc


def _responder(corpo, *, criada=False):
    cabecalhos = {"ETag": f'"{corpo["revisao"]}"'}
    if criada:
        cabecalhos["Location"] = f'{_ROTA}/{corpo["id"]}'
    return JSONResponse(corpo, status_code=201 if criada else 200, headers=cabecalhos)


def _identidades(dados):
    resultado = {}
    if not isinstance(dados, dict):
        raise ValueError("INGESTAO_TOKENS deve ser um objeto JSON indexado pelo token.")
    for token, conta in dados.items():
        if (not isinstance(token, str) or not token or len(token.split()) != 1 or token.strip() != token
                or not isinstance(conta, dict) or not isinstance(conta.get("usuario"), str)
                or len(conta["usuario"].strip()) < 2 or conta.get("perfil") not in ("autor", "revisor")):
            raise ValueError("Cada token deve identificar um usuário e o perfil autor ou revisor.")
        conta["usuario"].encode("utf-8")
        resultado[token] = Identidade(conta["usuario"], conta["perfil"])
    return resultado


def criar_app(*, caminho_db=None, identidades=None, origens=None):
    contrato = yaml.safe_load((_RAIZ / "openapi/ingestao.openapi.yaml").read_text(encoding="utf-8"))
    contrato["servers"].insert(0, {"url": "/", "description": "API de ingestão"})
    componentes = contrato["components"]
    operacoes = contrato["paths"]
    schema_envio = operacoes[_ROTA]["post"]["requestBody"]["content"]["application/json"]["schema"]
    schema_rejeicao = operacoes[_ROTA + "/{id}/rejeitar"]["post"]["requestBody"]["content"]["application/json"]["schema"]
    schema_conversao = operacoes[_ROTA_CONVERSAO]["post"]["requestBody"]["content"]["application/json"]["schema"]
    validador_envio = Draft202012Validator({"components": componentes, **schema_envio})
    validador_rejeicao = Draft202012Validator(schema_rejeicao)
    validador_conversao = Draft202012Validator(schema_conversao)
    arquivo_modelo = os.getenv("INGESTAO_MODELO", "examples/valid/modelo-campus-higienopolis.json")
    modelo = json.loads((_RAIZ / arquivo_modelo).read_text(encoding="utf-8"))
    servico = ServicoIngestao(RepositorioSQLite(caminho_db or os.getenv("INGESTAO_DB", ".ingestao/campus.sqlite3"), modelo))
    contas = _identidades(identidades if identidades is not None else json.loads(os.getenv("INGESTAO_TOKENS", "{}")))
    origens = origens if origens is not None else [parte.strip() for parte in os.getenv("INGESTAO_ORIGENS", "").split(",") if parte.strip()]

    app = FastAPI(title=contrato["info"]["title"], version=contrato["info"]["version"])
    app.openapi = lambda: contrato
    if origens:
        app.add_middleware(
            CORSMiddleware, allow_origins=origens, allow_methods=["GET", "POST"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "If-Match"], expose_headers=["ETag", "Location"],
        )

    @app.exception_handler(ErroIngestao)
    async def responder_erro(_request: Request, exc: ErroIngestao):
        headers = {"WWW-Authenticate": "Bearer"} if exc.status == 401 else None
        return JSONResponse(exc.corpo, status_code=exc.status, headers=headers)

    @app.exception_handler(RequestValidationError)
    async def responder_parametro_invalido(request: Request, _exc: RequestValidationError):
        return await responder_erro(request, _requisicao_invalida("Confira os parâmetros da requisição."))

    def autenticar(authorization: Annotated[str | None, Header()] = None):
        partes = (authorization or "").split()
        if len(partes) == 2 and partes[0].lower() == "bearer":
            identidade = contas.get(partes[1])
            if identidade is not None:
                return identidade
        raise ErroIngestao(401, "NAO_AUTENTICADO", "Informe uma credencial válida.")

    def revisar(identidade: Annotated[Identidade, Depends(autenticar)]):
        identidade.exigir_revisor()
        return identidade

    def ler_revisao(if_match: Annotated[str | None, Header(alias="If-Match")] = None):
        if if_match is None:
            raise ErroIngestao(428, "REVISAO_OBRIGATORIA", "Envie a ETag da revisão consultada no cabeçalho If-Match.")
        if not re.fullmatch(componentes["schemas"]["ETag"]["pattern"], if_match):
            raise _requisicao_invalida("Envie a ETag forte da revisão no cabeçalho If-Match.")
        try:
            return int(if_match[1:-1])
        except ValueError as exc:
            raise _requisicao_invalida("A revisão da submissão é inválida.") from exc

    @app.post(_ROTA, status_code=201)
    def enviar(
        identidade: Annotated[Identidade, Depends(autenticar)],
        pedido: Annotated[object, Depends(_ler_json)],
        chave: Annotated[str | None, Header(alias=_CABECALHO_CHAVE)] = None,
    ):
        limite = componentes["parameters"]["ChaveIdempotencia"]["schema"]["maxLength"]
        if not chave or not chave.strip() or len(chave) > limite:
            raise _requisicao_invalida("Informe um cabeçalho Idempotency-Key válido.")
        erro = best_match(validador_envio.iter_errors(pedido))
        if erro is not None:
            partes = [str(parte).replace("~", "~0").replace("/", "~1") for parte in erro.absolute_path]
            raise ErroIngestao(
                422, "OBJETO_INVALIDO", "A submissão diverge do formato da API.",
                detalhes=[{"codigo": "FORMATO_INVALIDO", "local": "/" + "/".join(partes), "mensagem": "Confira este campo."}],
            )
        return _responder(servico.criar(identidade, chave, pedido), criada=True)

    @app.get(_ROTA)
    def listar(
        identidade: Annotated[Identidade, Depends(revisar)],
        pagina: Annotated[int, Query(ge=1)] = 1,
        limite: Annotated[int, Query(ge=1, le=100)] = 20,
        estado: str = "PENDENTE",
    ):
        if estado != "PENDENTE":
            raise _requisicao_invalida("O filtro de estado aceita PENDENTE.")
        return servico.listar(identidade, pagina, limite)

    @app.get(_ROTA + "/{id}")
    def consultar(id: str, identidade: Annotated[Identidade, Depends(autenticar)]):
        return _responder(servico.consultar(identidade, _id_submissao(id)))

    @app.post(_ROTA + "/{id}/aprovar")
    def aprovar(
        id: str, identidade: Annotated[Identidade, Depends(revisar)], revisao: Annotated[int, Depends(ler_revisao)],
    ):
        try:
            corpo = servico.decidir(identidade, _id_submissao(id), revisao)
        except OperationalError as exc:
            raise ErroIngestao(503, "DEPENDENCIA_INDISPONIVEL", "O CityDB está indisponível. Tente aprovar novamente.") from exc
        return _responder(corpo)

    @app.post(_ROTA + "/{id}/rejeitar")
    def rejeitar(
        id: str, identidade: Annotated[Identidade, Depends(revisar)], revisao: Annotated[int, Depends(ler_revisao)],
        pedido: Annotated[object, Depends(_ler_json)],
    ):
        if not validador_rejeicao.is_valid(pedido) or not isinstance(pedido, dict):
            raise _requisicao_invalida("Informe a justificativa da rejeição.")
        return _responder(servico.decidir(identidade, _id_submissao(id), revisao, pedido["justificativa"]))

    @app.post(_ROTA_CONVERSAO)
    def converter(
        _identidade: Annotated[Identidade, Depends(autenticar)],
        pedido: Annotated[object, Depends(_ler_json_vetorial)],
    ):
        conteudo = pedido.get("conteudoBase64") if isinstance(pedido, dict) else None
        if isinstance(conteudo, str) and len(conteudo) > _LIMITE_BASE64:
            raise _arquivo_muito_grande()
        if not validador_conversao.is_valid(pedido) or not isinstance(pedido, dict) or not isinstance(conteudo, str):
            raise ErroIngestao(422, "ARQUIVO_VETORIAL_INVALIDO", "Informe o formato, o arquivo em Base64 e o CRS de origem para DXF.")
        try:
            arquivo = base64.b64decode(conteudo, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ErroIngestao(422, "ARQUIVO_VETORIAL_INVALIDO", "O conteúdo do arquivo deve estar em Base64 válido.") from exc
        if len(arquivo) > LIMITE_VETORIAL:
            raise _arquivo_muito_grande()
        try:
            geometria = converter_vetorial(arquivo, pedido["formato"], pedido.get("crsOrigem"))
        except ValueError as exc:
            raise ErroIngestao(422, "ARQUIVO_VETORIAL_INVALIDO", str(exc)) from exc
        return JSONResponse({"type": "Feature", "geometry": geometria, "properties": {}}, media_type="application/geo+json")

    return app
