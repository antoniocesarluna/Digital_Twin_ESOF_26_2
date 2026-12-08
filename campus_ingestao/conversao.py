"""Conversão de uma geometria vetorial para GeoJSON em WGS 84."""

import re
from io import StringIO
from math import isfinite
from struct import error as StructError
from xml.etree.ElementTree import Element, ParseError

import ezdxf
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException
from ezdxf.document import Drawing
from ezdxf.filemanagement import dxf_stream_info
from ezdxf.lldxf.const import POLYLINE_CURVE_FIT_VERTICES_ADDED, POLYLINE_SPLINE_FIT_VERTICES_ADDED
from ezdxf.lldxf.tagger import binary_tags_loader
from pyproj import CRS, Transformer
from pyproj.exceptions import ProjError
from shapely.geometry import shape
from shapely.geometry.polygon import orient

LIMITE_VETORIAL = 1024 * 1024
_KML_NS = "{http://www.opengis.net/kml/2.2}"
_GX_NS = "{http://www.google.com/kml/ext/2.2}"
_TIPOS = {"Point", "LineString", "Polygon"}
_KML_SEM_SUPORTE = {"MultiGeometry", "Model", "NetworkLink", "GroundOverlay", "PhotoOverlay", "ScreenOverlay"}
_DXF_BINARIO = b"AutoCAD Binary DXF\r\n\x1a\x00"
_IDENTIFICADOR_CRS = re.compile(r"([A-Za-z][A-Za-z0-9_-]{0,31}):([A-Za-z0-9._-]{1,32})")
_COORDENADAS_INVALIDAS = "O arquivo contém coordenadas inválidas para WGS 84."


def converter_vetorial(dados: bytes, formato: str, crs_origem: str | None = None) -> dict:
    """Lê KML ou DXF e devolve uma geometria GeoJSON 2D em longitude, latitude."""
    if len(dados) > LIMITE_VETORIAL:
        raise ValueError("O arquivo excede o limite de 1 MiB.")
    if formato == "KML":
        if crs_origem is not None:
            raise ValueError("O CRS de origem do KML é sempre WGS 84. Omita o CRS de origem.")
        return _converter_kml(dados)
    if formato == "DXF":
        return _converter_dxf(dados, crs_origem)
    raise ValueError("Formato não suportado. Informe KML ou DXF.")


def _posicao_wgs84(longitude: float, latitude: float) -> list[float]:
    if not (-180 <= longitude <= 180 and -90 <= latitude <= 90):
        raise ValueError(_COORDENADAS_INVALIDAS)
    return [longitude, latitude]


def _geometria(tipo: str, coordenadas: list) -> dict:
    if tipo == "LineString" and len(coordenadas) < 2:
        raise ValueError("Uma geometria linear precisa de pelo menos duas posições.")
    if tipo == "Polygon":
        for anel in coordenadas:
            if len(anel) < 4 or anel[0] != anel[-1]:
                raise ValueError("Cada anel do polígono deve ser fechado e ter pelo menos quatro posições.")
    geometria = {"type": tipo, "coordinates": coordenadas}
    forma = shape(geometria)
    if not forma.is_valid:
        raise ValueError("O arquivo contém uma geometria inválida.")
    if tipo == "Polygon":
        forma = orient(forma)
        geometria["coordinates"] = [[list(posicao) for posicao in anel.coords] for anel in (forma.exterior, *forma.interiors)]
    return geometria


def _coordenadas_kml(elemento: Element, ns: str) -> list[list[float]]:
    coordenadas = elemento.findall(f"{ns}coordinates")
    if len(coordenadas) != 1 or len(coordenadas[0]):
        raise ValueError(_COORDENADAS_INVALIDAS)

    posicoes = []
    for par in (coordenadas[0].text or "").split():
        try:
            valores = [float(valor) for valor in par.split(",")]
        except ValueError:
            raise ValueError(_COORDENADAS_INVALIDAS) from None
        if len(valores) not in (2, 3) or not all(isfinite(valor) for valor in valores):
            raise ValueError(_COORDENADAS_INVALIDAS)
        posicoes.append(_posicao_wgs84(valores[0], valores[1]))
    return posicoes


def _aneis_kml(poligono: Element, ns: str) -> list[list[list[float]]]:
    exteriores = poligono.findall(f"{ns}outerBoundaryIs")
    if len(exteriores) != 1:
        raise ValueError("O polígono KML deve conter um único anel externo.")
    contornos = exteriores + poligono.findall(f"{ns}innerBoundaryIs")
    aneis = []
    for contorno in contornos:
        elementos = contorno.findall(f"{ns}LinearRing")
        if len(elementos) != 1:
            raise ValueError("Cada contorno do polígono KML deve conter um único anel.")
        aneis.append(_coordenadas_kml(elementos[0], ns))
    return aneis


def _converter_kml(dados: bytes) -> dict:
    try:
        raiz = ElementTree.fromstring(dados, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (DefusedXmlException, LookupError, ParseError, ValueError):
        raise ValueError("O arquivo KML contém XML inválido ou não permitido.") from None
    if raiz.tag not in {"kml", f"{_KML_NS}kml"}:
        raise ValueError("O arquivo deve conter um documento KML 2.2.")

    ns = _KML_NS if raiz.tag == f"{_KML_NS}kml" else ""
    tipos = {f"{ns}{tipo}": tipo for tipo in _TIPOS}
    sem_suporte = {f"{ns}{tipo}" for tipo in _KML_SEM_SUPORTE}
    sem_suporte.update({f"{_GX_NS}Track", f"{_GX_NS}MultiTrack"})
    if any(elemento.tag in sem_suporte for elemento in raiz.iter()):
        raise ValueError("O arquivo KML contém uma entidade não suportada.")

    geometrias = [elemento for elemento in raiz.iter() if elemento.tag in tipos]
    if len(geometrias) != 1:
        raise ValueError("Informe um KML com exatamente uma geometria suportada.")
    geometria = geometrias[0]
    if not any(geometria in placemark for placemark in raiz.iter(f"{ns}Placemark")):
        raise ValueError("A geometria KML deve estar dentro de um Placemark.")

    tipo = tipos[geometria.tag]
    total_aneis = sum(1 for _ in raiz.iter(f"{ns}LinearRing"))
    if tipo == "Polygon":
        aneis = _aneis_kml(geometria, ns)
        if len(aneis) != total_aneis:
            raise ValueError("Cada anel KML deve estar em um contorno do polígono.")
        return _geometria(tipo, aneis)
    if total_aneis:
        raise ValueError("Cada anel KML deve estar em um contorno do polígono.")

    posicoes = _coordenadas_kml(geometria, ns)
    if tipo == "Point":
        if len(posicoes) != 1:
            raise ValueError("Um ponto KML deve conter exatamente uma posição.")
        return _geometria(tipo, posicoes[0])
    return _geometria(tipo, posicoes)


def _ler_dxf(dados: bytes) -> Drawing:
    try:
        if dados.startswith(_DXF_BINARIO):
            return Drawing.load(binary_tags_loader(dados, errors="strict"))

        sondagem = StringIO(dados.decode("utf-8-sig", errors="ignore"), newline=None)
        if not ezdxf.is_dxf_stream(sondagem):
            raise ValueError
        sondagem.seek(0)
        encoding = dxf_stream_info(sondagem).encoding
        if encoding == "utf-8":
            encoding = "utf-8-sig"
        return ezdxf.read(StringIO(dados.decode(encoding), newline=None))
    except (ezdxf.DXFError, AttributeError, LookupError, OverflowError, StructError, TypeError, ValueError):
        raise ValueError("O arquivo contém um DXF inválido ou malformado.") from None


def _transformador_wgs84(crs_origem: str | None) -> Transformer:
    identificador = _IDENTIFICADOR_CRS.fullmatch(crs_origem or "")
    if identificador is None:
        raise ValueError("Informe um CRS de origem DXF como identificador de autoridade, por exemplo EPSG:31983.")
    try:
        crs = CRS.from_authority(*identificador.groups())
        if not (crs.is_projected or crs.is_geographic) or len(crs.axis_info) != 2:
            raise ValueError
        return Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
    except (ProjError, ValueError):
        raise ValueError("O CRS de origem DXF deve ser um sistema geográfico ou projetado 2D válido.") from None


def _coordenadas_dxf(entidade) -> tuple[str, list[tuple[float, float, float]]]:
    tipo = entidade.dxftype()
    if tipo == "POINT":
        return "Point", [tuple(entidade.dxf.location)]
    if tipo == "LINE":
        return "LineString", [tuple(entidade.dxf.start), tuple(entidade.dxf.end)]
    if tipo not in {"LWPOLYLINE", "POLYLINE"}:
        raise ValueError("O arquivo DXF contém uma entidade não suportada.")

    if entidade.dxf.extrusion != (0, 0, 1):
        raise ValueError("Informe uma polilinha DXF 2D no plano XY.")
    if tipo == "POLYLINE" and not entidade.is_2d_polyline:
        raise ValueError("Informe uma polilinha DXF 2D no plano XY.")

    flags_curva = POLYLINE_CURVE_FIT_VERTICES_ADDED | POLYLINE_SPLINE_FIT_VERTICES_ADDED
    if entidade.has_arc or (tipo == "POLYLINE" and entidade.dxf.flags & flags_curva):
        raise ValueError("A conversão DXF não suporta segmentos curvos em polilinhas.")

    if tipo == "LWPOLYLINE":
        pontos = [(x, y, entidade.dxf.elevation) for x, y in entidade.get_points("xy")]
    else:
        if entidade.dxf.elevation.z != 0:
            raise ValueError("Informe uma polilinha DXF 2D no plano XY.")
        pontos = [tuple(ponto) for ponto in entidade.points()]
    if entidade.is_closed:
        if pontos and pontos[0] != pontos[-1]:
            pontos.append(pontos[0])
        return "Polygon", pontos
    return "LineString", pontos


def _converter_dxf(dados: bytes, crs_origem: str | None) -> dict:
    transformador = _transformador_wgs84(crs_origem)
    desenho = _ler_dxf(dados)
    entidades = [entidade for leiaute in desenho.layouts for entidade in leiaute]
    if len(entidades) != 1:
        raise ValueError("Informe um DXF com exatamente uma entidade no espaço de modelo.")
    entidade = entidades[0]
    if entidade.dxf.paperspace:
        raise ValueError("Informe a entidade DXF no espaço de modelo.")

    tipo, pontos = _coordenadas_dxf(entidade)
    posicoes = []
    for x, y, z in pontos:
        if z != 0:
            raise ValueError("Informe coordenadas DXF 2D no plano XY.")
        if not (isfinite(x) and isfinite(y)):
            raise ValueError(_COORDENADAS_INVALIDAS)
        try:
            longitude, latitude = transformador.transform(x, y, errcheck=True)
        except ProjError:
            raise ValueError(_COORDENADAS_INVALIDAS) from None
        posicoes.append(_posicao_wgs84(longitude, latitude))

    if tipo == "Point":
        return _geometria(tipo, posicoes[0])
    if tipo == "Polygon":
        return _geometria(tipo, [posicoes])
    return _geometria(tipo, posicoes)
