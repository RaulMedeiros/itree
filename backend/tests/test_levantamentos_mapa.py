"""Árvores mapeadas pela SEFIN no mapa (tiles e calor), no resumo e na ficha do bairro.

Dados **sintéticos**, só para teste: pontos e importações inventados.
"""

import math

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone

from itree.inventario.models import Arvore
from itree.levantamentos.models import LevantamentoArvores, PontoLevantado
from itree.mapa.views import CELULA_PX_CALOR, CIRCUNFERENCIA_3857, TILE_PX

from .conftest import PONTO_A, PONTO_B, criar_usuario
from .mvt_util import decodificar
from .test_evidencias_mapa import _tile
from .test_ficha_bairro import cartoes, ficha_de

pytestmark = pytest.mark.django_db

FRASE = (
    "Os levantamentos usaram áreas e possivelmente critérios diferentes. "
    "A diferença entre eles não mede perda nem ganho."
)


def levantamento(edicao, pontos, territorios=None):
    lote = LevantamentoArvores.objects.create(
        edicao=edicao,
        fonte=f"Fonte sintética {edicao}",
        camada="teste",
        licenca="não declarada",
        data_referencia=f"{edicao}-07-01",
        ingerido_em=timezone.now(),
        arquivo_sha256="0" * 64,
        importadas=len(pontos),
        sem_geometria=1,
        fora_do_municipio=2,
        metadados={"datas_dos_voos": f"voos sintéticos de {edicao}"},
    )
    for i, (p, bairro) in enumerate(pontos):
        PontoLevantado.objects.create(
            levantamento=lote,
            id_fonte=f"{edicao}.{i}",
            geom=Point(p["longitude"], p["latitude"], srid=4326),
            bairro=territorios[bairro] if bairro else None,
        )
    return lote


@pytest.fixture
def pontos(territorios):
    levantamento("2016", [(PONTO_A, "a")], territorios)
    levantamento("2023", [(PONTO_A, "a")] * 3 + [(PONTO_B, "b")], territorios)


def tile(cliente, camada, z, ponto=PONTO_A, consulta=""):
    x, y = _tile(ponto["longitude"], ponto["latitude"], z)
    r = cliente.get(f"/api/v1/mapa/tiles/{camada}/{z}/{x}/{y}{consulta}")
    assert r.status_code == 200, r.content
    nome = camada
    return decodificar(r.content, z, x, y).get(nome, [])


@pytest.mark.parametrize("edicao", ["2016", "2023"])
def test_pontos_so_a_partir_do_zoom_15_com_as_propriedades(cliente, revisor, pontos, edicao):
    c = cliente.como(revisor)
    camada = f"levantamento_{edicao}"
    assert tile(c, camada, 14) == []
    feicoes = tile(c, camada, 15)
    assert len(feicoes) == (1 if edicao == "2016" else 3)
    props = feicoes[0]["props"]
    assert set(props) == {"id", "ano", "bairro", "fonte", "data", "quantidade"}
    assert (props["ano"], props["bairro"], props["fonte"], props["data"]) == (
        edicao,
        "Bairro A",
        f"Fonte sintética {edicao}",
        f"{edicao}-07-01",
    )


def test_calor_traz_celulas_com_contagem_e_densidade_por_hectare(cliente, revisor, pontos):
    c = cliente.como(revisor)
    for z in (11, 14):
        x, y = _tile(PONTO_A["longitude"], PONTO_A["latitude"], z)
        r = c.get(f"/api/v1/mapa/tiles/calor_levantamento/{z}/{x}/{y}")
        feicoes = decodificar(r.content, z, x, y)["calor_levantamento"]
        maior = max(feicoes, key=lambda f: f["props"]["quantidade"])
        assert maior["props"]["quantidade"] == 3  # padrão: 2023
        lado = CIRCUNFERENCIA_3857 / 2**z * CELULA_PX_CALOR / TILE_PX
        area_ha = (lado * math.cos(math.radians(PONTO_A["latitude"]))) ** 2 / 10_000
        assert maior["props"]["densidade"] == pytest.approx(3 / area_ha, rel=0.01)
    x, y = _tile(PONTO_A["longitude"], PONTO_A["latitude"], 14)
    r = c.get(f"/api/v1/mapa/tiles/calor_levantamento/14/{x}/{y}?edicao=2016")
    (f,) = decodificar(r.content, 14, x, y)["calor_levantamento"]
    assert f["props"]["quantidade"] == 1


def test_calor_vazio_a_partir_do_zoom_15_e_sem_importacao(cliente, revisor, territorios):
    c = cliente.como(revisor)
    assert tile(c, "calor_levantamento", 11) == []
    levantamento("2023", [(PONTO_A, "a")], territorios)
    assert len(tile(c, "calor_levantamento", 14)) == 1
    assert tile(c, "calor_levantamento", 15) == []


def test_calor_filtra_o_bairro_e_recusa_edicao_desconhecida(cliente, revisor, territorios, pontos):
    c = cliente.como(revisor)
    feicoes = tile(c, "calor_levantamento", 9, consulta=f"?bairro={territorios['b'].pk}")
    assert sum(f["props"]["quantidade"] for f in feicoes) == 1
    x, y = _tile(PONTO_A["longitude"], PONTO_A["latitude"], 12)
    assert c.get(f"/api/v1/mapa/tiles/calor_levantamento/12/{x}/{y}?edicao=2000").status_code == 400


@pytest.mark.parametrize("camada,z", [("levantamento_2023", 16), ("calor_levantamento", 9)])
def test_tiles_respeitam_o_escopo(cliente, tecnico_a, pontos, camada, z):
    c = cliente.como(tecnico_a)
    feicoes = tile(c, camada, z, PONTO_B) if z >= 15 else tile(c, camada, z)
    if z >= 15:
        assert feicoes == []
    else:  # o tile de cidade cobre os dois bairros: só o A é do escopo
        assert sum(f["props"]["quantidade"] for f in feicoes) == 3


@pytest.mark.parametrize("camada", ["levantamento_2016", "calor_levantamento"])
def test_tiles_exigem_permissao_do_mapa(cliente, pontos, camada):
    sem_papel = criar_usuario("sem@itree.teste")
    r = cliente.como(sem_papel).get(f"/api/v1/mapa/tiles/{camada}/14/0/0")
    assert r.status_code == 403
    assert cliente.como(sem_papel).get("/api/v1/levantamentos/resumo").status_code == 403


def test_resumo_sem_importacao_e_com_uma_edicao(cliente, revisor, territorios):
    c = cliente.como(revisor)
    corpo = c.get("/api/v1/levantamentos/resumo").json()
    assert [(e["edicao"], e["sem_dado"], e["total"]) for e in corpo["edicoes"]] == [
        ("2016", True, None),
        ("2023", True, None),
    ]
    levantamento("2023", [(PONTO_A, "a")], territorios)
    antes, depois = c.get("/api/v1/levantamentos/resumo").json()["edicoes"]
    assert antes["sem_dado"] is True and antes["nota"]
    assert (depois["total"], depois["licenca"]) == (1, "não declarada")
    assert depois["descartes"] == {
        "sem_geometria": 1,
        "coordenada_invalida": 0,
        "fora_do_municipio": 2,
    }
    assert depois["data_referencia"] == "2023-07-01" and depois["ingerido_em"]
    assert depois["datas_dos_voos"] == "voos sintéticos de 2023"
    camadas = c.get("/api/v1/mapa/camadas").json()["levantamentos"]
    assert [e["sem_dado"] for e in camadas] == [True, False]


def test_ficha_sem_importacao_vem_sem_dado_e_nunca_zero(cliente, gestor_municipal, territorios):
    cartao = cartoes(ficha_de(cliente, gestor_municipal, territorios["a"]))["arvores_mapeadas"]
    assert cartao["sem_dado"] is True and cartao["nota"]
    assert cartao["valor"] is None and cartao["extras"] == []


def test_ficha_mostra_os_dois_totais_sem_saldo_e_sem_mexer_no_inventario(
    cliente, gestor_municipal, territorios, pontos
):
    antes = ficha_de(cliente, gestor_municipal, territorios["a"])
    cartao = cartoes(antes)["arvores_mapeadas"]
    assert cartao["extras"] == [
        {"rotulo": "2016", "valor": "1"},
        {"rotulo": "2023", "valor": "3"},
    ]
    assert cartao["nota"] == FRASE
    assert "2016: voos sintéticos de 2016" in cartao["detalhe"]
    assert cartao["valor"] is None and cartao["unidade"] == "" and cartao["cidade"] is None
    assert not any(s in f"{cartao['detalhe']}{cartao['extras']}" for s in ("%", "+", "-"))
    assert cartoes(antes)["arvores"]["valor"] == 0
    assert not Arvore.objects.exists()


def test_ficha_com_uma_edicao_diz_que_a_outra_nao_foi_importada(
    cliente, gestor_municipal, territorios
):
    levantamento("2023", [(PONTO_A, "a")], territorios)
    cartao = cartoes(ficha_de(cliente, gestor_municipal, territorios["a"]))["arvores_mapeadas"]
    assert cartao["extras"][0] == {"rotulo": "2016", "valor": "Não importado"}
