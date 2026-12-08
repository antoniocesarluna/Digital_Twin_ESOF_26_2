"""Verificação de ponta a ponta da pilha do docker-compose.yml.

Percorre o sistema como o navegador: pela interface do G5 (proxy /api/*) até
G1, G3, G4 e o 3DCityDB do G2. A aprovação é feita direto no G3, com o token
de revisor, porque o G5 ainda não tem tela de revisão.

    docker compose up -d --build --wait
    python tools/verificar_pilha.py

Só biblioteca padrão. Variáveis opcionais: WEB_URL (http://localhost:8080),
G3_URL (http://localhost:8003), G4_URL (http://localhost:8004),
G3_TOKEN_REVISOR (token-revisor) e
OBJETOS_ESPERADOS (73, o campus completo carregado pelo G3).
"""

import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from urllib.parse import quote

WEB = os.getenv("WEB_URL", "http://localhost:8080").rstrip("/")
G3 = os.getenv("G3_URL", "http://localhost:8003").rstrip("/")
G4 = os.getenv("G4_URL", "http://localhost:8004").rstrip("/")
REVISOR = os.getenv("G3_TOKEN_REVISOR", "token-revisor")
ESPERADOS = int(os.getenv("OBJETOS_ESPERADOS", "73"))


def chamar(metodo, url, corpo=None, cabecalhos=None):
    dados = json.dumps(corpo).encode("utf-8") if corpo is not None else None
    pedido = urllib.request.Request(url, data=dados, method=metodo, headers={
        "Accept": "application/json, application/geo+json",
        **({"Content-Type": "application/json"} if dados else {}),
        **(cabecalhos or {}),
    })
    try:
        with urllib.request.urlopen(pedido, timeout=30) as resposta:
            return resposta.status, dict(resposta.headers), json.loads(resposta.read() or b"null")
    except urllib.error.HTTPError as erro:
        texto = erro.read()
        try:
            return erro.code, dict(erro.headers), json.loads(texto)
        except json.JSONDecodeError:
            return erro.code, dict(erro.headers), texto.decode("utf-8", "replace")


class Falha(Exception):
    pass


def confirmar(condicao, mensagem):
    if not condicao:
        raise Falha(mensagem)


def todos_os_objetos():
    """Lê o catálogo inteiro pela interface, página a página."""
    itens, deslocamento = [], 0
    while True:
        status, _, pagina = chamar("GET", f"{WEB}/api/catalogo/v1/objetos?limite=100&deslocamento={deslocamento}")
        confirmar(status == 200, f"catálogo respondeu {status}: {pagina}")
        itens += pagina["features"]
        deslocamento += pagina["paginacao"]["limite"]
        if deslocamento >= pagina["paginacao"]["total"] or not pagina["features"]:
            return itens, pagina["paginacao"]["total"]


def cadastro(nome, coordenadas):
    return {
        "operacao": "CADASTRO",
        "feature": {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": coordenadas},
            "properties": {"tipo": "PontoDeInteresse", "nome": nome, "categoria": "atendimento"},
        },
    }


def etapas():
    status, _, saude = chamar("GET", f"{WEB}/api/saude")
    confirmar(status == 200 and all(s["ok"] for s in saude.values()), f"serviços fora do ar: {saude}")
    yield "G5 → G1, G3 e G4 em pé (/api/saude)"

    status, _, vocab = chamar("GET", f"{WEB}/api/dominio/vocabularios/categoriaUso")
    confirmar(status == 200 and any(t["codigo"] == "ensino" for t in vocab["termos"]), f"vocabulário: {status}")
    yield "G5 → G1: vocabulários com rótulos"

    status, _, saude_g4 = chamar("GET", f"{G4}/saude")
    confirmar(status == 200 and saude_g4["versaoContrato"] == "1.0.0", f"/saude do G4: {status} {saude_g4}")
    yield "G4: /saude pública com contrato 1.0.0"

    objetos, total = todos_os_objetos()
    confirmar(total >= ESPERADOS and len(objetos) == total, f"catálogo com {total} objetos, esperados ao menos {ESPERADOS}")
    confirmar({f["properties"]["tipo"] for f in objetos} == {"Edificacao", "Via", "PontoDeInteresse", "AreaVerde"}, "faltam tipos")
    yield f"G5 → G4 → G2: {total} objetos lidos do 3DCityDB, dos quatro tipos"

    status, _, busca = chamar("GET", f"{WEB}/api/catalogo/v1/objetos?q=calvino")
    confirmar(status == 200 and [f["id"] for f in busca["features"]] == ["urn:upm:campus-hig:edificacao:41"], f"busca: {busca}")
    yield "Busca textual sem acento: 'calvino' → Edifício João Calvino"

    nome = f"Ponto de verificação {uuid.uuid4().hex[:6]}"
    status, cab, submissao = chamar("POST", f"{WEB}/api/ingestao/v1/submissoes",
                                    cadastro(nome, [-46.65145, -23.54746]), {"Idempotency-Key": str(uuid.uuid4())})
    confirmar(status == 201 and submissao["estado"] == "PENDENTE", f"cadastro: {status} {submissao}")
    yield f"G5 → G3 → G1: cadastro validado e PENDENTE ({submissao['id']})"

    status, _, recusa = chamar("POST", f"{WEB}/api/ingestao/v1/submissoes",
                               cadastro("Fora do campus", [-43.17, -22.95]), {"Idempotency-Key": str(uuid.uuid4())})
    regras = {d.get("regra") for d in recusa.get("detalhes", [])} if isinstance(recusa, dict) else set()
    confirmar(status == 422 and "INV-02" in regras, f"cadastro fora do campus: {status} {recusa}")
    yield "Cadastro fora do campus recusado com 422 e INV-02 do G1"

    etag = cab.get("ETag") or cab.get("etag") or '"1"'
    status, _, aprovada = chamar("POST", f"{G3}/v1/submissoes/{submissao['id']}/aprovar",
                                 cabecalhos={"Authorization": f"Bearer {REVISOR}", "If-Match": etag})
    confirmar(status == 200 and aprovada["estado"] == "APROVADA", f"aprovação: {status} {aprovada}")
    objeto_id = aprovada["resultado"]["objetoId"]
    yield f"G3 → G2: aprovado e gravado no 3DCityDB ({objeto_id})"

    caminho = f"{WEB}/api/catalogo/v1/objetos/{quote(objeto_id, safe=':')}"
    status, _, feature = chamar("GET", caminho)
    confirmar(status == 200 and feature["properties"]["nome"] == nome, f"objeto aprovado no catálogo: {status} {feature}")
    status, _, versoes = chamar("GET", f"{caminho}/versoes")
    confirmar(status == 200 and [v["versao"] for v in versoes["versoes"]] == [1], f"versões: {status} {versoes}")
    _, novo_total = todos_os_objetos()
    confirmar(novo_total == total + 1, f"catálogo deveria ter {total + 1} objetos, tem {novo_total}")
    yield "G4 → G2: objeto aprovado visível no catálogo, com histórico v1"


def main():
    print(f"Verificando a pilha em {WEB} (G3 em {G3})")
    passos = etapas()
    numero = 0
    try:
        for numero, descricao in enumerate(passos, 1):
            print(f"  ok {numero}. {descricao}")
    except (Falha, KeyError, TypeError, urllib.error.URLError) as erro:
        print(f"  FALHOU no passo {numero + 1}: {erro}", file=sys.stderr)
        return 1
    print(f"Pilha verificada de ponta a ponta: {numero} passos.")
    return 0


def aguardar(segundos=120):
    """Espera a interface responder antes de verificar (útil logo após o compose up)."""
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        try:
            if chamar("GET", f"{WEB}/api/saude")[0] == 200:
                return
        except urllib.error.URLError:
            pass
        time.sleep(2)


if __name__ == "__main__":
    aguardar()
    sys.exit(main())
