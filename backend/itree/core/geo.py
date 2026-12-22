import re

from django.contrib.gis.geos import Point, Polygon

# SIRGAS 2000 / UTM 24S: cálculos métricos em Fortaleza (ADR-0001 §2.3).
SRID_METRICO = 31984
# Caixa folgada de Fortaleza, usada quando não há limite municipal importado.
CAIXA_FORTALEZA = (-38.70, -4.00, -38.38, -3.65)
# Folga no limite do município: a coordenada das fontes e o polígono oficial não coincidem ao metro
# (na iluminação, em 15/11/2026, 964 dos 1.711 pontos de fora estavam a até 50 m dele).
TOLERANCIA_LIMITE_M = 50.0


def ponto(longitude: float, latitude: float) -> Point:
    return Point(float(longitude), float(latitude), srid=4326)


def bairro_do_ponto(geom):
    """Bairro que contém o ponto, ou ``None``."""
    from itree.territorio.models import Territorio, TipoTerritorio

    if geom is None:
        return None
    return Territorio.objects.filter(tipo=TipoTerritorio.BAIRRO, geom__contains=geom).first()


class ResolvedorDeBairro:
    """Resolve o bairro de muitos pontos com uma única leitura dos bairros.

    ``bairro_do_ponto`` faz uma consulta espacial por ponto; na importação de milhares de
    árvores isso domina o custo. Aqui os bairros são lidos uma vez, com geometria preparada, na
    mesma ordem da consulta (``.first()``), então o resultado é o mesmo.
    """

    def __init__(self):
        from itree.territorio.models import Territorio, TipoTerritorio

        bairros = Territorio.objects.filter(tipo=TipoTerritorio.BAIRRO).only("id", "geom")
        # A caixa envolvente descarta, sem chamar a GEOS, os bairros que não podem conter o ponto.
        self._bairros = [(b.pk, b.geom.extent, b.geom.prepared) for b in bairros]

    def id_do_ponto(self, geom):
        """Id do bairro que contém o ponto, ou ``None``."""
        if geom is None:
            return None
        x, y = geom.x, geom.y
        return next(
            (
                pk
                for pk, (oeste, sul, leste, norte), preparada in self._bairros
                if oeste <= x <= leste and sul <= y <= norte and preparada.contains(geom)
            ),
            None,
        )


class LimiteDoMunicipio:
    """Teste "dentro do município": caixa folgada de Fortaleza e, havendo, o limite oficial.

    O limite oficial ganha ``TOLERANCIA_LIMITE_M`` metros de folga (buffer calculado em metros, no
    SRC métrico de Fortaleza). Sem município importado, vale só a caixa.
    """

    def __init__(self):
        from itree.territorio.models import Territorio, TipoTerritorio

        self._limite = None
        geometrias = [
            m.geom
            for m in Territorio.objects.filter(tipo=TipoTerritorio.MUNICIPIO).only("id", "geom")
        ]
        if geometrias:
            uniao = geometrias[0]
            for g in geometrias[1:]:
                uniao = uniao.union(g)
            uniao.srid = 4326
            folgado = uniao.transform(SRID_METRICO, clone=True).buffer(TOLERANCIA_LIMITE_M)
            folgado.transform(4326)
            self._limite = folgado.prepared

    def contem(self, geom) -> bool:
        oeste, sul, leste, norte = CAIXA_FORTALEZA
        if not (oeste <= geom.x <= leste and sul <= geom.y <= norte):
            return False
        return self._limite is None or self._limite.contains(geom)


def ampliar(geom, metros: float):
    """Cópia de ``geom`` (EPSG:4326) ampliada em ``metros`` em todas as direções.

    O buffer é calculado em metros, no SRC métrico de Fortaleza, e devolvido em 4326.
    """
    if metros <= 0:
        return geom
    metrica = geom.transform(SRID_METRICO, clone=True)
    ampliada = metrica.buffer(metros)
    ampliada.transform(4326)
    return ampliada


# Mesmo limite do codificador da interface (apps/web/src/mapa/areaUrl.ts).
MAXIMO_VERTICES_AREA = 200
_PARTE_AREA = re.compile(r"-?[0-9a-z]+")


def decodificar_area(texto: str) -> Polygon:
    """Polígono (EPSG:4326) a partir do formato compacto do parâmetro ``area`` do mapa.

    Cada coordenada em microgrados, o primeiro vértice absoluto e os demais como diferença
    do anterior, em base 36 e separados por ``_`` (ver ``areaUrl.ts``). O vértice de
    fechamento não vem no texto. Texto malformado ou polígono inválido levanta ``ValueError``
    com uma mensagem para quem chamou.
    """
    partes = texto.split("_")
    if len(partes) % 2 != 0 or len(partes) < 6 or len(partes) > MAXIMO_VERTICES_AREA * 2:
        raise ValueError(f"Área inválida: informe de 3 a {MAXIMO_VERTICES_AREA} vértices.")
    vertices: list[tuple[float, float]] = []
    x = y = 0
    for i in range(0, len(partes), 2):
        if not _PARTE_AREA.fullmatch(partes[i]) or not _PARTE_AREA.fullmatch(partes[i + 1]):
            raise ValueError("Área inválida: o texto não está no formato do mapa.")
        x += int(partes[i], 36)
        y += int(partes[i + 1], 36)
        longitude, latitude = x / 1_000_000, y / 1_000_000
        if abs(longitude) > 180 or abs(latitude) > 90:
            raise ValueError("Área inválida: coordenadas fora do intervalo.")
        vertices.append((longitude, latitude))
    poligono = Polygon([*vertices, vertices[0]], srid=4326)
    if not poligono.valid:
        raise ValueError(f"Área inválida: {poligono.valid_reason}.")
    return poligono
