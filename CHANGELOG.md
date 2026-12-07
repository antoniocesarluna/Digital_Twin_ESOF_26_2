# Changelog — Contrato Campus Domain (Grupo 1)

## [Georreferência e campus completo] — 2026-12-07
Schemas inalterados: o contrato continua na versão 1.0.0. Mudam as coordenadas das fixtures.
### Corrigido
- Georreferência do mapa oficial: a âncora única (pixel 700,600; 0,28 m/px; sem rotação) deslocava e girava o
  campus em relação ao satélite. Agora `tools/build_contract.py` faz um ajuste afim sobre cinco pontos de controle
  medidos na imagem Esri World Imagery (`PONTOS_CONTROLE`; escala ~0,35 m/px, rotação ~11°). Precisão estimada: 5 a 15 m.
- Perímetro refinado: exclui o quarteirão dos edifícios externos 117 e 139 (R. Maria Antônia).
### Adicionado
- `examples/valid/modelo-campus-completo.json`: as 53 edificações numeradas do mapa (40 internas e 13 externas),
  7 portarias, 3 outros pontos de interesse (entre eles as quadras 52), 7 vias e 3 áreas verdes (73 objetos), com
  pegadas esquemáticas que respeitam as invariantes. Inventário em `tools/dados_mapa_campus.py`; 08 e 14 constam da
  legenda mas não do desenho, e o 101 não tem legenda nem endereço, por isso ficam de fora.
- `tests/test_georreferencia.py` e `tests/test_campus_completo.py`.
### Removido
- `schemas/xsd/campus-ade.xsd`, que permanecia no repositório desde o primeiro commit (ADR-009) e quebrava o CI.

## [1.0.0] — 2026-11-25 — contrato aprovado
Ajustes pedidos na apresentação de 24/11/2026 e requisitos complementares do professor.
### Removido (incompatível)
- `schemas/xsd/campus-ade.xsd`: JSON Schema passa a ser o único contrato (ADR-009).
- `Metadados` deixa de aceitar campos não previstos.
### Adicionado
- Vocabulários com rótulos, `vocabulario.schema.json` e `index.json`; consumo obrigatório pelo G5 (ADR-010).
- `historico-do-objeto.schema.json` e INV-16 (RF14); `Metadados.alteradoPor` e `DataHora`.
- `evento-de-dominio.schema.json` e INV-17 (nota RF05); `criar_evento()` com chave `campus.<tipo>`.
- `relatorio-de-validacao.schema.json`.
- Exportação GeoJSON (WGS 84) e importação para o contrato (RF10, RF12); CityGML para os quatro tipos.
- Logs estruturados de validações e transformações (RNF11).
- Serviço HTTP, OpenAPI 3.1, mock Prism, Dockerfile e `docker-compose.g1.yml` (RNF07, RNF10).
- `tools/detectar_breaking_change.py`, `tools/validar_gml_ogc.py`, `pyproject.toml`.

## [0.1.0] — 2026-11-24 — versão apresentada
- JSON Schema 2020-12, XSD do perfil (ADE), @context JSON-LD, vocabulários.
- 13 exemplos válidos e 15 inválidos derivados do mapa do Campus Higienópolis.
- Biblioteca campus_domain e pipeline de CI.

## [Integração G5] — 2026-12-05
- `Dockerfile` separado por serviço (G5 web, `Dockerfile.g1`, `Dockerfile.g3`); antes dois Dockerfiles estavam concatenados e o G1 subia como PHP.
- `docker-compose.yml`: portas corrigidas, serviço real do G3, tokens e URLs do web, ordem de dependências.
- `requirements-g3/g4.txt`: `httpx2` → `httpx`; limites mínimos de fastapi/uvicorn relaxados.
- G5 consome G4 (catálogo), G3 (cadastro) e G1 (vocabulários) por proxy PHP; quatro tipos do contrato; dados de exemplo só como reserva.
