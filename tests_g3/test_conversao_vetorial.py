from io import BytesIO, StringIO

import ezdxf
import pytest

from campus_ingestao.conversao import converter_vetorial


def _kml(conteudo):
    return f'<kml xmlns="http://www.opengis.net/kml/2.2"><Document>{conteudo}</Document></kml>'.encode()


def _placemark(geometria):
    return f"<Placemark>{geometria}</Placemark>"


def _dxf(adicionar_entidades, binario=False):
    documento = ezdxf.new()
    adicionar_entidades(documento.modelspace())
    if binario:
        saida = BytesIO()
        documento.write(saida, fmt="bin")
        return saida.getvalue()
    saida = StringIO()
    documento.write(saida)
    return saida.getvalue().encode(documento.output_encoding)


@pytest.mark.parametrize(
    ("geometria", "esperado"),
    [
        ('<Point><coordinates>-46.65,-23.55,20</coordinates></Point>',
         {"type": "Point", "coordinates": [-46.65, -23.55]}),
        ('<LineString><coordinates>-46.65,-23.55\n-46.64,-23.54</coordinates></LineString>',
         {"type": "LineString", "coordinates": [[-46.65, -23.55], [-46.64, -23.54]]}),
        ("<Polygon><outerBoundaryIs><LinearRing><coordinates>0,0 4,0 4,4 0,4 0,0</coordinates></LinearRing></outerBoundaryIs>"
         "<innerBoundaryIs><LinearRing><coordinates>1,1 1,2 2,1 1,1</coordinates></LinearRing></innerBoundaryIs></Polygon>",
         {"type": "Polygon", "coordinates": [[[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]], [[1, 1], [1, 2], [2, 1], [1, 1]]]}),
    ],
)
def test_kml_converte_geometrias_wgs84(geometria, esperado):
    assert converter_vetorial(_kml(_placemark(geometria)), "KML") == esperado


@pytest.mark.parametrize(
    ("dados", "mensagem"),
    [
        (b"<kml><Placemark>", "XML"),
        (b"<!DOCTYPE kml><kml/>", "XML"),
        (b"<qualquer><Point><coordinates>0,0</coordinates></Point></qualquer>", "KML"),
        (_kml(_placemark("<Point><coordinates>181,0</coordinates></Point>")), "coordenadas"),
        (_kml(_placemark("<Point><coordinates>1,NaN</coordinates></Point>")), "coordenadas"),
        (_kml(_placemark("<Point><coordinates>0,0,1,2</coordinates></Point>")), "coordenadas"),
        (_kml(_placemark("<LineString><coordinates>1,1 1,1</coordinates></LineString>")), "geometria"),
        (_kml(_placemark("<Point><coordinates>0,0</coordinates></Point>") * 2), "uma geometria"),
        (_kml(_placemark("<MultiGeometry><Point><coordinates>0,0</coordinates></Point></MultiGeometry>")), "não suportada"),
        (_kml("<NetworkLink/>"), "não suportada"),
        (_kml("<Point><coordinates>0,0</coordinates></Point>"), "Placemark"),
        (_kml(_placemark("<Point><coordinates>0,0</coordinates></Point><LinearRing/>")), "anel"),
        (_kml("<Folder />"), "uma geometria"),
        (_kml(_placemark("<LineString><coordinates>1,1</coordinates></LineString>")), "geometria"),
        (_kml(_placemark("<Polygon><outerBoundaryIs><LinearRing><coordinates>0,0 4,0 4,4 0,4</coordinates>"
                         "</LinearRing></outerBoundaryIs></Polygon>")), "anel"),
        (_kml(_placemark("<Polygon><outerBoundaryIs><LinearRing><coordinates>0,0 4,4 0,4 4,0 0,0</coordinates>"
                         "</LinearRing></outerBoundaryIs></Polygon>")), "geometria"),
    ],
)
def test_kml_recusa_dados_invalidos_ou_sem_suporte(dados, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        converter_vetorial(dados, "KML")


def test_kml_recusa_sobrescrever_wgs84():
    with pytest.raises(ValueError, match="WGS 84"):
        converter_vetorial(_kml(_placemark("<Point><coordinates>0,0</coordinates></Point>")), "KML", "EPSG:31983")


@pytest.mark.parametrize("binario", [False, True])
def test_dxf_ponto_projetado_para_longitude_latitude(binario):
    dados = _dxf(lambda modelo: modelo.add_point((111319.49079327357, 222684.20850554405)), binario=binario)

    resultado = converter_vetorial(dados, "DXF", "EPSG:3857")

    assert resultado["type"] == "Point"
    assert resultado["coordinates"] == pytest.approx([1, 2])


@pytest.mark.parametrize(
    ("adicionar_entidade", "esperado"),
    [
        (lambda modelo: modelo.add_line((-46.65, -23.55), (-46.64, -23.54)),
         {"type": "LineString", "coordinates": [[-46.65, -23.55], [-46.64, -23.54]]}),
        (lambda modelo: modelo.add_polyline2d([(0, 0), (1, 0), (1, 1)]),
         {"type": "LineString", "coordinates": [[0, 0], [1, 0], [1, 1]]}),
        (lambda modelo: modelo.add_polyline2d([(0, 0), (1, 0), (1, 1), (0, 0)], close=True),
         {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}),
        (lambda modelo: modelo.add_lwpolyline([(0, 0), (1, 0), (1, 1)]),
         {"type": "LineString", "coordinates": [[0, 0], [1, 0], [1, 1]]}),
        (lambda modelo: modelo.add_lwpolyline([(0, 0), (1, 0), (1, 1)], close=True),
         {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}),
    ],
)
def test_dxf_segmentos_lineares_e_eixos_do_crs_geografico(adicionar_entidade, esperado):
    assert converter_vetorial(_dxf(adicionar_entidade), "DXF", "EPSG:4326") == esperado


@pytest.mark.parametrize("crs", [None, "", "EPSG:9999999", "arquivo-inexistente.wkt", "https://example.invalid/crs"])
def test_dxf_exige_crs_de_autoridade_valido(crs):
    dados = _dxf(lambda modelo: modelo.add_point((0, 0)))

    with pytest.raises(ValueError, match="CRS de origem"):
        converter_vetorial(dados, "DXF", crs)


@pytest.mark.parametrize(
    ("adicionar_entidades", "mensagem"),
    [
        (lambda modelo: None, "uma entidade"),
        (lambda modelo: (modelo.add_point((0, 0)), modelo.add_point((1, 1))), "uma entidade"),
        (lambda modelo: modelo.add_arc((0, 0), 1, 0, 90), "não suportada"),
        (lambda modelo: modelo.add_lwpolyline([(0, 0, 1), (1, 1, 0)], format="xyb"), "curv"),
        (lambda modelo: modelo.add_polyline2d([(0, 0, 1), (1, 1, 0)], format="xyb"), "curv"),
        (lambda modelo: modelo.add_polyline3d([(0, 0, 0), (1, 1, 1)]), "2D"),
        (lambda modelo: modelo.add_line((0, 0), (1, 1, 1)), "2D"),
        (lambda modelo: modelo.add_point((0, 91)), "coordenadas"),
        (lambda modelo: modelo.add_lwpolyline([(0, 0), (1, 1)], dxfattribs={"extrusion": (1, 0, 0)}), "2D"),
        (lambda modelo: modelo.add_polyline2d([(0, 0), (1, 1)], dxfattribs={"flags": 2}), "curv"),
        (lambda modelo: modelo.add_lwpolyline([(0, 0), (1, 1)], close=True), "anel"),
    ],
)
def test_dxf_recusa_entidades_invalidas_ou_sem_suporte(adicionar_entidades, mensagem):
    with pytest.raises(ValueError, match=mensagem):
        converter_vetorial(_dxf(adicionar_entidades), "DXF", "EPSG:4326")


def test_dxf_recusa_arquivo_malformado():
    with pytest.raises(ValueError, match="DXF inválido"):
        converter_vetorial(b"0\nSECTION\n2\nENTITIES\n0\n", "DXF", "EPSG:4326")


def test_dxf_recusa_arquivo_binario_truncado():
    dados = _dxf(lambda modelo: modelo.add_point((0, 0)), binario=True)

    with pytest.raises(ValueError, match="DXF inválido"):
        converter_vetorial(dados[:-1], "DXF", "EPSG:4326")


def test_poligono_normaliza_orientacao_anti_horaria_do_anel_externo():
    geometria = ("<Polygon><outerBoundaryIs><LinearRing><coordinates>0,0 0,1 1,1 0,0</coordinates>"
                 "</LinearRing></outerBoundaryIs></Polygon>")

    assert converter_vetorial(_kml(_placemark(geometria)), "KML") == {
        "type": "Polygon", "coordinates": [[[0, 0], [1, 1], [0, 1], [0, 0]]],
    }


def test_recusa_formato_sem_suporte():
    with pytest.raises(ValueError, match="Formato"):
        converter_vetorial(b"dados", "KMZ")


@pytest.mark.parametrize("formato", ["KML", "DXF"])
def test_recusa_arquivos_maiores_que_um_mib(formato):
    with pytest.raises(ValueError, match="1 MiB"):
        converter_vetorial(b" " * (1024 * 1024 + 1), formato)


def test_aceita_arquivo_com_exatamente_um_mib():
    dados = _kml(_placemark("<Point><coordinates>0,0</coordinates></Point>")).ljust(1024 * 1024)

    assert converter_vetorial(dados, "KML") == {"type": "Point", "coordinates": [0, 0]}
