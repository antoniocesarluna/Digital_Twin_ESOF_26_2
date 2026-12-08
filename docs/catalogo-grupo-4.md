# Catálogo e Busca de Objetos do Campus — Grupo 4

**Contrato v1.0.0, aprovado pelos professores e pelo G5 em 08/12/2026 (A-01).** A especificação, com requisitos, regras e cenários de aceitação, está em [especificacao-grupo-4.docx](especificacao-grupo-4.docx). É a minuta 0.1.0 que foi aprovada; as mudanças posteriores estão em [Histórico do contrato](#histórico-do-contrato).

O [OpenAPI](../openapi/catalogo.openapi.yaml) é a fonte de verdade: a API real serve esse mesmo documento em `/openapi.json`, e o mock usa o mesmo arquivo.

## O que o catálogo faz

O catálogo é um modelo de leitura dos objetos publicados: Edificação, Via, Ponto de Interesse e Área Verde. Não cadastra, não altera e não aprova objetos. Esses fluxos pertencem ao G3. O caminho de leitura é **G5 → API do G4 → adaptador do G2 → CityDB**.

| Rota | Resposta | Uso |
| --- | --- | --- |
| `GET /v1/objetos` | `application/geo+json`: `FeatureCollection` com `paginacao` | Busca por texto, tipo, classificação, bbox ou raio |
| `GET /v1/objetos/{objetoId}` | `application/geo+json`: `Feature` | Retrato corrente pelo IRI completo |
| `GET /v1/objetos/{objetoId}/versoes` | `application/json` | Resumo das versões, da mais recente para a mais antiga |
| `GET /v1/objetos/{objetoId}/versoes/{versao}` | `application/json` | Retrato histórico, com a `feature` |
| `GET /saude` | `application/json` | Rota pública, sem token: `200` quando o repositório de leitura responde e `503` quando não responde |

Regras principais:

- Os filtros são combinados por AND.
- Parâmetro desconhecido, repetido, malformado, fora dos limites ou incompatível com o `tipo` retorna `400`. Nenhum filtro é ignorado em silêncio.
- Coordenadas chegam em WGS 84, na ordem longitude, latitude.
- A bbox inclui objetos cuja geometria cruza ou toca o retângulo.
- O raio é medido em metros, em EPSG:31983, até a geometria completa do objeto.
- Os itens vêm ordenados pelo IRI, e o total é contado antes da paginação.
- Uma busca vazia retorna `200`. Uma falha do repositório retorna `503`, nunca uma coleção vazia.
- Os polígonos saem com os anéis na orientação da RFC 7946. As fixtures do G1 estão em sentido horário, e o catálogo corrige a orientação apenas na projeção.

## Executar a API local

Na raiz do repositório, com Python 3.11 ou superior:

```bash
python3 -m venv .catalogo/venv
source .catalogo/venv/bin/activate
python -m pip install -r requirements.txt
export CATALOGO_TOKENS='{"token-leitor":{"usuario":"leitor.demo","perfil":"leitor"}}'
export CATALOGO_ORIGENS='http://localhost:8080'
python -m uvicorn campus_catalog.api:criar_app --factory --host 127.0.0.1 --port 8004
```

| Variável | Uso |
| --- | --- |
| `CATALOGO_TOKENS` | JSON `{token: {usuario, perfil}}`. Tem precedência sobre o arquivo. |
| `CATALOGO_TOKENS_ARQUIVO` | Caminho de um arquivo JSON no mesmo formato: o arquivo único de identidades proposto para G3, G4 e G5 (A-03). |
| `CATALOGO_PERFIS_CONSULTA` | Perfis que podem consultar, separados por vírgula. Padrão: `leitor`, `autor` e `revisor`. |
| `CATALOGO_ORIGENS` | Origens liberadas no CORS, separadas por vírgula. O G5 usa o proxy PHP e não precisa de CORS. |
| `G2_DSN` | Lê do 3DCityDB por meio do G2 (`RepositorioCityDB`). Sem ela, o catálogo usa a fixture em memória. |
| `CATALOGO_MODELO` | No modo em memória, troca a fixture de 12 objetos por outra, como `examples/valid/modelo-campus-completo.json`. |

Os tokens são exemplos locais. Sem tokens configurados, todas as rotas, exceto `/saude`, recusam acesso.

```bash
curl -s 'http://localhost:8004/saude'
curl -s 'http://localhost:8004/v1/objetos?tipo=PontoDeInteresse&categoria=achados-e-perdidos&bbox=-46.653,-23.549,-46.650,-23.546' \
  -H 'Authorization: Bearer token-leitor'
curl -s 'http://localhost:8004/v1/objetos?q=computacao' -H 'Authorization: Bearer token-leitor'
curl -s 'http://localhost:8004/v1/objetos?centro=-46.65132821,-23.54799468&raio=60' -H 'Authorization: Bearer token-leitor'
curl -s 'http://localhost:8004/v1/objetos/urn:upm:campus-hig:edificacao:41/versoes' -H 'Authorization: Bearer token-leitor'
```

Com Docker, `docker compose up -d g4-catalogo` sobe a API em `http://localhost:8004`, lendo do 3DCityDB que o G3 carrega ao iniciar. O `docker compose up -d --build` sobe a pilha inteira, com a interface do G5 em `http://localhost:8080`.

## Executar o mock

```bash
docker compose up -d g4-mock
# ou, sem Docker:
npx @stoplight/prism-cli@5 mock --multiprocess=false -h 127.0.0.1 -p 4014 openapi/catalogo.openapi.yaml
```

O mock escuta em `http://localhost:4014` e exige um `Authorization: Bearer` qualquer, exceto em `/saude`. Em Docker, o Prism precisa de `--multiprocess=false`, como no mock do G3; sem essa opção ele não responde. Para escolher um exemplo, envie o cabeçalho `Prefer`:

| Cenário | Requisição |
| --- | --- |
| Coleção com Achados e Perdidos | `GET /v1/objetos?tipo=PontoDeInteresse&categoria=achados-e-perdidos` com `Prefer: example=listaPontos` |
| Coleção vazia | `GET /v1/objetos?bbox=-43.2,-22.95,-43.1,-22.9` com `Prefer: example=listaVazia` |
| Edificação 41 com Pavimentos | `GET /v1/objetos/urn:upm:campus-hig:edificacao:41` |
| Versões do 41 e versão 1 | `GET /v1/objetos/urn:upm:campus-hig:edificacao:41/versoes` e `/versoes/1` |
| bbox inválida | `Prefer: code=400, example=bboxInvalida` |
| Filtro incompatível com o tipo | `Prefer: code=400, example=filtroIncompativel` |
| Repositório indisponível | `Prefer: code=503, example=dependenciaIndisponivel` |
| Histórico indisponível | `GET .../versoes` com `Prefer: code=503, example=historicoIndisponivel` |

O mock devolve exemplos, mas não executa buscas, paginação, conversão espacial nem autorização. Os exemplos de sucesso são gerados pela API real a partir da fixture e do histórico publicados pelo G1. Um teste garante que continuem iguais às respostas da implementação.

## Testes e harness

```bash
python -m pytest -q tests/catalogo --cov=campus_catalog
```

| Arquivo | O que verifica |
| --- | --- |
| `tests/catalogo/test_filtros.py` | G4-RN-01 a RN-10: parâmetros, limites e combinações (CT-04, CT-07); busca textual (CT-02) |
| `tests/catalogo/test_espacial.py` | bbox que toca a borda com o centroide fora (CT-05); raio no limite exato, logo além do limite, até o polígono e sem tratar graus como metros (CT-06); orientação RFC 7946 (CT-03) |
| `tests/catalogo/test_api.py` | CT-01 a CT-16 contra a API real; cada corpo é validado contra o schema da rota no OpenAPI |
| `tests/catalogo/test_openapi.py` | OpenAPI 3.1 válido; exemplos conformes e idênticos às respostas reais; enumerações iguais aos vocabulários do G1; limites do contrato iguais aos da implementação |
| `tests/catalogo/test_pact.py` | CT-17: o consumidor G5 gera o pacto com o Pact e o provedor G4 real o verifica em uvicorn, com estados preparados |
| `tests/catalogo/test_repositorio_citydb.py` | `RepositorioCityDB` sem banco: busca textual e paginação no G4, versões, e falhas do driver (conexão, timeout, conexão perdida) virando `503` |
| `tests/catalogo/test_versionamento.py` | O detector de mudanças incompatíveis classifica MAJOR, MINOR e PATCH e exige o incremento de versão |

No CI único (`.github/workflows/ci.yml`), o job `testes` roda esses testes com cobertura mínima de 85% e, com o 3DCityDB como serviço, a leitura do G4 pelo G2 (`tests/armazenamento`); o job `contratos` aplica o detector de mudanças incompatíveis; o job `docker` verifica o mock e a pilha de ponta a ponta (`tools/verificar_pilha.py`).

Quando um vocabulário do G1 mudar, `test_enumeracoes_sao_os_vocabularios_do_g1` falha até o contrato do G4 ser atualizado. Esse é o aviso previsto pela política de versionamento do G1 (seção 6.1): um novo valor de vocabulário é uma mudança MINOR.

## Histórico do contrato

| Versão | Data | Mudança |
| --- | --- | --- |
| 0.1.0 | 02/12/2026 | Minuta da especificação e do OpenAPI, integrada no PR #3. |
| 1.0.0 | 08/12/2026 | Contrato aprovado pelos professores e pelo G5 (A-01). Nova rota pública `GET /saude` (mudança MINOR). |

A partir da 1.0.0 vale a mesma política do Campus Domain (seção 4.6.1 do documento consolidado):

- **MAJOR:** remover rota, operação, parâmetro, resposta ou schema; tornar parâmetro ou campo obrigatório; restringir tipo ou enumeração; exigir credencial onde não havia.
- **MINOR:** rota, operação, parâmetro opcional, resposta, schema ou valor de enumeração novos.
- **PATCH:** descrições e exemplos, sem efeito na validação.

`tools/detectar_breaking_change_catalogo.py` compara o contrato com a base do pull request e bloqueia o CI quando `info.version` não acompanha a mudança. Mudanças MAJOR exigem aviso ao G5 e nova aprovação.

```bash
python tools/detectar_breaking_change_catalogo.py --base origin/main
```

## Integração

- **G1:** o catálogo usa `campus_domain.para_geojson()` na projeção e lê os vocabulários de `schemas/vocab/`. Resposta ao pedido de "campos indexados para busca" (seção 10.1 do documento do G1):
  - texto: `nome`, `homenageado`, `unidadesOcupantes` e `endereco.logradouro`;
  - classificação: `tipo`, `categoriaUso`, `numeroMapa`, `localizacao`, `situacao`, `categoria`, `classe`, `revestimento` e `cobertura`;
  - espaço: a geometria completa.
- **G2:** a leitura passa pela porta `RepositorioLeitura` (`campus_catalog/repositorio.py`), com as operações `buscar`, `obter`, `listar_versoes` e `obter_versao`. Com `G2_DSN` definido, o `RepositorioCityDB` lê do 3DCityDB por meio do pacote `campus_armazenamento` (contrato em `docs/armazenamento-grupo-2.md`); sem ele, o `RepositorioEmMemoria` atende a porta com a fixture e o histórico do Edifício 41 publicados pelo G1. O adaptador do G2 deve:
  - aplicar os predicados no banco;
  - devolver o total filtrado do mesmo retrato de leitura;
  - levantar `DependenciaIndisponivel` em caso de falha ou timeout;
  - levantar `HistoricoIndisponivel` quando não tiver o histórico.

  As exceções ficam em `campus_catalog/erros.py`. Dados que o catálogo não consegue representar, como geometria malformada ou Feature fora do schema do contrato, viram `503 DADOS_INVALIDOS`, e não um `500` ou um `200` fora do contrato.
- **G3:** o catálogo não lê o banco da ingestão. Uma aprovação aparece no catálogo quando o objeto é persistido no repositório do G2. Por isso o primeiro recorte não depende de eventos (A-04).
- **G5:** consome a API em `:8004` pelo proxy PHP. Para o indicador de estado, `GET /saude` é mais barato que `GET /v1/objetos?limite=1` e não precisa de token. O pacto em `tests_g4/test_pact.py` descreve o que o cliente consome. O G5 pode passar a manter esse lado consumidor.
- **Identidade comum (A-03):** o G4 já lê o arquivo único proposto no documento consolidado (`CATALOGO_TOKENS_ARQUIVO`, formato `{token: {usuario, perfil}}`) e aceita o perfil `leitor`. Para o mesmo arquivo servir aos três, o G3 precisa aceitar ou ignorar tokens de perfil `leitor`; hoje ele só aceita `autor` e `revisor`.

## Limitações conhecidas

- No modo em memória, só o Edifício 41 tem histórico publicado pelo G1. Para os demais objetos, as rotas de versões retornam `503 HISTORICO_INDISPONIVEL`, em vez de uma versão 1 inventada (CT-14).
- Com o G2, todo objeto tem histórico, mas ele começa na carga inicial do G3: as duas versões do Edifício 41 publicadas pelo G1 não estão no 3DCityDB. Carregá-las é pendência do G2 com o G1 (pendência 7 do documento consolidado).
- As coordenadas dos exemplos do contrato acompanham a georreferência do G1 de 07/12/2026.
- Sem cursores: a paginação por deslocamento não oferece snapshot entre páginas.
- Consumo de eventos (CT-18), desativação de tipos sem `situacao` (A-05) e meta de desempenho (A-06) continuam pendentes de acordo.

## Decisões

| ID | Decisão | Envolvidos | Situação |
| --- | --- | --- | --- |
| A-01 | Aprovar rotas, projeções, filtros, erros, paginação e limites deste contrato | G4, G5 e professores | **Resolvida** em 08/12/2026: contrato 1.0.0 |
| A-02 | Publicar o contrato de leitura do G2: dados correntes, total consistente e histórico | G2 e G4 | Publicado em `docs/armazenamento-grupo-2.md` e em uso; falta a aprovação formal |
| A-03 | Acordar o contrato de identidade e permissões | G3, G4 e G5 | Parte do G4 feita (perfil `leitor` e arquivo de tokens); falta o G3 |
| A-04 | Confirmar a leitura direta no primeiro recorte e o papel dos eventos | G2, G3 e G4 | Leitura direta no 3DCityDB mantida; o G3 já publica eventos no RabbitMQ, e o consumo pelo G4 segue fora do recorte |
| A-05 | Definir a desativação de tipos sem `situacao` | G1, G2, G3 e G4 | Aberta |
| A-06 | Acordar meta de desempenho, timeout e ambiente de medição | G2, G4 e professores | Aberta; o G2 usa timeout de 5 s |
