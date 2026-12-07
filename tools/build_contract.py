"""Gera o contrato v0.1.0 do Campus Domain (schemas, vocabulários, @context, XSD)
e os exemplos válidos/inválidos derivados do mapa do Campus Higienópolis.
As geometrias são ESQUEMÁTICAS: posições do mapa ilustrativo convertidas para
SIRGAS 2000 / UTM 23S por transformação afim aproximada (sem georreferenciamento)."""
import copy
import json
import pathlib
import sys

from pyproj import Transformer
from shapely.geometry import LineString as _Lin
from shapely.geometry import Point as _Pt
from shapely.geometry import Polygon as _Pol
from shapely.geometry import box as _box

ROOT = pathlib.Path(__file__).resolve().parents[1]
VERSAO = "1.0.0"
BASE = "https://gemeo-campus.example/schemas/" + VERSAO + "/"
CRS = "EPSG:31983"

def dump(rel, obj):
    p = ROOT / rel; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

# ---------------- vocabulários controlados ----------------
VOCAB = {
 "categoriaUso": {
   "ensino": "Edificação destinada predominantemente a aulas de graduação ou pós-graduação.",
   "pesquisa": "Laboratórios e núcleos de pesquisa e inovação.",
   "administrativo": "Serviços administrativos, atendimento e apoio.",
   "cultural": "Centros culturais, históricos, bibliotecas e auditórios.",
   "religioso": "Capela e espaços de culto.",
   "esportivo": "Ginásios e instalações esportivas cobertas.",
   "alimentacao": "Lanchonetes e restaurantes.",
   "educacao-basica": "Edificações do Colégio Presbiteriano Mackenzie.",
   "misto": "Edificação com mais de um uso relevante."},
 "categoriaPontoDeInteresse": {
   "portaria": "Acesso controlado ao campus, identificado por número e endereço.",
   "atendimento": "Balcão de atendimento ao público.",
   "achados-e-perdidos": "Ponto de guarda de objetos encontrados.",
   "alimentacao": "Ponto de venda de alimentos.",
   "auditorio": "Espaço de eventos dentro de uma edificação.",
   "quadra-esportiva": "Quadra descoberta para prática esportiva.",
   "servico": "Outro serviço pontual de apoio."},
 "classeVia": {
   "publica": "Logradouro público que delimita ou dá acesso ao campus.",
   "interna": "Circulação interna de pedestres ou veículos dentro do perímetro."},
 "revestimento": {
   "asfalto": "Revestimento asfáltico.", "concreto": "Piso de concreto.",
   "intertravado": "Blocos intertravados.", "pedra": "Pedra ou paralelepípedo.",
   "nao-informado": "Revestimento ainda não levantado."},
 "coberturaVegetal": {
   "arborea": "Predomínio de árvores.", "gramado": "Predomínio de gramíneas.",
   "jardim": "Canteiros ornamentais.", "misto": "Combinação de coberturas."},
 "situacao": {
   "ativo": "Em uso regular pela universidade.", "planejado": "Aprovado, ainda não construído.",
   "em-obra": "Em construção ou reforma que altera geometria.",
   "desativado": "Fora de uso; mantido para histórico."},
}
# Rótulos de exibição: consumo OBRIGATÓRIO pelo G5 em filtros, legendas e popups (ADR-010)
ROTULOS = {
 "categoriaUso": {"ensino": "Ensino", "pesquisa": "Pesquisa e inovação", "administrativo": "Administrativo",
   "cultural": "Cultural", "religioso": "Religioso", "esportivo": "Esportivo", "alimentacao": "Alimentação",
   "educacao-basica": "Educação básica (Colégio)", "misto": "Uso misto"},
 "categoriaPontoDeInteresse": {"portaria": "Portaria", "atendimento": "Atendimento", "achados-e-perdidos": "Achados e Perdidos",
   "alimentacao": "Alimentação", "auditorio": "Auditório", "quadra-esportiva": "Quadra esportiva", "servico": "Serviço"},
 "classeVia": {"publica": "Via pública", "interna": "Via interna"},
 "revestimento": {"asfalto": "Asfalto", "concreto": "Concreto", "intertravado": "Intertravado", "pedra": "Pedra",
   "nao-informado": "Não informado"},
 "coberturaVegetal": {"arborea": "Arbórea", "gramado": "Gramado", "jardim": "Jardim", "misto": "Mista"},
 "situacao": {"ativo": "Ativo", "planejado": "Planejado", "em-obra": "Em obra", "desativado": "Desativado"},
}
USO_VOCAB = {"categoriaUso": ["Edificacao.categoriaUso"], "categoriaPontoDeInteresse": ["PontoDeInteresse.categoria"],
  "classeVia": ["Via.classe"], "revestimento": ["Via.revestimento"], "coberturaVegetal": ["AreaVerde.cobertura"],
  "situacao": ["Edificacao.situacao"]}
assert all(set(VOCAB[k]) == set(ROTULOS[k]) for k in VOCAB), "todo termo precisa de rótulo"
for k, v in VOCAB.items():
    dump(f"schemas/vocab/{k}.json", {"$schema": BASE + "vocabulario.schema.json", "vocabulario": k, "versao": VERSAO,
         "usadoEm": USO_VOCAB[k],
         "termos": [{"codigo": c, "rotulo": ROTULOS[k][c], "definicao": d} for c, d in v.items()]})
dump("schemas/vocab/index.json", {"versao": VERSAO, "vocabularios": [
     {"nome": k, "arquivo": f"{k}.json", "usadoEm": USO_VOCAB[k], "termos": len(VOCAB[k])} for k in VOCAB]})
VOCAB_SCHEMA = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "vocabulario.schema.json",
  "title": "Vocabulário controlado do Campus Domain (consumo obrigatório pelo G5)", "type": "object",
  "required": ["vocabulario", "versao", "usadoEm", "termos"], "properties": {
    "$schema": {"type": "string"}, "vocabulario": {"type": "string"}, "versao": {"type": "string", "pattern": "^[0-9]+\\.[0-9]+\\.[0-9]+$"},
    "usadoEm": {"type": "array", "items": {"type": "string"}, "minItems": 1},
    "termos": {"type": "array", "minItems": 1, "items": {"type": "object", "required": ["codigo", "rotulo", "definicao"],
      "additionalProperties": False, "properties": {"codigo": {"type": "string", "pattern": "^[a-z0-9-]+$"},
      "rotulo": {"type": "string", "minLength": 2}, "definicao": {"type": "string", "minLength": 10}}}}}}
enum = lambda k: {"enum": list(VOCAB[k])}

# ---------------- JSON Schema 2020-12 ----------------
ring = {"type": "array", "minItems": 4, "items": {"$ref": "#/$defs/Posicao"}}
COMUM = {
 "$schema": "https://json-schema.org/draft/2020-12/schema",
 "$id": BASE + "comum.schema.json",
 "title": "Campus Domain — Value Objects comuns",
 "$defs": {
  "Identificador": {"type": "string", "description": "IRI estável do objeto urbano (RN-01).",
     "pattern": "^urn:upm:campus-hig:(edificacao|pavimento|via|poi|area-verde|campus):[a-z0-9-]+$"},
  "NumeroMapa": {"type": "integer", "minimum": 1, "maximum": 999,
     "description": "Número do objeto no mapa oficial do campus."},
  "Crs": {"const": CRS, "description": "SIRGAS 2000 / UTM 23S (RN-10)."},
  "Posicao": {"type": "array", "prefixItems": [{"type": "number"}, {"type": "number"}],
              "minItems": 2, "maxItems": 3},
  "Ponto": {"type": "object", "required": ["type", "coordinates"], "additionalProperties": False,
     "properties": {"type": {"const": "Point"}, "coordinates": {"$ref": "#/$defs/Posicao"}}},
  "LinhaPoligonal": {"type": "object", "required": ["type", "coordinates"], "additionalProperties": False,
     "properties": {"type": {"const": "LineString"},
        "coordinates": {"type": "array", "minItems": 2, "items": {"$ref": "#/$defs/Posicao"}}}},
  "Poligono": {"type": "object", "required": ["type", "coordinates"], "additionalProperties": False,
     "properties": {"type": {"const": "Polygon"},
        "coordinates": {"type": "array", "minItems": 1, "items": ring}}},
  "Endereco": {"type": "object", "required": ["logradouro", "numero"], "additionalProperties": False,
     "properties": {"logradouro": {"type": "string", "minLength": 3},
        "numero": {"type": "string", "pattern": "^[0-9]+[A-Za-z]?$"},
        "complemento": {"type": "string"},
        "municipio": {"const": "São Paulo"}, "uf": {"const": "SP"}}},
  "Situacao": enum("situacao"),
  "DataHora": {"type": "string", "description": "Data e hora ISO 8601 com fuso.",
     "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]+)?(Z|[+-][0-9]{2}:[0-9]{2})$"},
  "Metadados": {"type": "object", "required": ["versao"], "additionalProperties": False, "properties": {
        "versao": {"type": "integer", "minimum": 1, "description": "Versão do objeto (RF14); incrementa a cada alteração."},
        "atualizadoEm": {"$ref": "#/$defs/DataHora"},
        "alteradoPor": {"type": "string", "description": "Usuário com perfil de gestor que fez a alteração (auditoria)."},
        "fonte": {"type": "string"}}},
 }}
def obj(title, tipo, props, req, extra=None):
    s = {"$schema": "https://json-schema.org/draft/2020-12/schema",
         "$id": BASE + f"{tipo_slug[tipo]}.schema.json", "title": title, "type": "object",
         "required": ["tipo", "id", "crs"] + req, "additionalProperties": False,
         "properties": {"tipo": {"const": tipo}, "id": {"$ref": "comum.schema.json#/$defs/Identificador"},
                        "crs": {"$ref": "comum.schema.json#/$defs/Crs"},
                        "metadados": {"$ref": "comum.schema.json#/$defs/Metadados"}, **props}}
    if extra: s.update(extra)
    return s
tipo_slug = {"Edificacao": "edificacao", "Via": "via", "PontoDeInteresse": "ponto-de-interesse",
             "AreaVerde": "area-verde"}
C = "comum.schema.json#/$defs/"
PAV = {"type": "object", "required": ["id", "numero", "nome", "geometria"], "additionalProperties": False,
       "description": "Entidade interna do agregado Edificação (andar).",
       "properties": {"id": {"$ref": C + "Identificador"}, "numero": {"type": "integer", "minimum": -5, "maximum": 60},
          "nome": {"type": "string"}, "geometria": {"$ref": C + "Poligono"},
          "unidadesOcupantes": {"type": "array", "items": {"type": "string"}}}}
EDF = obj("Edificação", "Edificacao", {
    "numeroMapa": {"$ref": C + "NumeroMapa"}, "nome": {"type": "string", "minLength": 2},
    "homenageado": {"type": "string", "description": "Nome do edifício (ex.: Ed. Paulo Breda Filho)."},
    "localizacao": {"enum": ["interna", "externa"]}, "categoriaUso": enum("categoriaUso"),
    "unidadesOcupantes": {"type": "array", "items": {"type": "string"}},
    "endereco": {"$ref": C + "Endereco"}, "situacao": {"$ref": C + "Situacao"},
    "geometria": {"$ref": C + "Poligono"},
    "pavimentos": {"type": "array", "items": {"$ref": "#/$defs/Pavimento"}}},
    ["numeroMapa", "nome", "localizacao", "categoriaUso", "situacao", "geometria"],
    {"$defs": {"Pavimento": PAV},
     "if": {"properties": {"localizacao": {"const": "externa"}}},
     "then": {"required": ["endereco"]}})
VIA = obj("Via", "Via", {"nome": {"type": "string"}, "classe": enum("classeVia"),
    "revestimento": enum("revestimento"), "geometria": {"$ref": C + "LinhaPoligonal"}},
    ["nome", "classe", "geometria"])
POI = obj("Ponto de Interesse", "PontoDeInteresse", {"nome": {"type": "string"},
    "categoria": enum("categoriaPontoDeInteresse"), "numeroPortaria": {"type": "integer", "minimum": 1},
    "endereco": {"$ref": C + "Endereco"}, "edificacaoRef": {"$ref": C + "Identificador"},
    "geometria": {"$ref": C + "Ponto"}}, ["nome", "categoria", "geometria"],
    {"if": {"required": ["categoria"], "properties": {"categoria": {"const": "portaria"}}},
     "then": {"required": ["numeroPortaria", "endereco"]}})
AV = obj("Área Verde", "AreaVerde", {"nome": {"type": "string"}, "cobertura": enum("coberturaVegetal"),
    "geometria": {"$ref": C + "Poligono"}}, ["nome", "cobertura", "geometria"])
MOD = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "modelo-do-campus.schema.json",
   "title": "Modelo do Campus (instantâneo para validação de consistência espacial)",
   "type": "object", "required": ["versaoContrato", "campus", "objetos"], "additionalProperties": False,
   "properties": {"versaoContrato": {"const": VERSAO},
     "campus": {"type": "object", "required": ["id", "nome", "crs", "perimetro", "areaDeInteresse"],
        "additionalProperties": False, "properties": {"id": {"$ref": C + "Identificador"},
        "nome": {"type": "string"}, "crs": {"$ref": C + "Crs"}, "perimetro": {"$ref": C + "Poligono"},
        "areaDeInteresse": {"type": "array", "prefixItems": [{"type": "number"}] * 4, "minItems": 4, "maxItems": 4,
            "description": "[minX, minY, maxX, maxY] em EPSG:31983 (RN-02)."}}},
     "objetos": {"type": "array", "items": {"oneOf": [{"$ref": "edificacao.schema.json"}, {"$ref": "via.schema.json"},
         {"$ref": "ponto-de-interesse.schema.json"}, {"$ref": "area-verde.schema.json"}]}}}}
EVENTOS = {
 "ObjetoUrbanoCadastrado": {"required": ["tipoObjeto", "versao"], "properties": {
     "tipoObjeto": {"enum": list(tipo_slug)}, "versao": {"const": 1}}},
 "GeometriaAtualizada": {"required": ["versaoAnterior", "versaoNova"], "properties": {
     "versaoAnterior": {"type": "integer", "minimum": 1}, "versaoNova": {"type": "integer", "minimum": 2}}},
 "PavimentoAdicionado": {"required": ["pavimentoId", "numero"], "properties": {
     "pavimentoId": {"$ref": C + "Identificador"}, "numero": {"type": "integer", "minimum": -5, "maximum": 60}}},
 "ObjetoUrbanoDesativado": {"required": ["motivo"], "properties": {"motivo": {"type": "string", "minLength": 5}}},
}
EVT = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "evento-de-dominio.schema.json",
  "title": "Evento de domínio do Campus Domain",
  "description": "Mensagem publicada pelo G3 no broker (tópico campus.<tipo>) e consumida por G2, G4 e G5.",
  "type": "object", "required": ["idEvento", "tipo", "versaoContrato", "ocorridoEm", "origem", "objetoId", "dados"],
  "additionalProperties": False, "properties": {
    "idEvento": {"type": "string", "pattern": "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$"},
    "tipo": {"enum": list(EVENTOS)}, "versaoContrato": {"const": VERSAO}, "ocorridoEm": {"$ref": C + "DataHora"},
    "origem": {"type": "object", "required": ["grupo"], "additionalProperties": False, "properties": {
       "grupo": {"enum": ["G1", "G2", "G3", "G4", "G5"]}, "usuario": {"type": "string"}}},
    "objetoId": {"$ref": C + "Identificador"}, "dados": {"type": "object"}},
  "allOf": [{"if": {"required": ["tipo"], "properties": {"tipo": {"const": t}}},
             "then": {"properties": {"dados": {"type": "object", "additionalProperties": False, **spec}}}} for t, spec in EVENTOS.items()]}
OBJ_REFS = [{"$ref": "edificacao.schema.json"}, {"$ref": "via.schema.json"},
            {"$ref": "ponto-de-interesse.schema.json"}, {"$ref": "area-verde.schema.json"}]
HIST = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "historico-do-objeto.schema.json",
  "title": "Histórico de versões de um objeto urbano (RF14)",
  "description": "Cada versão é um retrato completo do objeto com período de validade; persistido pelo G2.",
  "type": "object", "required": ["objetoId", "versoes"], "additionalProperties": False, "properties": {
    "objetoId": {"$ref": C + "Identificador"},
    "versoes": {"type": "array", "minItems": 1, "items": {"type": "object", "additionalProperties": False,
      "required": ["versao", "validoDe", "alteradoPor", "motivo", "objeto"], "properties": {
        "versao": {"type": "integer", "minimum": 1}, "validoDe": {"$ref": C + "DataHora"},
        "validoAte": {"$ref": C + "DataHora"}, "alteradoPor": {"type": "string", "minLength": 2},
        "motivo": {"type": "string", "minLength": 5}, "objeto": {"oneOf": OBJ_REFS}}}}}}
REL = {"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": BASE + "relatorio-de-validacao.schema.json",
  "title": "Relatório de validação do Campus Domain (RF-06)",
  "description": "Devolvido por validar_documento() e por POST /validacao; o G3 o repassa na própria API.",
  "type": "object", "required": ["valido", "erros"], "additionalProperties": False, "properties": {
    "valido": {"type": "boolean"},
    "erros": {"type": "array", "items": {"type": "object", "required": ["codigo", "regra", "local", "mensagem"],
      "additionalProperties": False, "properties": {
        "codigo": {"type": "string", "pattern": "^G1-[A-Z]{3}-[0-9]{3}$"},
        "regra": {"type": "string", "pattern": "^(INV-[0-9]{2}|SCHEMA)$"},
        "local": {"type": "string", "description": "JSON Pointer do ponto do documento com problema."},
        "mensagem": {"type": "string", "description": "Mensagem em português com os termos do glossário."}}}}}}
for name, s in [("relatorio-de-validacao", REL), ("evento-de-dominio", EVT), ("historico-do-objeto", HIST), ("vocabulario", VOCAB_SCHEMA), ("comum", COMUM), ("edificacao", EDF), ("via", VIA), ("ponto-de-interesse", POI),
                ("area-verde", AV), ("modelo-do-campus", MOD)]:
    dump(f"schemas/json/{name}.schema.json", s)

# ---------------- @context JSON-LD ----------------
CTX = {"@context": {"@version": 1.1,
  "campus": "urn:upm:campus-hig:vocab#", "bldg": "http://www.opengis.net/citygml/building/3.0#",
  "tran": "http://www.opengis.net/citygml/transportation/3.0#",
  "veg": "http://www.opengis.net/citygml/vegetation/3.0#",
  "geo": "http://www.opengis.net/ont/geosparql#", "schema": "https://schema.org/",
  "id": "@id", "tipo": "@type",
  "Edificacao": "campus:Edificacao", "Pavimento": "campus:Pavimento", "Via": "campus:Via",
  "PontoDeInteresse": "campus:PontoDeInteresse", "AreaVerde": "campus:AreaVerde",
  "nome": "schema:name", "numeroMapa": "campus:numeroMapa", "homenageado": "campus:homenageado",
  "localizacao": "campus:localizacao", "categoriaUso": {"@id": "campus:categoriaUso", "@type": "@vocab"},
  "categoria": {"@id": "campus:categoria", "@type": "@vocab"},
  "unidadesOcupantes": {"@id": "campus:unidadeOcupante", "@container": "@set"},
  "pavimentos": {"@id": "campus:possuiPavimento", "@container": "@set"},
  "numero": "campus:numero", "numeroPortaria": "campus:numeroPortaria", "classe": "campus:classeVia", "revestimento": "campus:revestimento",
  "cobertura": "campus:coberturaVegetal", "situacao": "campus:situacao",
  "edificacaoRef": {"@id": "campus:situadoEm", "@type": "@id"},
  "endereco": "schema:address", "logradouro": "schema:streetAddress", "municipio": "schema:addressLocality",
  "uf": "schema:addressRegion", "crs": "campus:crs",
  "geometria": {"@id": "geo:hasGeometry", "@type": "@json"}, "metadados": {"@id": "campus:metadados", "@type": "@json"}}}
dump("schemas/jsonld/context.jsonld", CTX)

# ---------------- exemplos a partir do mapa ----------------
# Georreferenciamento do mapa oficial (2048 x 1456 px).
# Histórico: até 07/12/2026 havia uma âncora única (pixel 700,600; 0,28 m/px; sem rotação), que deslocava e girava
# o campus. O mapa oficial é ilustrativo: as distâncias entre ruas e prédios não estão em escala (no desenho, a
# R. Maria Antônia e a R. Dr. Cesário Mota Jr. chegam à Consolação a 18 m uma da outra; na realidade são 72 m).
# Por isso a georreferência tem três camadas:
#   1. EXTERNOS_MEDIDOS: prédios externos medidos no Google Maps pelo G1 — a pegada sempre contém o ponto medido
#      (centrada nele, ou recuada da rua quando o ponto está na fachada);
#   2. RUAS_MEDIDAS e PERIMETRO_MEDIDO: ruas e quarteirão traçados sobre a imagem Esri World Imagery, guiados
#      pelos prédios medidos (precisão de 5 a 10 m);
#   3. ajuste afim (mínimos quadrados) sobre PONTOS_CONTROLE para posicionar o que só existe no mapa oficial
#      (prédios internos, portarias, áreas verdes); as pegadas são deslocadas o mínimo necessário para caber
#      no quarteirão real sem invadir ruas nem outros prédios.
# Para refinar, corrija ou acrescente coordenadas medidas e rode este script.
EXTERNOS_MEDIDOS = {  # numeroMapa: (longitude, latitude) — Google Maps, 07/12/2026
    40: (-46.64818891474842, -23.54699936538214),    # R. Maria Borba, 40
    44: (-46.64843796018638, -23.546936701692644),   # R. Maria Borba, 44
    358: (-46.65154633862183, -23.545643033279617),  # R. Maria Antônia, 358
    # 745, 733 e 691: os pontos medidos caíram sobre a rua ou do lado esquerdo; o G1 confirmou que os três ficam do lado
    # direito de quem sai do cruzamento com a R. Itambé. Mantida a distância ao longo da rua, a 12 m do eixo (07/12/2026).
    # Medidos: 745 (-46.651356, -23.545399); 733 (-46.651281, -23.545315); 691 (-46.650832, -23.545313).
    745: (-46.65136131, -23.5454908),  # R. Major Sertório, 745
    733: (-46.65129191, -23.54549435),  # R. Major Sertório, 733
    691: (-46.6508446, -23.5455172),  # R. Major Sertório, 691
    117: (-46.65004643648172, -23.547402804838374),  # R. Maria Antônia, 117
    # 139: o ponto medido (-46.650024, -23.547093) caiu do outro lado da rua; o G1 confirmou que o prédio fica
    # ao lado do 117, então ele foi rebatido para o mesmo lado, com o mesmo recuo do 117 (07/12/2026).
    139: (-46.65020124, -23.54727499),   # R. Maria Antônia, 139
}
RUAS_MEDIDAS = {  # eixo das ruas, (longitude, latitude) — traçado do G1 sobre o Google Maps
    "rua-da-consolacao": [(-46.652597, -23.549075), (-46.652368, -23.548996), (-46.649173, -23.547889), (-46.648806, -23.547762)],
    "rua-piaui": [(-46.65355, -23.546949), (-46.652368, -23.548996), (-46.652275, -23.549155)],
    "rua-itambe": [(-46.652203, -23.545387), (-46.65355, -23.546949), (-46.653733, -23.547161)],
    "rua-maria-antonia": [(-46.649173, -23.547889), (-46.652203, -23.545387)],
    "rua-major-sertorio": [(-46.652203, -23.545387), (-46.650374, -23.545433)],
    "rua-cesario-mota-jr": [(-46.649173, -23.547889), (-46.649146, -23.547162), (-46.649135, -23.546771)],
    "rua-maria-borba": [(-46.649146, -23.547162), (-46.648172, -23.54722)],
}
# Quarteirão do campus (alinhamento interno das ruas), sem os lotes dos externos 117 e 139
PERIMETRO_MEDIDO = [(-46.652196, -23.545466), (-46.650201, -23.547113), (-46.650367, -23.547283), (-46.650037, -23.547556), (-46.649871, -23.547385), (-46.649334, -23.547829), (-46.652368, -23.54888), (-46.65348, -23.546955)]
PONTOS_CONTROLE = [  # (pixel do mapa oficial, (longitude, latitude) WGS 84, referência) — base do ajuste afim
    ((1535, 735), EXTERNOS_MEDIDOS[40], "Ed. externo 40 — R. Maria Borba, 40"),
    ((1435, 731), EXTERNOS_MEDIDOS[44], "Ed. externo 44 — R. Maria Borba, 44"),
    ((787.5, 182.5), EXTERNOS_MEDIDOS[358], "Ed. externo 358 — R. Maria Antônia, 358"),
    ((835, 156), EXTERNOS_MEDIDOS[745], "Ed. externo 745 — R. Major Sertório, 745"),
    ((876, 167), EXTERNOS_MEDIDOS[733], "Ed. externo 733 — R. Major Sertório, 733"),
    ((941, 181), EXTERNOS_MEDIDOS[691], "Ed. externo 691 — R. Major Sertório, 691"),
    ((1114, 837), EXTERNOS_MEDIDOS[117], "Ed. externo 117 — R. Maria Antônia, 117"),
    ((1045, 721), EXTERNOS_MEDIDOS[139], "Ed. externo 139 — R. Maria Antônia, 139"),
    ((600, 62), (-46.652203, -23.545387), "cruzamento R. Itambé x R. Maria Antônia x R. Major Sertório"),
    ((120, 445), (-46.65355, -23.546949), "cruzamento R. Itambé x R. Piauí"),
    ((304, 1096), (-46.652368, -23.548996), "cruzamento R. Piauí x R. da Consolação"),
    ((1315, 970), (-46.649173, -23.547889), "cruzamento R. Maria Antônia x R. da Consolação"),
    ((610, 157), (-46.652099, -23.545827), "telhado piramidal do Ed. 01 (CHCM)"),
    ((695, 257), (-46.651806, -23.546092), "telhado piramidal do Ed. 03 (FDIR)"),
    ((435, 848), (-46.652201, -23.548009), "centro das quadras esportivas 52"),
]
t = Transformer.from_crs("EPSG:4326", CRS, always_xy=True)
def _resolver(m, rhs):
    """Eliminação de Gauss com pivotamento parcial; rhs é uma lista de colunas (sem numpy)."""
    n = len(m); a = [linha[:] + [c[i] for c in rhs] for i, linha in enumerate(m)]
    for c in range(n):
        k = max(range(c, n), key=lambda i: abs(a[i][c])); a[c], a[k] = a[k], a[c]
        for i in range(c + 1, n):
            f = a[i][c] / a[c][c]
            if f: a[i] = [x - f * y for x, y in zip(a[i], a[c])]
    sol = [[0.0] * n for _ in rhs]
    for j in range(len(rhs)):
        for i in reversed(range(n)):
            sol[j][i] = (a[i][n + j] - sum(a[i][k] * sol[j][k] for k in range(i + 1, n))) / a[i][i]
    return sol
def _afim(pontos):
    """E = a*x + b*y + c e N = d*x + e*y + f por mínimos quadrados."""
    lin = [(x, y, 1.0) for (x, y), _, _ in pontos]; alvo = [t.transform(*ll) for _, ll, _ in pontos]
    m = [[sum(li[i] * li[j] for li in lin) for j in range(3)] for i in range(3)]
    return _resolver(m, [[sum(li[i] * a[k] for li, a in zip(lin, alvo)) for i in range(3)] for k in (0, 1)])
COEF_E, COEF_N = _afim(PONTOS_CONTROLE)
def _utm(x, y): return COEF_E[0] * x + COEF_E[1] * y + COEF_E[2], COEF_N[0] * x + COEF_N[1] * y + COEF_N[2]
def p(x, y): return [round(v, 2) for v in _utm(x, y)]
_DET = COEF_E[0] * COEF_N[1] - COEF_E[1] * COEF_N[0]
def px(lon, lat):
    """Inverso do ajuste afim: coordenada WGS 84 -> pixel do mapa oficial."""
    e, n = t.transform(lon, lat); e -= COEF_E[2]; n -= COEF_N[2]
    return ((COEF_N[1] * e - COEF_E[1] * n) / _DET, (-COEF_N[0] * e + COEF_E[0] * n) / _DET)
RUAS_PX = {k: [px(*ll) for ll in v] for k, v in RUAS_MEDIDAS.items()}
PERIM_PX = [px(*ll) for ll in PERIMETRO_MEDIDO]
def caixa(x, y, mx, my): return (x - mx, y - my, x + mx, y + my)
E0, N0 = p(700, 600)
def box(x1, y1, x2, y2): return {"type": "Polygon", "coordinates": [[p(x1, y1), p(x2, y1), p(x2, y2), p(x1, y2), p(x1, y1)]]}
def poly(pts): return {"type": "Polygon", "coordinates": [[p(*q) for q in pts] + [p(*pts[0])]]}
def line(pts): return {"type": "LineString", "coordinates": [p(*q) for q in pts]}
def pt(x, y): return {"type": "Point", "coordinates": p(x, y)}
U = "urn:upm:campus-hig:"
meta = {"versao": 1, "fonte": "Mapa Campus Higienópolis 2024 (geometria esquemática)"}

# Encaixe no quarteirão real: as posições do mapa oficial são deslocadas (e, se preciso, reduzidas) o mínimo
# necessário para a caixa ficar dentro do perímetro medido sem invadir ruas nem outras caixas.
_per_px = _Pol(PERIM_PX)
_vias_px = [_Lin(pts) for pts in RUAS_PX.values()]
_FIX: list = []
_ESPIRAL = sorted({(dx, dy) for dx in range(-120, 121, 5) for dy in range(-120, 121, 5)}, key=lambda d: d[0] ** 2 + d[1] ** 2)
def _encaixa(x1, y1, x2, y2, interna=True):
    cx, cy, mx, my = (x1 + x2) / 2, (y1 + y2) / 2, (x2 - x1) / 2, (y2 - y1) / 2
    for f in (1, 0.9, 0.8, 0.7, 0.6):
        for dx, dy in _ESPIRAL:
            b = _box(cx + dx - mx * f, cy + dy - my * f, cx + dx + mx * f, cy + dy + my * f)
            if interna and not _per_px.buffer(-2).covers(b): continue
            if any(b.buffer(2).intersects(o) for o in _FIX): continue
            if any(b.buffer(2).intersects(v) for v in _vias_px): continue
            _FIX.append(b); return tuple(round(v, 1) for v in b.bounds)
    raise SystemExit(f"não coube a caixa ({x1}, {y1}, {x2}, {y2})")
def _na_borda(x, y):
    q = _per_px.exterior.interpolate(_per_px.exterior.project(_Pt(x, y))); return q.x, q.y
B358 = caixa(*px(*EXTERNOS_MEDIDOS[358]), 27.5, 27.5)
B40E = caixa(*px(*EXTERNOS_MEDIDOS[40]), 45, 35)
_FIX += [_box(*B358), _box(*B40E)]
B_AV = _encaixa(500, 180, 580, 260)
B31 = _encaixa(660, 650, 740, 740)
B41 = _encaixa(920, 880, 1010, 970)
B09 = _encaixa(410, 270, 510, 370)
B40 = _encaixa(785, 860, 845, 920)

# Perímetro: quarteirão real do campus (PERIMETRO_MEDIDO), sem os lotes dos externos 117 e 139
PERIM = poly(PERIM_PX)
_cantos = [p(0, 0), p(2048, 0), p(0, 1160), p(2048, 1160)]
ADI = [min(c[0] for c in _cantos), min(c[1] for c in _cantos), max(c[0] for c in _cantos), max(c[1] for c in _cantos)]
CAMPUS = {"id": U + "campus:higienopolis", "nome": "Campus Higienópolis", "crs": CRS,
          "perimetro": PERIM, "areaDeInteresse": ADI}
ed31 = {"tipo": "Edificacao", "id": U + "edificacao:31", "crs": CRS, "numeroMapa": 31,
  "nome": "Faculdade de Computação e Informática (FCI)", "homenageado": "Ed. Paulo Breda Filho",
  "localizacao": "interna", "categoriaUso": "ensino", "unidadesOcupantes": ["FCI"],
  "situacao": "ativo", "geometria": box(*B31), "metadados": meta}
ed41 = {"tipo": "Edificacao", "id": U + "edificacao:41", "crs": CRS, "numeroMapa": 41,
  "nome": "Edifício João Calvino", "homenageado": "Ed. João Calvino", "localizacao": "interna",
  "categoriaUso": "administrativo", "unidadesOcupantes": ["Reitoria e Pró-Reitorias"],
  "endereco": {"logradouro": "Rua da Consolação", "numero": "896", "municipio": "São Paulo", "uf": "SP"},
  "situacao": "ativo", "geometria": box(*B41),
  "pavimentos": [
     {"id": U + "pavimento:41-0", "numero": 0, "nome": "Térreo", "geometria": box(*B41)},
     {"id": U + "pavimento:41-8", "numero": 8, "nome": "8º pavimento", "geometria": box(*B41),
      "unidadesOcupantes": ["Coordenadoria Geral de Pós-Graduação Stricto Sensu (PRPG)"]}],
  "metadados": meta}
ed09 = {"tipo": "Edificacao", "id": U + "edificacao:09", "crs": CRS, "numeroMapa": 9,
  "nome": "Faculdade de Arquitetura e Urbanismo (FAU)", "homenageado": "Ed. Cristiano Stockler das Neves",
  "localizacao": "interna", "categoriaUso": "ensino", "unidadesOcupantes": ["FAU"], "situacao": "ativo",
  "geometria": box(*B09), "metadados": meta}
ed358 = {"tipo": "Edificacao", "id": U + "edificacao:ext-maria-antonia-358", "crs": CRS, "numeroMapa": 358,
  "nome": "Núcleo de Inovação e Tecnologia (NIT) / LPP / Bolsas / UPM Digital", "localizacao": "externa",
  "categoriaUso": "pesquisa", "unidadesOcupantes": ["NIT", "LPP", "Bolsas", "UPM Digital"],
  "endereco": {"logradouro": "Rua Maria Antônia", "numero": "358", "municipio": "São Paulo", "uf": "SP"},
  "situacao": "ativo", "geometria": box(*B358), "metadados": meta}
ed40 = {"tipo": "Edificacao", "id": U + "edificacao:40", "crs": CRS, "numeroMapa": 40,
  "nome": "Universidade Presbiteriana Mackenzie (UPM)", "homenageado": "Ed. Antônio Bandeira Trajano",
  "localizacao": "interna", "categoriaUso": "ensino", "unidadesOcupantes": ["UPM"], "situacao": "ativo",
  "geometria": box(*B40), "metadados": meta}
ed40e = {"tipo": "Edificacao", "id": U + "edificacao:ext-maria-borba-40", "crs": CRS, "numeroMapa": 40,
  "nome": "Pós-Graduação Lato Sensu", "homenageado": "Ed. Rev. Alexander Latimer Blackford", "localizacao": "externa",
  "categoriaUso": "ensino", "unidadesOcupantes": ["Pós-Graduação Lato Sensu"],
  "endereco": {"logradouro": "Rua Maria Borba", "numero": "40", "municipio": "São Paulo", "uf": "SP"},
  "situacao": "ativo", "geometria": box(*B40E), "metadados": meta}
via_cons = {"tipo": "Via", "id": U + "via:rua-da-consolacao", "crs": CRS, "nome": "Rua da Consolação",
  "classe": "publica", "revestimento": "asfalto", "geometria": line(RUAS_PX["rua-da-consolacao"]), "metadados": meta}
via_ita = {"tipo": "Via", "id": U + "via:rua-itambe", "crs": CRS, "nome": "Rua Itambé",
  "classe": "publica", "revestimento": "asfalto", "geometria": line(RUAS_PX["rua-itambe"]), "metadados": meta}
port07 = {"tipo": "PontoDeInteresse", "id": U + "poi:portaria-07", "crs": CRS, "nome": "Portaria 07",
  "categoria": "portaria", "numeroPortaria": 7,
  "endereco": {"logradouro": "Rua da Consolação", "numero": "930", "municipio": "São Paulo", "uf": "SP"},
  "geometria": pt(*_na_borda(913, 991)), "metadados": meta}
port01 = {"tipo": "PontoDeInteresse", "id": U + "poi:portaria-01", "crs": CRS, "nome": "Portaria 01",
  "categoria": "portaria", "numeroPortaria": 1,
  "endereco": {"logradouro": "Rua Itambé", "numero": "185", "municipio": "São Paulo", "uf": "SP"},
  "geometria": pt(*_na_borda(157, 425)), "metadados": meta}
achados = {"tipo": "PontoDeInteresse", "id": U + "poi:achados-e-perdidos", "crs": CRS,
  "nome": "Achados e Perdidos", "categoria": "achados-e-perdidos", "edificacaoRef": U + "edificacao:35",
  "geometria": pt(764, 893), "metadados": meta}
av = {"tipo": "AreaVerde", "id": U + "area-verde:bosque-norte", "crs": CRS, "nome": "Bosque do setor norte",
  "cobertura": "arborea", "geometria": box(*B_AV), "metadados": meta}
VALID = [ed31, ed41, ed09, ed40, ed358, ed40e, via_cons, via_ita, port07, port01, achados, av]
for o in VALID:
    dump(f"examples/valid/{o['id'].split(':', 3)[-1].replace(':', '-')}.json", o)
modelo = {"versaoContrato": VERSAO, "campus": CAMPUS, "objetos": VALID}
dump("examples/valid/modelo-campus-higienopolis.json", modelo)

# ---------------- Campus completo ----------------
# Todas as edificações das legendas do mapa, com pegada esquemática ajustada automaticamente
# para respeitar as invariantes (perímetro, áreas verdes, vias e outras edificações).
sys.path.insert(0, str(ROOT / "tools"))
import dados_mapa_campus as MAPA  # noqa: E402

_ocupado = list(_FIX)
_verdes = [_Pol(pts) for _, _, _, pts in MAPA.AREAS_VERDES]
_DESLOC = sorted({(dx, dy) for dx in range(-36, 37, 6) for dy in range(-36, 37, 6)}, key=lambda d: d[0] ** 2 + d[1] ** 2)
def _dentro(m):
    """Deslocamentos que deixam o ponto medido dentro da pegada ou na calçada em frente (até ~2 m), do menor para o maior."""
    return sorted(((dx, dy) for dx in range(-m - 6, m + 7, 2) for dy in range(-m - 6, m + 7, 2)), key=lambda d: d[0] ** 2 + d[1] ** 2)
_ESCALA = (COEF_E[0] ** 2 + COEF_N[0] ** 2) ** 0.5  # metros por pixel do mapa oficial
_RECUO = 4 / _ESCALA  # prédios medidos: fachada a pelo menos 4 m do eixo da rua
def _pegada(x0, y0, interna, fixo=False, meia_max=(26, 26)):
    for meia, (dx, dy) in ((m, d) for m in range(26, 7, -2) for d in (_dentro(m) if fixo else _DESLOC)):
        mx, my = (min(meia, meia_max[0]), min(meia, meia_max[1])) if fixo else (meia, meia)
        x, y = x0 + dx, y0 + dy
        b = _box(x - mx, y - my, x + mx, y + my)
        if interna and not _per_px.buffer(-1).covers(b): continue
        if not interna and _per_px.intersection(b).area > 0: continue
        if any(b.intersection(o).area > 0 for o in _ocupado + _verdes): continue
        if any(b.buffer(1).intersects(v) for v in _vias_px): continue
        if fixo and any(b.distance(v) < _RECUO for v in _vias_px): continue
        _ocupado.append(b); return [(round(a), round(c)) for a, c in list(b.exterior.coords)[:-1]]
    raise SystemExit(f"não coube uma pegada no ponto ({x}, {y})")
def _gid(n): return f"{n:02d}" if n < 10 else str(n)
completo = []
# Externos medidos primeiro: ocupam o ponto medido antes que as pegadas do mapa sejam encaixadas.
# Prédios medidos vizinhos (733 e 745 ficam a 7 m um do outro) dividem o espaço entre os pontos: a pegada fica
# estreita na direção do vizinho e mantém a profundidade na outra.
_PX_MED = {n: px(*ll) for n, ll in EXTERNOS_MEDIDOS.items()}
def _meia_max(n):
    x, y = _PX_MED[n]; lim = [26.0, 26.0]
    for m, (a, b) in _PX_MED.items():
        if m == n: continue
        dx, dy = abs(x - a), abs(y - b)
        if max(dx, dy) > 60: continue
        eixo = 0 if dx >= dy else 1; lim[eixo] = min(lim[eixo], max(dx, dy) / 2 - 1)
    return tuple(lim)
_PEG_MEDIDAS = {n: _pegada(*_PX_MED[n], False, True, _meia_max(n)) for n, *_ in MAPA.EXTERNAS if n in EXTERNOS_MEDIDOS}
for n, nome, hom, uso, unid, x, y in MAPA.INTERNAS:
    o = {"tipo": "Edificacao", "id": U + f"edificacao:{_gid(n)}", "crs": CRS, "numeroMapa": n, "nome": nome}
    if hom: o["homenageado"] = hom
    o.update(localizacao="interna", categoriaUso=uso)
    if unid: o["unidadesOcupantes"] = unid
    o.update(situacao="ativo", geometria=poly(_pegada(x, y, True)), metadados=meta)
    completo.append(o)
for n, nome, hom, uso, unid, rua, slug, x, y in MAPA.EXTERNAS:
    o = {"tipo": "Edificacao", "id": U + f"edificacao:ext-{slug}-{n}", "crs": CRS, "numeroMapa": n, "nome": nome}
    if hom: o["homenageado"] = hom
    o.update(localizacao="externa", categoriaUso=uso, unidadesOcupantes=unid,
             endereco={"logradouro": rua, "numero": str(n), "municipio": "São Paulo", "uf": "SP"},
             situacao="ativo", geometria=poly(_PEG_MEDIDAS[n] if n in _PEG_MEDIDAS else _pegada(x, y, False)), metadados=meta)
    completo.append(o)
for n, rua, num, x, y in MAPA.PORTARIAS:
    q = _per_px.exterior.interpolate(_per_px.exterior.project(_Pt(x, y)))
    completo.append({"tipo": "PontoDeInteresse", "id": U + f"poi:portaria-{n:02d}", "crs": CRS, "nome": f"Portaria {n:02d}",
                     "categoria": "portaria", "numeroPortaria": n,
                     "endereco": {"logradouro": rua, "numero": num, "municipio": "São Paulo", "uf": "SP"},
                     "geometria": pt(q.x, q.y), "metadados": meta})
for slug, nome, cat, ref, x, y in MAPA.PONTOS:
    o = {"tipo": "PontoDeInteresse", "id": U + f"poi:{slug}", "crs": CRS, "nome": nome, "categoria": cat}
    if ref: o["edificacaoRef"] = U + f"edificacao:{ref}"
    o.update(geometria=pt(x, y), metadados=meta); completo.append(o)
for slug, nome, pts in MAPA.VIAS:
    completo.append({"tipo": "Via", "id": U + f"via:{slug}", "crs": CRS, "nome": nome, "classe": "publica",
                     "revestimento": "asfalto", "geometria": line(RUAS_PX.get(slug, pts)), "metadados": meta})
for slug, nome, cob, pts in MAPA.AREAS_VERDES:
    completo.append({"tipo": "AreaVerde", "id": U + f"area-verde:{slug}", "crs": CRS, "nome": nome, "cobertura": cob,
                     "geometria": poly(pts), "metadados": meta})
_todos = sorted(VALID + completo, key=lambda o: o["id"])
dump("examples/valid/modelo-campus-completo.json", {"versaoContrato": VERSAO, "campus": CAMPUS, "objetos": _todos})

def hist_41():
    v1 = copy.deepcopy(ed41); v1["metadados"] = {"versao": 1, "atualizadoEm": "2024-03-01T09:00:00-03:00",
        "alteradoPor": "gestor.suinf", "fonte": meta["fonte"]}
    v1["pavimentos"][1].pop("unidadesOcupantes")
    v2 = copy.deepcopy(ed41); v2["metadados"] = {"versao": 2, "atualizadoEm": "2026-11-25T10:00:00-03:00",
        "alteradoPor": "gestor.suinf", "fonte": meta["fonte"]}
    return {"objetoId": ed41["id"], "versoes": [
      {"versao": 1, "validoDe": "2024-03-01T09:00:00-03:00", "validoAte": "2026-11-25T10:00:00-03:00",
       "alteradoPor": "gestor.suinf", "motivo": "Carga inicial a partir do mapa do campus 2024", "objeto": v1},
      {"versao": 2, "validoDe": "2026-11-25T10:00:00-03:00", "alteradoPor": "gestor.suinf",
       "motivo": "Registro da Coordenadoria Geral de Pós-Graduação no 8º pavimento", "objeto": v2}]}
dump("examples/valid/historico-edificacao-41.json", hist_41())
EV = lambda n, t, oid, dados, quando: {"idEvento": f"0b6f1c2e-6d1a-4c47-9b1e-0000000000{n:02d}", "tipo": t,
    "versaoContrato": VERSAO, "ocorridoEm": quando, "origem": {"grupo": "G3", "usuario": "gestor.suinf"},
    "objetoId": oid, "dados": dados}
dump("examples/valid/evento-objeto-cadastrado-31.json", EV(1, "ObjetoUrbanoCadastrado", ed31["id"],
     {"tipoObjeto": "Edificacao", "versao": 1}, "2026-11-25T10:05:00-03:00"))
dump("examples/valid/evento-pavimento-adicionado-41.json", EV(2, "PavimentoAdicionado", ed41["id"],
     {"pavimentoId": U + "pavimento:41-8", "numero": 8}, "2026-11-25T10:06:00-03:00"))
dump("examples/valid/evento-geometria-atualizada-bosque.json", EV(3, "GeometriaAtualizada", av["id"],
     {"versaoAnterior": 1, "versaoNova": 2}, "2026-11-25T10:07:00-03:00"))

# Inválidos: cada um viola exatamente uma regra (código esperado em _esperado)
def inv(nome, base, mut, codigo, regra, colecao=False):
    o = copy.deepcopy(base); mut(o)
    doc = {"versaoContrato": VERSAO, "campus": CAMPUS, "objetos": VALID + [o]} if colecao else o
    doc_out = {"_esperado": {"codigo": codigo, "regra": regra}, "documento": doc}
    dump(f"examples/invalid/{nome}.json", doc_out)
def s(k, v): return lambda o: o.__setitem__(k, v)
inv("inv-02-fora-area-de-interesse", ed358, lambda o: (o.update(id=U+"edificacao:ext-teste-999", numeroMapa=999,
    endereco={"logradouro": "Rua de Teste", "numero": "999"}),
    o.__setitem__("geometria", box(3000, 3000, 3100, 3100))), "G1-ESP-002", "INV-02", True)
inv("inv-03-poligono-autointersecao", ed31, s("geometria", poly([(B31[0], B31[1]), (B31[2], B31[3]), (B31[2], B31[1]), (B31[0], B31[3])])),
    "G1-GEO-003", "INV-03")
inv("inv-03b-anel-nao-fechado", ed31, lambda o: o["geometria"]["coordinates"][0].pop(), "G1-GEO-003", "INV-03")
inv("inv-04-pavimento-fora-da-edificacao", ed41, lambda o: o["pavimentos"][1].__setitem__("geometria",
    box(B41[0] + 80, B41[1], B41[2] + 80, B41[3])), "G1-AGR-004", "INV-04")
inv("inv-05-numero-pavimento-duplicado", ed41, lambda o: o["pavimentos"][0].__setitem__("numero", 8),
    "G1-AGR-005", "INV-05")
inv("inv-06-via-atravessa-edificacao", via_cons, lambda o: o.update(id=U+"via:passagem-teste", nome="Passagem de teste",
    classe="interna", geometria=line([(B41[0] - 3, (B41[1] + B41[3]) / 2), (B41[2] + 3, (B41[1] + B41[3]) / 2)])), "G1-ESP-006", "INV-06", True)
inv("inv-07-poi-sem-categoria", achados, lambda o: o.pop("categoria"), "G1-SCH-001", "INV-07")
inv("inv-08-area-verde-sobre-edificacao", av, lambda o: o.update(id=U+"area-verde:jardim-teste",
    geometria=box(B31[0] + 20, B31[1] + 20, B31[2] - 20, B31[3] - 20)), "G1-ESP-008", "INV-08", True)
inv("inv-09-categoria-fora-do-vocabulario", ed31, s("categoriaUso", "laboratorio"), "G1-SCH-001", "INV-09")
inv("inv-10-crs-diferente", ed31, s("crs", "EPSG:4326"), "G1-SCH-001", "INV-10")
inv("inv-11-numero-mapa-duplicado", ed09, lambda o: o.update(id=U+"edificacao:09-bis"), "G1-ESP-011", "INV-11", True)
inv("inv-12-interna-fora-do-perimetro", ed358, lambda o: (o.update(id=U+"edificacao:900", numeroMapa=900,
    localizacao="interna")), "G1-ESP-012", "INV-12", True)
inv("inv-13-portaria-fora-do-perimetro", port07, lambda o: o.update(id=U+"poi:portaria-99", numeroPortaria=99,
    geometria=pt(_na_borda(913, 991)[0], _na_borda(913, 991)[1] + 60)), "G1-ESP-013", "INV-13", True)
inv("inv-15-externa-numero-difere-do-endereco", ed358, s("numeroMapa", 359), "G1-AGR-015", "INV-15")
h = hist_41(); h["versoes"][1]["versao"] = 3
dump("examples/invalid/inv-16-historico-com-lacuna-de-versao.json",
     {"_esperado": {"codigo": "G1-HIS-016", "regra": "INV-16"}, "documento": h})
dump("examples/invalid/inv-17-evento-salta-versao.json", {"_esperado": {"codigo": "G1-EVT-017", "regra": "INV-17"},
     "documento": EV(4, "GeometriaAtualizada", av["id"], {"versaoAnterior": 1, "versaoNova": 3}, "2026-11-25T10:08:00-03:00")})
inv("inv-14-externa-sem-endereco", ed358, lambda o: o.pop("endereco"), "G1-SCH-001", "INV-14")
print("contrato", VERSAO, "gerado; origem UTM", round(E0, 1), round(N0, 1))
