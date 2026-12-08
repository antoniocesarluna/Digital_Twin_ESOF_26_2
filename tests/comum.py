"""Utilitários compartilhados pelos testes de todos os contextos."""

import json
import pathlib

RAIZ = pathlib.Path(__file__).resolve().parents[1]


def carregar(rel: str):
    """Lê um JSON do repositório a partir de um caminho relativo à raiz."""
    return json.loads((RAIZ / rel).read_text("utf-8"))
