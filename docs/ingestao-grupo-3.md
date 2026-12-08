# Ingestão de Objetos do Campus — Grupo 3

O [OpenAPI v0.2.0](../openapi/ingestao.openapi.yaml) descreve o cadastro e a atualização dos quatro tipos de objeto do campus. O mock e a API local usam o mesmo contrato.

| Tipo | Geometria em WGS 84 | Campos além de `tipo` e `nome` |
| --- | --- | --- |
| `Edificacao` | `Polygon` | `numeroMapa`, `localizacao`, `categoriaUso`, `situacao` |
| `PontoDeInteresse` | `Point` | `categoria` |
| `Via` | `LineString` | `classe`, com `revestimento` opcional |
| `AreaVerde` | `Polygon` | `cobertura` |

## Fluxo de submissão

1. O Leaflet envia uma `Feature` GeoJSON em WGS 84 com longitude e latitude e os atributos do G1. No cadastro, o G3 gera o IRI. Na atualização, o cliente informa o IRI, a versão esperada e a proposta completa. Omitir um atributo opcional da proposta remove esse atributo do objeto.
2. O G3 converte a geometria para EPSG:31983, valida com o G1 e registra a submissão válida como `PENDENTE`. Uma chave de idempotência por autor evita criar submissões duplicadas em reenvios.
3. O revisor consulta a proposta e usa a `ETag` retornada em `If-Match` ao aprovar ou rejeitar. A revisão da submissão e a versão do objeto são independentes. `412` é uma revisão da submissão desatualizada. `409` na aprovação pode indicar versão do objeto desatualizada, referência que deixou de existir ou submissão já encerrada.
4. A aprovação confirma a escrita com o IRI e a nova versão. A API grava objeto, histórico e, quando aplicável, o evento pendente. Se o CityDB estiver indisponível, a aprovação responde `503` e a proposta continua pendente com a mesma ETag.

## Executar a API local

Na raiz do repositório, com Python 3.11 ou superior, instale as dependências e inicie o serviço. Os tokens abaixo são exemplos para uso local.

```bash
python3 -m venv .ingestao/venv
source .ingestao/venv/bin/activate
python -m pip install -r requirements.txt
export INGESTAO_TOKENS='{"token-autor":{"usuario":"autor.demo","perfil":"autor"},"token-revisor":{"usuario":"revisor.demo","perfil":"revisor"}}'
export INGESTAO_ORIGENS='http://localhost:5173'
python -m uvicorn campus_ingestao.api:criar_app --factory --host 127.0.0.1 --port 8003
```

Abra `http://localhost:8003/docs` para usar o contrato com a API. Nos exemplos de requisição abaixo, use a porta `8003`, o token do autor no envio e o do revisor na decisão. Use o `Location` e a `ETag` devolvidos pela API. A porta `4011` e o cabeçalho `Prefer` são do mock.

A API carrega a fixture do G1 na criação do banco SQLite. Use `INGESTAO_DB` para escolher o arquivo, cujo padrão é `.ingestao/campus.sqlite3`. As submissões, as versões e os eventos pendentes persistem entre reinicializações. Use `INGESTAO_ORIGENS` com uma lista de origens separada por vírgulas para conectar o Leaflet local. Sem `INGESTAO_TOKENS` configurado, as rotas de ingestão recusam acesso. Com `G2_DSN` definido, a API carrega as versões ausentes no 3DCityDB ao iniciar e grava a aprovação no CityDB antes de confirmar a transação local do SQLite. Uma falha do SQLite após a confirmação do CityDB exige reconciliação entre os bancos. A configuração de identidade compartilhada segue em discussão.

Para executar os testes do G3:

```bash
python -m pytest -q tests/ingestao
```

## Executar o mock local

Na raiz do repositório, com Docker Compose:

```bash
docker compose up -d g3-mock
```

Também é possível rodar o Prism 5 via Node.js.

```bash
npx @stoplight/prism-cli@5 mock -h 127.0.0.1 -p 4011 openapi/ingestao.openapi.yaml
```

O mock escuta em `http://localhost:4011`. Cada chamada seleciona uma resposta do OpenAPI. Para exercitar a integração, o Prism aceita um token de exemplo. A validação semântica do G1, os perfis dos usuários, a persistência e as transições de estado pertencem à implementação da API.

### Enviar uma atualização

```bash
curl -i http://localhost:4011/v1/submissoes \
  -H 'Authorization: Bearer demo' \
  -H 'Content-Type: application/json' \
  -H 'Idempotency-Key: atualiza-poi-1' \
  --data '{
    "operacao": "ATUALIZACAO",
    "objetoId": "urn:upm:campus-hig:poi:achados-e-perdidos",
    "versaoEsperada": 1,
    "feature": {
      "type": "Feature",
      "geometry": {"type": "Point", "coordinates": [-46.65172371, -23.54774259]},
      "properties": {
        "tipo": "PontoDeInteresse",
        "nome": "Achados e Perdidos",
        "categoria": "achados-e-perdidos"
      }
    }
  }'
```

O exemplo retorna `201` com a submissão pendente. O OpenAPI inclui exemplos para os quatro tipos. Para cadastro de Via ou Área Verde, use o corpo correspondente e o cabeçalho `Prefer: code=201, example=cadastroViaPendente` ou `Prefer: code=201, example=cadastroAreaVerdePendente`.

### Simular conflito de versão na aprovação

```bash
curl -i -X POST \
  http://localhost:4011/v1/submissoes/5523998e-d9eb-4afd-9422-f863c2abfc96/aprovar \
  -H 'Authorization: Bearer demo' \
  -H 'If-Match: "1"' \
  -H 'Prefer: code=409, example=versaoObjeto'
```

O exemplo `409` indica que a versão esperada era 1 e a versão atual é 2. O mesmo `POST` sem `Prefer` mostra a aprovação bem-sucedida. Para os cenários abaixo, envie `Authorization: Bearer demo` e, quando houver corpo JSON, `Content-Type: application/json`.

| Cenário | Requisição |
| --- | --- |
| Listar submissões para revisão | `GET /v1/submissoes?estado=PENDENTE` |
| Inspecionar a proposta e o resultado | `GET /v1/submissoes/{id}`, com `Prefer: example=aprovada` para ver o resultado |
| Exibir os erros de validação ao enviar | No corpo de atualização, trocar a categoria por `categoria-desconhecida` e enviar `Prefer: code=422, example=categoriaInvalida` |
| Mostrar rejeição com justificativa | `POST /v1/submissoes/{id}/rejeitar` com `If-Match: "1"` e o JSON `{"justificativa":"Ajustar o ponto no mapa antes de reenviar."}` |
| Distinguir revisão da submissão e versão do objeto | Na aprovação, usar `Prefer: code=412` para receber `REVISAO_DESATUALIZADA` |

O mock seleciona exemplos de corpo por meio do cabeçalho `Prefer`. Para simular uma decisão, use a consulta pendente, cuja `ETag` é `"1"`. Ao selecionar um estado final no `GET`, o corpo muda e o Prism mantém a `ETag` de exemplo do endpoint. Para testar a atualização da `ETag`, use a resposta `200` de aprovação ou rejeição. [Guia de mock do Prism](https://github.com/stoplightio/prism/blob/main/docs/guides/01-mocking.md)

## Converter KML ou DXF

`POST /v1/arquivos/converter` recebe `formato` (`KML` ou `DXF`) e `conteudoBase64` para um arquivo de até 1 MiB. Para DXF, informe também `crsOrigem`, como `EPSG:31983`. A resposta é uma `Feature` GeoJSON em WGS 84. Preencha os atributos de domínio em `properties` e envie a Feature para `/v1/submissoes` quando estiver pronta.

```bash
python -c 'import base64, json, pathlib, sys; print(json.dumps({"formato":"KML","conteudoBase64":base64.b64encode(pathlib.Path(sys.argv[1]).read_bytes()).decode("ascii")}))' mapa.kml |
  curl -fsS http://localhost:8003/v1/arquivos/converter \
    -H 'Authorization: Bearer token-autor' -H 'Content-Type: application/json' --data-binary @-
```

A conversão está disponível em chamadas autenticadas diretas à API do G3. O formulário e o proxy do G5 ainda usam o envio de GeoJSON já preparado. A rota aceita um ponto, uma linha ou um polígono por arquivo. Em DXF, são aceitos `POINT`, `LINE` e polilinhas 2D de segmentos retos. Polilinhas fechadas resultam em polígonos. Arquivos com várias geometrias e entidades curvas exigem tratamento prévio.

## Publicar eventos no RabbitMQ

```bash
docker compose --profile eventos up -d --build g3-publicador
```

O perfil usa a fila local `campus.demonstracao`. Para usar outro broker, execute `python -m campus_ingestao.publicador` com `INGESTAO_AMQP_URL` e o mesmo `INGESTAO_DB` da API. O publicador usa o exchange tópico durável `campus`, as chaves `campus.<tipo>` e o `idEvento` como `message_id`. Use o binding `campus.*` ou cubra todos os tipos, pois a falta de rota para o primeiro evento bloqueia os seguintes. `INGESTAO_AMQP_FILA` é opcional e permite provisionar essa fila no arranque.

O publicador remove o evento do SQLite só após a confirmação do broker. Sem rota ou com o broker indisponível, o evento fica pendente e será tentado novamente. O consumidor deve deduplicar por `idEvento`, pois uma falha entre a confirmação e a remoção pode causar reentrega. Para testar com um RabbitMQ descartável, defina `G3_AMQP_URL_TESTE` e rode `python -m pytest -q tests/ingestao/test_publicador.py`.

## Interfaces de integração

- A ingestão usa `campus_domain.de_geojson()` e preserva o código, a invariante e o caminho nos erros do domínio. A aprovação revalida o contexto espacial e registra o [histórico canônico](../schemas/json/historico-do-objeto.schema.json).
- A integração de persistência tem como base o contêiner do [PR #1](https://github.com/antoniocesarluna/Digital_Twin_ESOF_26_2/pull/1), com 3DCityDB v5 e SRID 31983. A aprovação grava no G2 por `campus_armazenamento.gravar()`. As permissões para eventos estão pendentes de definição.
- A ingestão publica `ObjetoUrbanoCadastrado` e `GeometriaAtualizada` conforme o [schema de eventos](../schemas/json/evento-de-dominio.schema.json). A leitura do catálogo continua pelo CityDB. O consumo dos eventos no G4 e a notificação de mudanças apenas textuais requerem acordo entre os grupos.
- O cliente Leaflet pode usar `Location` para acompanhar a submissão criada e `ETag` no envio de uma decisão. O mock fornece exemplos de estados e erros do contrato.

As operações aceitam objetos individuais.
