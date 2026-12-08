# Gêmeo Digital Urbano do Campus

Projeto da disciplina de Engenharia de Software do PPGCA/Mackenzie (Profs. Alexandre Cardoso e Fábio Lopes).
Representação digital do Campus Higienópolis: edificações, vias, pontos de interesse e áreas verdes com geometria,
atributos e histórico de versões, consultados num mapa e cadastrados por um fluxo com revisão.

O sistema é dividido em cinco Bounded Contexts (DDD), um por grupo, ligados por contratos (SDD):

| Grupo | Contexto | Código | Contrato | Documentação |
|---|---|---|---|---|
| G1 | Campus Domain (Core Domain) | `campus_domain/` | `schemas/`, `openapi/campus-domain.openapi.json` (1.0.0) | [docs/campus-domain-grupo-1.md](docs/campus-domain-grupo-1.md) |
| G2 | Spatial Storage (3DCityDB) | `campus_armazenamento/` | [docs/armazenamento-grupo-2.md](docs/armazenamento-grupo-2.md) | idem |
| G3 | Object Ingestion | `campus_ingestao/` | `openapi/ingestao.openapi.yaml` (0.2.0) | [docs/ingestao-grupo-3.md](docs/ingestao-grupo-3.md) |
| G4 | Catalog & Search | `campus_catalog/` | `openapi/catalogo.openapi.yaml` (1.0.0) | [docs/catalogo-grupo-4.md](docs/catalogo-grupo-4.md) |
| G5 | Spatial Visualization | `public/`, `src/`, `templates/` | consome os OpenAPI de G3 e G4 | [docs/visualizacao-grupo-5.md](docs/visualizacao-grupo-5.md) |

Fluxo: o G5 consulta o catálogo do G4, que lê do 3DCityDB por meio do G2; o cadastro passa do G5 ao G3, que valida
com a biblioteca do G1 e, na aprovação, grava no G2 e publica o evento de domínio no RabbitMQ.
Linguagem ubíqua, invariantes e ADRs estão em [docs/](docs/).

## Executar com Docker

```bash
docker compose up -d --build --wait                         # interface, G1, G2, G3, G4 e mocks, com o campus completo
python tools/verificar_pilha.py                             # verificação de ponta a ponta pela interface
docker compose --profile eventos up -d --build g3-publicador  # opcional: RabbitMQ e publicador de eventos
```

| Serviço | Porta | Serviço | Porta |
|---|---|---|---|
| Interface (G5) | 8080 | Ingestão (G3) | 8003 |
| Campus Domain (G1) | 8081 | Catálogo (G4) | 8004 |
| 3DCityDB (G2) | 5432 | Mocks Prism de G1, G3 e G4 | 4010, 4011, 4014 |

Um único `Dockerfile` gera duas imagens: o alvo `servicos` (Python, usado por G1, G3, publicador e G4, cada um
com seu comando no `docker-compose.yml`) e o alvo `web` (PHP, interface do G5). As imagens rodam sem root e têm
healthcheck. O `docker-compose.override.yml` só monta o código do G5 para edição ao vivo.

Aprovar e rejeitar submissões ainda é feito pela API do G3 (seção 11.3 do documento consolidado):

```bash
curl -s http://localhost:8003/v1/submissoes -H "Authorization: Bearer token-revisor"
curl -s -X POST http://localhost:8003/v1/submissoes/ID/aprovar -H "Authorization: Bearer token-revisor" -H 'If-Match: "1"'
```

## Desenvolvimento sem Docker

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt          # requirements.txt (execução) + testes, lint e Pact
pytest                                       # todos os contextos
```

Cada serviço sobe como descrito na documentação do seu grupo. Sem `G2_DSN`, G3 e G4 usam bancos próprios
(SQLite e memória) e a aprovação não aparece no catálogo.

## Estrutura

```text
├── campus_domain/          G1 — biblioteca, validação, GeoJSON, CityGML, serviço HTTP
├── campus_armazenamento/   G2 — leitura e gravação no 3DCityDB
├── campus_ingestao/        G3 — API de submissão e revisão, conversão KML/DXF, publicador
├── campus_catalog/         G4 — API de consulta
├── public/ src/ templates/ G5 — interface PHP + Leaflet
├── schemas/ examples/      contrato do G1: JSON Schema, vocabulários, exemplos válidos e inválidos
├── openapi/                contratos HTTP de G1, G3 e G4
├── tests/                  dominio/ (G1), armazenamento/ (G2), ingestao/ (G3), catalogo/ (G4)
├── tools/                  geradores do contrato, detectores de mudança incompatível, verificação da pilha
├── docs/                   documentação por grupo, linguagem ubíqua, invariantes, ADRs
├── Dockerfile              alvos servicos (Python) e web (PHP)
├── docker-compose.yml      pilha completa e mocks
├── requirements.txt        dependências de execução de todos os serviços Python
└── requirements-dev.txt    testes, lint, tipos e ferramentas do CI
```

## Testes

`pytest` roda os testes de todos os contextos a partir de `tests/`. Os testes marcados `integracao` precisam de
serviços externos e são pulados sem eles:

```bash
docker compose up -d --wait g2-citydb && docker compose --profile eventos up -d --wait g3-rabbitmq
docker compose --profile eventos exec g3-rabbitmq sh -c 'rabbitmqctl add_vhost teste; rabbitmqctl set_permissions -p teste campus ".*" ".*" ".*"'
G2_DSN_TESTE=postgresql://citydb:citydb@localhost:5432/citydb \
G3_AMQP_URL_TESTE='amqp://campus:campus-local@127.0.0.1:5672/teste' pytest -m integracao
```

O teste do publicador precisa de um vhost só dele: no vhost padrão, a fila `campus.demonstracao` do publicador
torna roteáveis as mensagens que o teste espera ver recusadas. Os testes de integração do G2 apagam os objetos
do campus nesse banco; depois, `docker compose down -v` e suba de novo.

## Integração contínua

Um único workflow, [.github/workflows/ci.yml](.github/workflows/ci.yml):

| Job | O que verifica |
|---|---|
| `qualidade` | ruff, mypy dos quatro pacotes, os três OpenAPI e o contrato do G1 regenerado igual ao versionado |
| `testes` | todos os testes, com 3DCityDB e RabbitMQ como serviços, sem nenhum teste pulado e cobertura mínima de 85% |
| `contratos` | detectores de mudança incompatível do G1 (contra a última tag `g1-v*`) e do G4 (contra a base do PR) |
| `docker` | hadolint, `docker compose config`, build, pilha saudável, `tools/verificar_pilha.py`, mocks e serviços sem root |
| `conformidade-gml` | CityGML exportado pelo G1 contra os XSD oficiais da OGC |
| `publicar` | nas tags `g1-v*`, empacota a biblioteca do G1 e anexa o OpenAPI à release |

O histórico de mudanças do contrato do G1 e da organização do repositório está no [CHANGELOG.md](CHANGELOG.md).
