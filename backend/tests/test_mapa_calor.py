"""Árvores no mapa de calor: células finas com a contagem abaixo do zoom 15, uma a uma a partir dele.

Substitui o agrupamento por bairro (M-29) e as bolhas com contagem: a tela desenha a densidade
como mapa de calor, com a contagem de cada célula como peso.
"""

import pytest
from django.contrib.gis.geos import Point

from itree.inventario.models import Arvore
from itree.mapa.views import (
    CIRCUNFERENCIA_3857,
    TILE_PX,
    ZOOM_INDIVIDUAL_ARVORES,
    tamanho_da_celula_calor,
)

from .conftest import PONTO_A, PONTO_B
from .mvt_util import decodificar
from .test_evidencias_mapa import _tile

pytestmark = pytest.mark.django_db


def _arvore(lon, lat, condicao=""):
    return Arvore.objects.create(geom=Point(lon, lat, srid=4326), condicao_aparente=condicao)


def _arvores(cliente, z, lon, lat):
    x, y = _tile(lon, lat, z)
    r = cliente.get(f"/api/v1/mapa/tiles/arvores/{z}/{x}/{y}")
    assert r.status_code == 200
    return decodificar(r.content, z, x, y).get("arvores", [])


def test_o_zoom_individual_das_arvores_e_15():
    assert ZOOM_INDIVIDUAL_ARVORES == 15


def test_celula_do_calor_tem_8_px_em_todo_zoom():
    for z in range(0, ZOOM_INDIVIDUAL_ARVORES):
        px = tamanho_da_celula_calor(z) / (CIRCUNFERENCIA_3857 / 2**z) * TILE_PX
        assert px == pytest.approx(8)


def test_zoom_afastado_traz_celulas_com_a_contagem_e_sem_grupo_de_bairro(
    cliente, revisor, territorios
):
    for _ in range(3):
        _arvore(PONTO_A["longitude"], PONTO_A["latitude"], "boa")
    _arvore(PONTO_B["longitude"], PONTO_B["latitude"], "ruim")
    feicoes = _arvores(cliente.como(revisor), 10, PONTO_A["longitude"], PONTO_A["latitude"])
    assert all("bairro" not in f["props"] for f in feicoes)
    assert sum(f["props"]["quantidade"] for f in feicoes) == 4
    assert max(f["props"]["quantidade"] for f in feicoes) == 3


def test_celula_com_uma_arvore_leva_as_propriedades_dela(cliente, revisor, territorios):
    a = _arvore(PONTO_A["longitude"], PONTO_A["latitude"], "regular")
    (f,) = _arvores(cliente.como(revisor), 12, PONTO_A["longitude"], PONTO_A["latitude"])
    assert f["props"]["quantidade"] == 1 and f["props"]["id"] == str(a.id)


def test_a_partir_do_zoom_15_cada_arvore_e_uma_feicao(cliente, revisor, territorios):
    for _ in range(2):
        _arvore(PONTO_A["longitude"], PONTO_A["latitude"], "boa")
    feicoes = _arvores(
        cliente.como(revisor), ZOOM_INDIVIDUAL_ARVORES, PONTO_A["longitude"], PONTO_A["latitude"]
    )
    assert len(feicoes) == 2 and all(f["props"]["quantidade"] == 1 for f in feicoes)
