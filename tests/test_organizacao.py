"""A estrutura do repositório é por finalidade, não por grupo: estes testes impedem que ela volte a se espalhar."""

import re
import subprocess
import tomllib

from tests.comum import RAIZ

CONTEXTOS = {"dominio", "armazenamento", "ingestao", "catalogo"}


def _nome_do_pacote(requisito: str) -> str:
    return re.split(r"[\[<>=!~;\s]", requisito.strip(), maxsplit=1)[0].lower().replace("_", "-")


def _requisitos(arquivo: str) -> set[str]:
    linhas = (RAIZ / arquivo).read_text("utf-8").splitlines()
    return {_nome_do_pacote(linha) for linha in linhas if linha.strip() and not linha.startswith(("#", "-r"))}


def test_dependencias_do_pacote_do_g1_estao_no_requirements():
    projeto = tomllib.loads((RAIZ / "pyproject.toml").read_text("utf-8"))["project"]
    assert {_nome_do_pacote(d) for d in projeto["dependencies"]} <= _requisitos("requirements.txt")


def test_requirements_dev_inclui_o_de_execucao_e_nao_o_repete():
    texto = (RAIZ / "requirements-dev.txt").read_text("utf-8")
    assert "-r requirements.txt" in texto
    assert not _requisitos("requirements.txt") & _requisitos("requirements-dev.txt")


def _versionados_na_raiz() -> set[str]:
    """Primeiro nível dos arquivos versionados: caches e pastas locais ignoradas pelo Git não contam."""
    saida = subprocess.run(["git", "ls-files"], cwd=RAIZ, capture_output=True, text=True, check=True).stdout
    return {linha.split("/", 1)[0] for linha in saida.splitlines()}


def test_sem_arquivos_por_grupo_na_raiz():
    nomes = _versionados_na_raiz()
    assert not [n for n in nomes if re.fullmatch(r"Dockerfile\..+|requirements-g\d.*\.txt|docker-compose\.g\d\.yml|tests_g\d", n)]
    assert [p.name for p in (RAIZ / ".github" / "workflows").iterdir()] == ["ci.yml"]


def test_testes_ficam_em_subpastas_de_contexto():
    pastas = {p.parent.name for p in (RAIZ / "tests").rglob("test_*.py") if p.parent != RAIZ / "tests"}
    assert pastas <= CONTEXTOS
    soltos = sorted(p.name for p in (RAIZ / "tests").glob("test_*.py"))
    assert soltos == ["test_organizacao.py"]
