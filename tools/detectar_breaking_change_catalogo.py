"""Compara o contrato do catálogo (G4) com o de uma revisão base e exige o incremento de versão correto.

A política é a mesma do Campus Domain (seção 4.6.1 do documento consolidado):
- MAJOR: remover rota, operação, parâmetro, resposta, tipo de mídia, schema, alternativa de oneOf/anyOf ou
  valor de enumeração; tornar parâmetro ou campo obrigatório; trocar o schema de uma resposta; restringir
  tipo, formato, padrão ou limite (minimum, maximum, minLength, maxLength, minItems, maxItems...);
  exigir credencial onde não havia.
- MINOR: rota, operação, parâmetro opcional, resposta, tipo de mídia, schema ou valor novos; limites relaxados.
- PATCH: só descrições e exemplos.

A regra de incremento de versão reaproveita `versao_suficiente()` do detector do G1.

uso: python tools/detectar_breaking_change_catalogo.py --base origin/main
"""

import argparse
import importlib.util
import json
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
versao_suficiente = _g1.versao_suficiente
MAJOR, MINOR, PATCH, NOME = _g1.MAJOR, _g1.MINOR, _g1.PATCH, _g1.NOME

# Mudança que restringe valores antes aceitos (MAJOR) ou que relaxa (MINOR).
LIMITES_INFERIORES = ("minimum", "exclusiveMinimum", "minLength", "minItems", "minProperties")
LIMITES_SUPERIORES = ("maximum", "exclusiveMaximum", "maxLength", "maxItems", "maxProperties")
RESTRICOES = ("type", "const", "$ref", "pattern", "format")
CONDICIONAIS = ("if", "then", "else", "not")


def _canonico(valor) -> str:
    return json.dumps(valor, sort_keys=True, ensure_ascii=False)


def comparar_schema(velho, novo, caminho="#") -> list:
    """Devolve [(nível, descrição)] das diferenças de validação entre dois schemas JSON."""
    if not isinstance(velho, dict) or not isinstance(novo, dict):
        return [] if velho == novo else [(MAJOR, f"{caminho}: definição alterada")]
    achados = []
    for chave in RESTRICOES:
        if chave in novo and velho.get(chave) != novo[chave]:
            achados.append((MAJOR, f"{caminho}: '{chave}' {'alterado' if chave in velho else 'acrescentado'}"))
        elif chave in velho and chave not in novo:
            achados.append((MINOR, f"{caminho}: '{chave}' removido"))

    if "enum" in velho or "enum" in novo:
        if "enum" not in velho:
            achados.append((MAJOR, f"{caminho}: enumeração acrescentada"))
        elif "enum" not in novo:
            achados.append((MINOR, f"{caminho}: enumeração removida"))
        else:
            a, b = set(map(_canonico, velho["enum"])), set(map(_canonico, novo["enum"]))
            if a - b:
                achados.append((MAJOR, f"{caminho}: valores removidos da enumeração {sorted(a - b)}"))
            if b - a:
                achados.append((MINOR, f"{caminho}: valores novos na enumeração {sorted(b - a)}"))

    for chave in LIMITES_INFERIORES + LIMITES_SUPERIORES:
        restringe = (lambda v, n: n > v) if chave in LIMITES_INFERIORES else (lambda v, n: n < v)
        if chave in novo and (chave not in velho or restringe(velho[chave], novo[chave])):
            achados.append((MAJOR, f"{caminho}: '{chave}' restringido para {novo[chave]}"))
        elif chave in velho and (chave not in novo or restringe(novo[chave], velho[chave])):
            achados.append((MINOR, f"{caminho}: '{chave}' relaxado"))

    if velho.get("default") != novo.get("default"):
        achados.append((MINOR, f"{caminho}: 'default' alterado"))

    requeridos_novos = set(novo.get("required", [])) - set(velho.get("required", []))
    if requeridos_novos:
        achados.append((MAJOR, f"{caminho}: campos passaram a ser obrigatórios {sorted(requeridos_novos)}"))
    if set(velho.get("required", [])) - set(novo.get("required", [])):
        achados.append((MINOR, f"{caminho}: campos deixaram de ser obrigatórios"))

    av, an = velho.get("additionalProperties", True), novo.get("additionalProperties", True)
    if av is not False and an is False:
        achados.append((MAJOR, f"{caminho}: passou a rejeitar campos adicionais"))
    elif av is False and an is not False:
        achados.append((MINOR, f"{caminho}: passou a aceitar campos adicionais"))
    elif isinstance(av, dict) and isinstance(an, dict):
        achados += comparar_schema(av, an, f"{caminho}/additionalProperties")

    pv, pn = velho.get("properties", {}), novo.get("properties", {})
    for nome in sorted(pv.keys() - pn.keys()):
        achados.append((MAJOR, f"{caminho}/properties/{nome}: removido"))
    for nome in sorted(pn.keys() - pv.keys()):
        achados.append((MINOR, f"{caminho}/properties/{nome}: adicionado"))
    for nome in sorted(pv.keys() & pn.keys()):
        achados += comparar_schema(pv[nome], pn[nome], f"{caminho}/properties/{nome}")

    if "items" in velho or "items" in novo:
        achados += comparar_schema(velho.get("items", {}), novo.get("items", {}), f"{caminho}/items")

    for chave in ("oneOf", "anyOf"):
        a = {_canonico(x): x for x in velho.get(chave, [])}
        b = {_canonico(x): x for x in novo.get(chave, [])}
        for alternativa in sorted(a.keys() - b.keys()):
            achados.append((MAJOR, f"{caminho}/{chave}: alternativa removida {alternativa}"))
        for alternativa in sorted(b.keys() - a.keys()):
            achados.append((MINOR, f"{caminho}/{chave}: alternativa nova {alternativa}"))
    a = set(map(_canonico, velho.get("allOf", [])))
    b = set(map(_canonico, novo.get("allOf", [])))
    if b - a:
        achados.append((MAJOR, f"{caminho}/allOf: restrição acrescentada"))
    if a - b:
        achados.append((MINOR, f"{caminho}/allOf: restrição removida"))

    for chave in CONDICIONAIS:
        if _canonico(velho.get(chave)) != _canonico(novo.get(chave)):
            achados.append((MAJOR, f"{caminho}: '{chave}' alterado"))
    return achados


def _resolver(doc: dict, no):
    while isinstance(no, dict) and "$ref" in no:
        alvo = doc
        for parte in no["$ref"].removeprefix("#/").split("/"):
            alvo = alvo[parte]
        no = alvo
    return no


def _parametros(doc: dict, item_de_caminho: dict, op: dict) -> dict:
    """Parâmetros efetivos: os do caminho, sobrepostos pelos da operação, por (in, name)."""
    efetivos = {}
    for origem in (item_de_caminho.get("parameters", []), op.get("parameters", [])):
        for p in (_resolver(doc, x) for x in origem):
            efetivos[(p["in"], p["name"])] = p
    return efetivos


def _publica(doc: dict, op: dict) -> bool:
    return op.get("security", doc.get("security", [])) == []


def _comparar_respostas(velho: dict, novo: dict, rv: dict, rn: dict, onde: str) -> list:
    achados = []
    for codigo in sorted(rv.keys() - rn.keys()):
        achados.append((MAJOR, f"{onde}: resposta {codigo} removida"))
    for codigo in sorted(rn.keys() - rv.keys()):
        achados.append((MINOR, f"{onde}: resposta {codigo} nova"))
    for codigo in sorted(rv.keys() & rn.keys()):
        a, b = _resolver(velho, rv[codigo]), _resolver(novo, rn[codigo])
        ca, cb = a.get("content", {}), b.get("content", {})
        for midia in sorted(ca.keys() - cb.keys()):
            achados.append((MAJOR, f"{onde}: resposta {codigo} deixou de oferecer {midia}"))
        for midia in sorted(cb.keys() - ca.keys()):
            achados.append((MINOR, f"{onde}: resposta {codigo} passou a oferecer {midia}"))
        for midia in sorted(ca.keys() & cb.keys()):
            achados += [(n, f"{onde}: resposta {codigo} {midia} {d}")
                        for n, d in comparar_schema(ca[midia].get("schema", {}), cb[midia].get("schema", {}))]
        ha, hb = a.get("headers", {}), b.get("headers", {})
        for cabecalho in sorted(ha.keys() - hb.keys()):
            achados.append((MAJOR, f"{onde}: resposta {codigo} deixou de enviar o cabeçalho {cabecalho}"))
        for cabecalho in sorted(hb.keys() - ha.keys()):
            achados.append((MINOR, f"{onde}: resposta {codigo} passou a enviar o cabeçalho {cabecalho}"))
    return achados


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
            av, an = _parametros(velho, pv[rota], ov), _parametros(novo, pn[rota], on)
            for chave in sorted(av.keys() - an.keys()):
                achados.append((MAJOR, f"{onde}: parâmetro {chave[1]} removido"))
            for chave in sorted(an.keys() - av.keys()):
                nivel = MAJOR if an[chave].get("required") else MINOR
                achados.append((nivel, f"{onde}: parâmetro {chave[1]} novo{' e obrigatório' if nivel == MAJOR else ''}"))
            for chave in sorted(av.keys() & an.keys()):
                if an[chave].get("required") and not av[chave].get("required"):
                    achados.append((MAJOR, f"{onde}: parâmetro {chave[1]} passou a ser obrigatório"))
                achados += [(n, f"{onde}: parâmetro {chave[1]} {d}")
                            for n, d in comparar_schema(av[chave].get("schema", {}), an[chave].get("schema", {}))]
            achados += _comparar_respostas(velho, novo, ov.get("responses", {}), on.get("responses", {}), onde)
    sv = velho.get("components", {}).get("schemas", {})
    sn = novo.get("components", {}).get("schemas", {})
    for nome in sorted(sv.keys() - sn.keys()):
        achados.append((MAJOR, f"#/components/schemas/{nome}: removido"))
    for nome in sorted(sn.keys() - sv.keys()):
        achados.append((MINOR, f"#/components/schemas/{nome}: novo"))
    for nome in sorted(sv.keys() & sn.keys()):
        achados += comparar_schema(sv[nome], sn[nome], f"#/components/schemas/{nome}")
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


def _git(*args):
    return subprocess.run(["git", *args], cwd=RAIZ, capture_output=True, text=True)


def ler_base(base: str):
    """Contrato na revisão base; None se a revisão existe mas ainda não tinha o contrato.

    Revisão inexistente ou ilegível é erro (ValueError): a verificação não pode ser desligada em silêncio.
    """
    if _git("rev-parse", "--verify", "--quiet", f"{base}^{{tree}}").returncode != 0:
        raise ValueError(f"revisão base {base!r} não encontrada")
    if _git("cat-file", "-e", f"{base}:{CONTRATO}").returncode != 0:
        return None
    resultado = _git("show", f"{base}:{CONTRATO}")
    if resultado.returncode != 0:
        raise ValueError(f"não foi possível ler {CONTRATO} em {base}: {resultado.stderr.strip()}")
    return yaml.safe_load(resultado.stdout)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--base", required=True, help="revisão git de referência, por exemplo origin/main ou HEAD^")
    base = ap.parse_args().base
    try:
        velho = ler_base(base)
    except ValueError as erro:
        print(f"ERRO: {erro}", file=sys.stderr)
        return 2
    if velho is None:
        print(f"{CONTRATO} não existe em {base}: nada a comparar.")
        return 0
    novo = yaml.safe_load((RAIZ / CONTRATO).read_text("utf-8"))
    nivel, achados, ok = avaliar(velho, novo)
    for n, d in sorted(achados, key=lambda a: (-a[0], a[1])):
        print(f"[{NOME[n]}] {d}")
    antiga, nova = (".".join(map(str, versao(d))) for d in (velho, novo))
    print(f"\nMudança exigida: {NOME[nivel]} | versão {antiga} -> {nova} | {'OK' if ok else 'BLOQUEADO'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
