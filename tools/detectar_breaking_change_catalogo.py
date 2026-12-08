"""Compara o contrato do catálogo (G4) com o de uma revisão base e exige o incremento de versão correto.

A política é a mesma do Campus Domain (seção 4.6.1 do documento consolidado):
- MAJOR: remover rota, operação, parâmetro, resposta ou schema; tornar parâmetro obrigatório;
  exigir credencial onde não havia; mudança incompatível num schema.
- MINOR: rota, operação, parâmetro opcional, resposta ou schema novos.
- PATCH: só descrições e exemplos.

As regras de schema reaproveitam `comparar()` do detector do G1.

uso: python tools/detectar_breaking_change_catalogo.py --base origin/main
"""

import argparse
import importlib.util
import pathlib
import re
import subprocess
import sys

import yaml

RAIZ = pathlib.Path(__file__).resolve().parents[1]
CONTRATO = "openapi/catalogo.openapi.yaml"
METODOS = ("get", "put", "post", "delete", "patch", "head", "options")

_spec = importlib.util.spec_from_file_location("detector_g1", RAIZ / "tools" / "detectar_breaking_change.py")
assert _spec is not None and _spec.loader is not None
_g1 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_g1)
comparar, versao_suficiente = _g1.comparar, _g1.versao_suficiente
MAJOR, MINOR, PATCH, NOME = _g1.MAJOR, _g1.MINOR, _g1.PATCH, _g1.NOME


def _resolver(doc: dict, no):
    while isinstance(no, dict) and "$ref" in no:
        alvo = doc
        for parte in no["$ref"].removeprefix("#/").split("/"):
            alvo = alvo[parte]
        no = alvo
    return no


def _parametros(doc: dict, op: dict) -> dict:
    return {(p["in"], p["name"]): p for p in (_resolver(doc, x) for x in op.get("parameters", []))}


def _publica(doc: dict, op: dict) -> bool:
    return op.get("security", doc.get("security", [])) == []


def comparar_contratos(velho: dict, novo: dict) -> list:
    """Devolve [(nível, descrição)] das diferenças entre dois documentos OpenAPI."""
    achados = []
    pv, pn = velho.get("paths", {}), novo.get("paths", {})
    for rota in sorted(pv.keys() - pn.keys()):
        achados.append((MAJOR, f"{rota}: rota removida"))
    for rota in sorted(pn.keys() - pv.keys()):
        achados.append((MINOR, f"{rota}: rota nova"))
    for rota in sorted(pv.keys() & pn.keys()):
        mv = {m: o for m, o in pv[rota].items() if m in METODOS}
        mn = {m: o for m, o in pn[rota].items() if m in METODOS}
        for m in sorted(mv.keys() - mn.keys()):
            achados.append((MAJOR, f"{m.upper()} {rota}: operação removida"))
        for m in sorted(mn.keys() - mv.keys()):
            achados.append((MINOR, f"{m.upper()} {rota}: operação nova"))
        for m in sorted(mv.keys() & mn.keys()):
            ov, on, onde = mv[m], mn[m], f"{m.upper()} {rota}"
            if _publica(velho, ov) and not _publica(novo, on):
                achados.append((MAJOR, f"{onde}: passou a exigir credencial"))
            elif not _publica(velho, ov) and _publica(novo, on):
                achados.append((MINOR, f"{onde}: deixou de exigir credencial"))
            av, an = _parametros(velho, ov), _parametros(novo, on)
            for chave in sorted(av.keys() - an.keys()):
                achados.append((MAJOR, f"{onde}: parâmetro {chave[1]} removido"))
            for chave in sorted(an.keys() - av.keys()):
                nivel = MAJOR if an[chave].get("required") else MINOR
                achados.append((nivel, f"{onde}: parâmetro {chave[1]} novo{' e obrigatório' if nivel == MAJOR else ''}"))
            for chave in sorted(av.keys() & an.keys()):
                if an[chave].get("required") and not av[chave].get("required"):
                    achados.append((MAJOR, f"{onde}: parâmetro {chave[1]} passou a ser obrigatório"))
                achados += [(n, f"{onde}: parâmetro {chave[1]} {d}")
                            for n, d in comparar(av[chave].get("schema", {}), an[chave].get("schema", {}), "#")]
            rv, rn = set(ov.get("responses", {})), set(on.get("responses", {}))
            for codigo in sorted(rv - rn):
                achados.append((MAJOR, f"{onde}: resposta {codigo} removida"))
            for codigo in sorted(rn - rv):
                achados.append((MINOR, f"{onde}: resposta {codigo} nova"))
    sv = velho.get("components", {}).get("schemas", {})
    sn = novo.get("components", {}).get("schemas", {})
    for nome in sorted(sv.keys() - sn.keys()):
        achados.append((MAJOR, f"#/components/schemas/{nome}: removido"))
    for nome in sorted(sn.keys() - sv.keys()):
        achados.append((MINOR, f"#/components/schemas/{nome}: novo"))
    for nome in sorted(sv.keys() & sn.keys()):
        achados += comparar(sv[nome], sn[nome], f"#/components/schemas/{nome}")
    if not achados and _sem_versao(velho) != _sem_versao(novo):
        achados.append((PATCH, "descrições ou exemplos alterados"))
    return achados


def _sem_versao(doc: dict) -> dict:
    return {**doc, "info": {k: v for k, v in doc.get("info", {}).items() if k not in ("version", "description")}}


def versao(doc: dict) -> tuple:
    correspondencia = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)", str(doc["info"]["version"]))
    if correspondencia is None:
        raise ValueError(f"info.version fora do formato MAJOR.MINOR.PATCH: {doc['info']['version']!r}")
    return tuple(int(x) for x in correspondencia.groups())


def avaliar(velho: dict, novo: dict) -> tuple:
    """Devolve (nível exigido, achados, versão suficiente?)."""
    achados = comparar_contratos(velho, novo)
    nivel = max((n for n, _ in achados), default=0)
    return nivel, achados, versao_suficiente(versao(velho), versao(novo), nivel)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="revisão git de referência, por exemplo origin/main ou HEAD^")
    base = ap.parse_args().base
    resultado = subprocess.run(["git", "show", f"{base}:{CONTRATO}"], cwd=RAIZ, capture_output=True, text=True)
    if resultado.returncode != 0:
        print(f"{CONTRATO} não existe em {base}: nada a comparar.")
        return 0
    velho = yaml.safe_load(resultado.stdout)
    novo = yaml.safe_load((RAIZ / CONTRATO).read_text("utf-8"))
    nivel, achados, ok = avaliar(velho, novo)
    for n, d in sorted(achados, key=lambda a: (-a[0], a[1])):
        print(f"[{NOME[n]}] {d}")
    antiga, nova = (".".join(map(str, versao(d))) for d in (velho, novo))
    print(f"\nMudança exigida: {NOME[nivel]} | versão {antiga} -> {nova} | {'OK' if ok else 'BLOQUEADO'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
