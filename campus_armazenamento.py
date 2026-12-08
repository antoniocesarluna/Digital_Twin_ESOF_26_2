"""Spatial Storage (G2): objetos do G1 no 3DCityDB v5 (SRID 31983).

Cada versão de um objeto é uma feição em `citydb.feature` (classe CityGML do tipo,
`identifier` = IRI, `valid_from`/`valid_to`, `termination_date` quando encerrada),
com a geometria em `citydb.geometry_data` e duas propriedades: `name` e
`registroG2`, que guarda o registro do histórico do G1 (com o objeto) em JSON.

O G3 grava com `gravar()` dentro da sua transação; o G4 lê com `buscar()`,
`historico()` e `versao()`. Configuração: G2_DSN.
"""

import json
import os
import time

import psycopg

CLASSES = {"Edificacao": "Building", "Via": "Road", "PontoDeInteresse": "GenericOccupiedSpace", "AreaVerde": "PlantCover"}
CODESPACE = "urn:upm:campus-hig"
REGISTRO = "registroG2"
# geometria do G1 -> (propriedade LoD 0, estrutura que o citydb-tool usa para exportar o GML)
GEOMETRIAS = {
    "Point": ("lod0Point", {"type": 1}),
    "LineString": ("lod0MultiCurve", {"type": 4, "children": [{"type": 3, "geometryIndex": 0}]}),
    "Polygon": ("lod0MultiSurface", {"type": 8, "children": [{"type": 5, "geometryIndex": 0}]}),
}


def dsn():
    return os.getenv("G2_DSN")


def conectar(endereco=None, tentativas=1):
    for tentativa in range(tentativas):
        try:
            return psycopg.connect(endereco or dsn(), connect_timeout=5, options="-c statement_timeout=5000")
        except psycopg.OperationalError:
            if tentativa == tentativas - 1:
                raise
            time.sleep(2)


def _propriedade(cur, feature_id, nome, **valores):
    colunas = ", ".join(valores)
    cur.execute(
        f"INSERT INTO citydb.property (feature_id, namespace_id, name, datatype_id, {colunas}) VALUES (%s,"
        " (SELECT id FROM citydb.namespace WHERE alias = 'core'), %s, (SELECT id FROM citydb.datatype WHERE typename = %s),"
        f" {', '.join(['%s'] * len(valores))})",
        [feature_id, nome, {"name": "Code", REGISTRO: "String"}.get(nome, "GeometryProperty"), *valores.values()],
    )


def gravar(conexao, registro):
    """Grava uma versão e encerra a anterior. Não faz nada se a versão já existe."""
    objeto = registro["objeto"]
    registro = {k: v for k, v in registro.items() if k != "validoAte"}
    with conexao.cursor() as cur:
        cur.execute(
            "SELECT f.id, (p.val_content::jsonb ->> 'versao')::int FROM citydb.feature f"
            " JOIN citydb.property p ON p.feature_id = f.id AND p.name = %s"
            " WHERE f.identifier = %s AND f.identifier_codespace = %s ORDER BY 2 DESC FOR UPDATE OF f",
            [REGISTRO, objeto["id"], CODESPACE],
        )
        versoes = cur.fetchall()
        if any(v == registro["versao"] for _, v in versoes):
            return False
        if versoes:
            anterior = versoes[0][0]
            cur.execute("UPDATE citydb.feature SET termination_date = now(), valid_to = %s WHERE id = %s",
                        [registro["validoDe"], anterior])
            cur.execute("UPDATE citydb.property SET val_content = jsonb_set(val_content::jsonb, '{validoAte}', to_jsonb(%s::text))::text"
                        " WHERE feature_id = %s AND name = %s", [registro["validoDe"], anterior, REGISTRO])
        geometria = json.dumps(objeto["geometria"])
        cur.execute(
            "WITH g AS (SELECT ST_Force3D(ST_SetSRID(ST_GeomFromGeoJSON(%s), 31983)) AS g)"
            " INSERT INTO citydb.feature (objectclass_id, objectid, identifier, identifier_codespace, envelope, creation_date,"
            " last_modification_date, updating_person, reason_for_update, valid_from)"
            " SELECT (SELECT id FROM citydb.objectclass WHERE classname = %s), %s, %s, %s,"
            " ST_Force3D(ST_MakeEnvelope(ST_XMin(g), ST_YMin(g), ST_XMax(g), ST_YMax(g), 31983)), now(), %s, %s, %s, %s"
            " FROM g RETURNING id",
            [geometria, CLASSES[objeto["tipo"]], objeto["id"].split(":", 3)[-1].replace(":", "-").upper(), objeto["id"],
             CODESPACE, registro["validoDe"], registro["alteradoPor"], registro["motivo"], registro["validoDe"]],
        )
        (feature_id,) = cur.fetchone()
        propriedade, estrutura = GEOMETRIAS[objeto["geometria"]["type"]]
        cur.execute(
            "INSERT INTO citydb.geometry_data (geometry, geometry_properties, feature_id) SELECT ST_Force3D(CASE"
            " WHEN %s = 'Point' THEN g ELSE ST_Multi(g) END), %s, %s FROM (SELECT ST_SetSRID(ST_GeomFromGeoJSON(%s), 31983) g) s"
            " RETURNING id",
            [objeto["geometria"]["type"], json.dumps(estrutura), feature_id, geometria],
        )
        (geometria_id,) = cur.fetchone()
        _propriedade(cur, feature_id, propriedade, val_lod="0", val_geometry_id=geometria_id)
        if objeto.get("nome"):
            _propriedade(cur, feature_id, "name", val_string=objeto["nome"])
        _propriedade(cur, feature_id, REGISTRO, val_content=json.dumps(registro, ensure_ascii=False),
                     val_content_mime_type="application/json")
    return True


_CORRENTES = (
    "SELECT p.val_content::jsonb -> 'objeto' FROM citydb.feature f"
    " JOIN citydb.property p ON p.feature_id = f.id AND p.name = %s"
    " JOIN citydb.geometry_data g ON g.feature_id = f.id"
    " WHERE f.termination_date IS NULL AND f.identifier_codespace = %s"
)


def buscar(conexao, tipo=None, atributos=(), bbox=None, centro=None, raio=None, objeto_id=None):
    """Retratos correntes, em ordem de IRI. Tipo, atributos e predicados espaciais rodam no banco."""
    sql, params = _CORRENTES, [REGISTRO, CODESPACE]
    if objeto_id is not None:
        sql += " AND f.identifier = %s"
        params.append(objeto_id)
    if tipo is not None:
        sql += " AND p.val_content::jsonb -> 'objeto' ->> 'tipo' = %s"
        params.append(tipo)
    for nome, valor in atributos:
        sql += " AND p.val_content::jsonb -> 'objeto' -> %s = %s::jsonb"
        params += [nome, json.dumps(valor)]
    if bbox is not None:
        sql += " AND ST_Intersects(ST_Transform(ST_Force2D(g.geometry), 4326), ST_MakeEnvelope(%s, %s, %s, %s, 4326))"
        params += list(bbox)
    if centro is not None and raio is not None:
        sql += " AND ST_DWithin(g.geometry, ST_Transform(ST_SetSRID(ST_MakePoint(%s, %s), 4326), 31983), %s)"
        params += [*centro, raio + 1e-6]
    with conexao.cursor() as cur:
        cur.execute(sql + ' ORDER BY f.identifier COLLATE "C"', params)
        return [linha[0] for linha in cur.fetchall()]


def historico(conexao, objeto_id):
    """Registros do histórico em ordem decrescente de versão."""
    with conexao.cursor() as cur:
        cur.execute(
            "SELECT p.val_content::jsonb FROM citydb.feature f JOIN citydb.property p ON p.feature_id = f.id AND p.name = %s"
            " WHERE f.identifier = %s AND f.identifier_codespace = %s ORDER BY (p.val_content::jsonb ->> 'versao')::int DESC",
            [REGISTRO, objeto_id, CODESPACE],
        )
        return [linha[0] for linha in cur.fetchall()]


def carregar(historicos):
    """Carga inicial idempotente: grava, em ordem, as versões que ainda não estão no G2."""
    with conectar(tentativas=60) as conexao:
        for h in historicos:
            for registro in sorted(h["versoes"], key=lambda v: v["versao"]):
                gravar(conexao, registro)
