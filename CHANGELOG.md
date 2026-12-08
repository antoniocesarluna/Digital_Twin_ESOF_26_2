# Changelog — Contrato Campus Domain (Grupo 1)

## [Organização do repositório] — 2026-12-08
Sem mudança de contrato nem de comportamento das APIs. Estrutura por finalidade, não por grupo.
### Alterado
- Um `Dockerfile` com dois alvos: `servicos` (Python: G1, G3, publicador e G4, numa só imagem) e `web` (G5).
  Imagens sem root, venv em etapa separada e healthchecks; o G4 deixa de instalar pacotes ao subir.
  `Dockerfile.g1` e `Dockerfile.g3` removidos.
- `docker-compose.yml`: healthchecks em G1, G3 e G4 e dependências por estado `healthy`; as montagens de
  desenvolvimento do G5 vão para o `docker-compose.override.yml`.
- Dependências em `requirements.txt` (execução) e `requirements-dev.txt` (testes e ferramentas);
  `requirements-g3.txt` e `requirements-g4.txt` removidos.
- Testes numa pasta só: `tests/dominio`, `tests/armazenamento`, `tests/ingestao` e `tests/catalogo`, com
  helpers em `tests/comum.py` e o marcador `integracao` para testes com 3DCityDB ou RabbitMQ.
- `campus_armazenamento.py` passa a ser o pacote `campus_armazenamento/`.
- CI único (`.github/workflows/ci.yml`) no lugar de `g1-ci` a `g4-ci`, com hadolint,
  verificação de ponta a ponta da pilha (`tools/verificar_pilha.py`) e os testes de integração sem pulos.
- README da raiz vira índice; conteúdo do G1 e do G5 em `docs/campus-domain-grupo-1.md` e
  `docs/visualizacao-grupo-5.md`.
### Corrigido
- `tools/validar_gml_ogc.py`: importa o módulo core do CityGML 3.0 (onde está `CityModel`) e baixa os XSD
  da OGC pelo Python, já que o libxml2 não acessa https.
- Mocks Prism de G1, G3 e G4 sem multiprocessamento, que não respondia em contêiner.
### Removido
- `src/data.php`, dados de exemplo antigos que nenhum arquivo usava.

## [Ruas e prédios no lugar real] — 2026-12-07
Schemas inalterados: o contrato continua na versão 1.0.0. Mudam as coordenadas das fixtures.
### Corrigido
- Ruas traçadas pelo G1 sobre o Google Maps (`RUAS_MEDIDAS`): Consolação, Piauí, Itambé, Maria Antônia,
  Major Sertório, Dr. Cesário Mota Jr. e Maria Borba. O mapa oficial não está em escala, então as ruas deixam
  de ser derivadas do desenho. Maria Antônia e Cesário Mota chegam juntas à Consolação.
- Perímetro do campus = quarteirão real entre Itambé, Maria Antônia, Consolação e Piauí, recuado das calçadas
  e sem os lotes dos externos 117 e 139 (`PERIMETRO_MEDIDO`, cerca de 8 ha).
- Prédios externos medidos pelo G1 (`EXTERNOS_MEDIDOS`): 40 e 44 (R. Maria Borba), 117, 139 e 358
  (R. Maria Antônia), 691, 733 e 745 (R. Major Sertório). A pegada contém o ponto medido ou fica a até 3 m dele.
  O 139 foi colocado ao lado do 117, e o 691, o 733 e o 745 do lado direito de quem sai do cruzamento com a
  Itambé, conforme conferência do G1; as coordenadas originais ficam registradas no gerador.
- Prédios internos, portarias e áreas verdes seguem o ajuste afim do mapa oficial sobre esses pontos e são
  encaixados no quarteirão real sem invadir ruas nem outros prédios.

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
