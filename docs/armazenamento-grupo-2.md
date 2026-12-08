# Spatial Storage — Grupo 2

Integrantes: Fábio e Rodrigo Madera.

O G2 guarda os objetos do G1 no **3DCityDB v5** (PostgreSQL 17, PostGIS 3.4, SRID 31983). O código é um módulo só,
o pacote `campus_armazenamento`, configurado por `G2_DSN`. Este documento é o contrato de leitura e gravação (A-02).

```
G5 ──▶ G4 (RepositorioCityDB) ──▶ campus_armazenamento ──▶ 3DCityDB
G3 (aprovação, carga inicial) ──┘
```

## Como os objetos ficam no banco

Cada **versão** de um objeto é uma feição em `citydb.feature`:

| Coluna ou tabela | Conteúdo |
|---|---|
| `objectclass_id` | Edificacao → `Building`, Via → `Road`, PontoDeInteresse → `GenericOccupiedSpace`, AreaVerde → `PlantCover` |
| `identifier`, `identifier_codespace` | IRI do G1, `urn:upm:campus-hig` |
| `objectid` | gml:id do G1 (`EDIFICACAO-41`) |
| `valid_from`, `valid_to` | `validoDe`, `validoAte` |
| `termination_date` | preenchida quando a versão deixa de ser a corrente |
| `updating_person`, `reason_for_update` | `alteradoPor`, `motivo` |
| `envelope` | retângulo da geometria |
| `citydb.geometry_data` | geometria em EPSG:31983 (Z = 0), propriedade `lod0Point`, `lod0MultiCurve` ou `lod0MultiSurface` |
| propriedade `name` | `nome` |
| propriedade `registroG2` | registro do histórico do G1 (com o objeto completo), em JSON |

O `citydb-tool export citygml` exporta o campus com as geometrias, apenas as versões correntes.

## Operações

| Função | Uso |
|---|---|
| `gravar(conexao, registro)` | grava uma versão (registro do contrato `historico-do-objeto`) e encerra a anterior. Se a versão já existe, não faz nada. Confirma junto com a transação do chamador. |
| `carregar(historicos)` | carga inicial: grava as versões que faltam. Pode rodar várias vezes. |
| `buscar(conexao, tipo, atributos, bbox, centro, raio, objeto_id)` | retratos correntes em ordem de IRI. Tipo e atributos são comparados no JSON; `bbox` (WGS 84) e `centro`/`raio` (metros, EPSG:31983) rodam no PostGIS. |
| `historico(conexao, objeto_id)` | registros em ordem decrescente de versão. |

## Quem chama

- **G3** (`campus_ingestao/repositorio.py`): ao subir, chama `carregar()` com os históricos do SQLite. Em cada
  aprovação, chama `gravar()` na mesma transação. O G2 confirma antes do SQLite, então uma falha no G2 desfaz a
  aprovação inteira.
- **G4** (`campus_catalog/repositorio.py`, `RepositorioCityDB`): usa `buscar()` e `historico()`. A busca textual
  roda no G4, sobre o resultado da consulta. Itens e total saem da mesma consulta. Falha de conexão vira
  `503 DEPENDENCIA_INDISPONIVEL`.

## Limites

- Os filtros de texto e a paginação rodam no G4, depois da consulta. Para o tamanho do campus (73 objetos), isso basta.
- Com o G2 fora do ar, a aprovação no G3 falha com 500 e nada é gravado.
- O G2 não confere a sequência de versões; quem garante a sequência é o G3.
- O histórico do Edifício 41 publicado pelo G1 não é carregado: o G2 começa da versão que o G3 tem.

## Testes

`tests/armazenamento/test_integracao_citydb.py` (marcados `integracao`; no CI, job `testes` do `ci.yml`, com o 3DCityDB como serviço):
o G4 lendo do G2 dá o mesmo resultado do catálogo em memória; a aprovação e a atualização no G3 aparecem no G4
com histórico; o G2 fora do ar vira 503.

## Decisões pendentes

| ID | Decisão | Envolvidos |
|---|---|---|
| A-02 | Aprovar este contrato | G2, G3 e G4 |
| A-06 | Acordar meta de desempenho e tempo limite (hoje 5 s) | G2, G4 e professores |
