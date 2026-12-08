"""Porta de leitura do catálogo e o adaptador provisório em memória.

`RepositorioLeitura` reúne as capacidades da §7.1 da especificação do G4:
buscar, obter, listarVersoes e obterVersao. O G2 ainda não publicou um
contrato de leitura do CityDB (decisão A-02). `RepositorioCityDB` lê do G2
quando G2_DSN está definido: tipo, atributos e predicados espaciais rodam no
banco; a busca textual roda aqui. Sem G2_DSN, `RepositorioEmMemoria` atende a
mesma porta com a fixture e os históricos publicados pelo G1.
"""

from __future__ import annotations

import copy
import json
import os
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import psycopg

import campus_armazenamento as g2
from campus_catalog import espacial
from campus_catalog.erros import DependenciaIndisponivel, HistoricoIndisponivel
from campus_catalog.filtros import Filtros
from campus_catalog.texto import corresponde

__all__ = [
    "DependenciaIndisponivel", "HistoricoIndisponivel", "Pagina", "RepositorioCityDB", "RepositorioEmMemoria", "RepositorioLeitura",
    "carregar_padrao",
]

RAIZ = Path(__file__).resolve().parents[1]
FIXTURE = RAIZ / "examples" / "valid" / "modelo-campus-higienopolis.json"
HISTORICOS = (RAIZ / "examples" / "valid" / "historico-edificacao-41.json",)


@dataclass(frozen=True)
class Pagina:
    itens: list[dict]
    total: int


class RepositorioLeitura(Protocol):
    def verificar(self) -> None:
        """Confirma que o repositório responde, com uma leitura mínima. Levanta DependenciaIndisponivel se não."""
        ...

    def buscar(self, filtros: Filtros, limite: int, deslocamento: int) -> Pagina:
        """Retratos correntes que atendem aos filtros, ordenados pelo IRI, com o total antes do recorte."""
        ...

    def obter(self, objeto_id: str) -> dict | None:
        """Retrato corrente, ou None quando o objeto não existe."""
        ...

    def listar_versoes(self, objeto_id: str, limite: int, deslocamento: int) -> Pagina | None:
        """Registros do histórico em ordem decrescente de versão, ou None quando o objeto não existe.

        Levanta HistoricoIndisponivel quando o objeto existe mas o histórico não pode ser lido.
        """
        ...

    def obter_versao(self, objeto_id: str, versao: int) -> dict | None:
        """Registro histórico completo, ou None quando o objeto ou a versão não existe."""
        ...


def atende(objeto: dict, filtros: Filtros) -> bool:
    if filtros.tipo is not None and objeto.get("tipo") != filtros.tipo:
        return False
    if any(objeto.get(nome) != valor for nome, valor in filtros.atributos):
        return False
    if filtros.termos and not corresponde(filtros.termos, objeto):
        return False
    if filtros.bbox is not None and not espacial.intersecta_bbox(objeto, filtros.bbox):
        return False
    if filtros.centro is not None and filtros.raio is not None:
        return espacial.dentro_do_raio(objeto, filtros.centro, filtros.raio)
    return True


class RepositorioEmMemoria:
    """Adaptador de leitura sobre retratos canônicos (EPSG:31983) mantidos em memória.

    Quando um objeto tem histórico, o retrato corrente é a última versão desse
    histórico. Um objeto sem histórico continua consultável, mas listar suas
    versões levanta HistoricoIndisponivel. Nenhuma versão é inventada.
    """

    def __init__(self, objetos: Iterable[dict], historicos: Iterable[Mapping] = ()):
        self._historicos: dict[str, list[dict]] = {}
        for historico in historicos:
            versoes = sorted(historico["versoes"], key=lambda v: v["versao"])
            self._historicos[historico["objetoId"]] = copy.deepcopy(versoes)
        self._objetos: dict[str, dict] = {o["id"]: copy.deepcopy(o) for o in objetos}
        for objeto_id, versoes in self._historicos.items():
            self._objetos[objeto_id] = copy.deepcopy(versoes[-1]["objeto"])

    def verificar(self) -> None:
        """Em memória, o repositório sempre responde."""

    def buscar(self, filtros: Filtros, limite: int, deslocamento: int) -> Pagina:
        encontrados = [o for _, o in sorted(self._objetos.items()) if atende(o, filtros)]
        return Pagina(copy.deepcopy(encontrados[deslocamento : deslocamento + limite]), len(encontrados))

    def obter(self, objeto_id: str) -> dict | None:
        objeto = self._objetos.get(objeto_id)
        return copy.deepcopy(objeto) if objeto is not None else None

    def listar_versoes(self, objeto_id: str, limite: int, deslocamento: int) -> Pagina | None:
        if objeto_id not in self._objetos:
            return None
        if objeto_id not in self._historicos:
            raise HistoricoIndisponivel(objeto_id)
        versoes = list(reversed(self._historicos[objeto_id]))
        return Pagina(copy.deepcopy(versoes[deslocamento : deslocamento + limite]), len(versoes))

    def obter_versao(self, objeto_id: str, versao: int) -> dict | None:
        if objeto_id not in self._objetos:
            return None
        if objeto_id not in self._historicos:
            raise HistoricoIndisponivel(objeto_id)
        for registro in self._historicos[objeto_id]:
            if registro["versao"] == versao:
                return copy.deepcopy(registro)
        return None


class RepositorioCityDB:
    """Leitura do repositório do G2 (3DCityDB). Uma consulta por chamada: itens e total saem do mesmo retrato."""

    def __init__(self, dsn: str):
        self.dsn = dsn

    def _ler(self, funcao, *args, **kwargs):
        try:
            with g2.conectar(self.dsn) as conexao:
                return funcao(conexao, *args, **kwargs)
        except (psycopg.OperationalError, psycopg.InterfaceError) as exc:
            # OperationalError cobre conexão recusada e statement_timeout (QueryCanceled);
            # InterfaceError cobre conexão perdida no meio da consulta. Erros de
            # programação (SQL inválido) continuam virando 500 para não mascarar bugs.
            raise DependenciaIndisponivel("G2 indisponível") from exc

    def verificar(self) -> None:
        """Só abre a conexão e executa SELECT 1: não lê tabelas nem carrega objetos."""
        self._ler(lambda conexao: conexao.execute("SELECT 1").fetchone())

    def buscar(self, filtros: Filtros, limite: int, deslocamento: int) -> Pagina:
        objetos = self._ler(g2.buscar, filtros.tipo, filtros.atributos, filtros.bbox, filtros.centro, filtros.raio)
        encontrados = [o for o in objetos if not filtros.termos or corresponde(filtros.termos, o)]
        return Pagina(encontrados[deslocamento : deslocamento + limite], len(encontrados))

    def obter(self, objeto_id: str) -> dict | None:
        objetos = self._ler(g2.buscar, objeto_id=objeto_id)
        return objetos[0] if objetos else None

    def listar_versoes(self, objeto_id: str, limite: int, deslocamento: int) -> Pagina | None:
        versoes = self._ler(g2.historico, objeto_id)
        return Pagina(versoes[deslocamento : deslocamento + limite], len(versoes)) if versoes else None

    def obter_versao(self, objeto_id: str, versao: int) -> dict | None:
        return next((r for r in self._ler(g2.historico, objeto_id) if r["versao"] == versao), None)


def carregar_padrao() -> RepositorioLeitura:
    """G2 (3DCityDB) quando G2_DSN está definido; senão, fixture do G1 em memória.

    CATALOGO_MODELO troca a fixture (por exemplo, pelo campus completo do G1 na demonstração).
    """
    if g2.dsn():
        return RepositorioCityDB(g2.dsn())
    caminho = os.getenv("CATALOGO_MODELO")
    modelo = json.loads((RAIZ / caminho if caminho else FIXTURE).read_text("utf-8"))
    historicos = [json.loads(p.read_text("utf-8")) for p in HISTORICOS]
    return RepositorioEmMemoria(modelo["objetos"], historicos)
