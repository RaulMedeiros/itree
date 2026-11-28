"""Mudanças: ganhos e perdas de árvores por bairro e na cidade (data de plantio, cadastro,
histórico, possíveis remoções da detecção, pontos de plantio e URBFOR)."""

from datetime import date, timedelta

import pgtrigger
import pytest
from django.apps import apps
from django.contrib.gis.geos import Point
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from itree.deteccao.models import (
    LoteDeteccao,
    PontoPlantio,
    SinalRemocao,
    SituacaoSinal,
)
from itree.indicadores.models import RegistroPlantio
from itree.inventario.models import Arvore

from .conftest import PONTO_A, PONTO_B, com_escopo, criar_usuario

pytestmark = pytest.mark.django_db

URL = "/api/v1/mudancas"


def _dia(dias):
    return timezone.localdate() - timedelta(days=dias)


def _ponto(p, dx=0.0):
    return Point(p["longitude"] + dx, p["latitude"], srid=4326)


def arvore(p=PONTO_A, cadastrada_ha=10, plantada_ha=None, origem="importacao", **extras):
    a = Arvore.objects.create(
        geom=_ponto(p),
        origem_registro=origem,
        localizacao_origem="detectada" if origem.startswith("deteccao") else "importada",
        confirmada=not origem.startswith("deteccao"),
        data_plantio=_dia(plantada_ha) if plantada_ha is not None else None,
        data_plantio_precisao="dia" if plantada_ha is not None else "",
        **extras,
    )
    Arvore.objects.filter(pk=a.pk).update(criado_em=timezone.now() - timedelta(days=cadastrada_ha))
    return a


def datar_evento(a, dias, **filtro):
    """O carimbo do histórico é o do teste: recua o evento para ``dias`` atrás."""
    evento = apps.get_model("inventario", "ArvoreEvent")
    quando = timezone.now() - timedelta(days=dias)
    with pgtrigger.ignore():  # a trilha é só de inserção; o teste recua o relógio do evento
        evento.objects.filter(pgh_obj_id=a.pk, **filtro).update(pgh_created_at=quando)


def consultar(cliente, usuario, inicio=60, fim=0, **extras):
    params = {"inicio": _dia(inicio).isoformat(), "fim": _dia(fim).isoformat(), **extras}
    r = cliente.como(usuario).get(URL, params)
    assert r.status_code == 200, r.content
    return r.json()


def linha_do(corpo, nome):
    return next(b for b in corpo["bairros"] if b["nome"] == nome)


# --- Ganhos -----------------------------------------------------------------------------------


def test_plantadas_contam_pela_data_de_plantio_dentro_do_periodo(cliente, gestor_municipal):
    arvore(plantada_ha=20)
    arvore(plantada_ha=40)
    arvore(plantada_ha=500)  # plantada antes do período
    corpo = consultar(cliente, gestor_municipal)
    assert corpo["cidade"]["plantadas"] == 2
    assert linha_do(corpo, "Bairro A")["plantadas"] == 2


def test_novas_no_cadastro_separam_deteccao_de_cadastro_e_importacao(cliente, gestor_municipal):
    arvore(cadastrada_ha=10, origem="importacao")
    arvore(cadastrada_ha=10, origem="web")
    arvore(cadastrada_ha=10, origem="deteccao_satelite")
    arvore(cadastrada_ha=10, origem="deteccao_video")
    arvore(cadastrada_ha=300, origem="web")  # cadastrada antes do período
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["novas_cadastro"], cidade["novas_deteccao"]) == (2, 2)
    assert cidade["ganhos"] == 4


def test_arvore_plantada_e_cadastrada_no_periodo_conta_uma_vez(cliente, gestor_municipal):
    arvore(cadastrada_ha=10, plantada_ha=20)
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["plantadas"], cidade["novas_cadastro"], cidade["ganhos"]) == (1, 0, 1)


def test_arvore_cadastrada_no_periodo_mas_plantada_antes_conta_como_nova_no_cadastro(
    cliente, gestor_municipal
):
    arvore(cadastrada_ha=10, plantada_ha=900)
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["plantadas"], cidade["novas_cadastro"]) == (0, 1)


def test_arvores_por_bairro_e_total_da_cidade(cliente, gestor_municipal):
    arvore(PONTO_A, plantada_ha=5)
    arvore(PONTO_B, plantada_ha=5)
    arvore(PONTO_B, plantada_ha=6)
    corpo = consultar(cliente, gestor_municipal)
    assert linha_do(corpo, "Bairro A")["ganhos"] == 1
    assert linha_do(corpo, "Bairro B")["ganhos"] == 2
    assert corpo["cidade"]["ganhos"] == 3
    # Ordem: maior movimento primeiro.
    assert [b["nome"] for b in corpo["bairros"]] == ["Bairro B", "Bairro A"]


# --- Perdas -----------------------------------------------------------------------------------


def test_remocao_vem_do_historico_e_cai_no_periodo_do_evento(cliente, gestor_municipal):
    a = arvore(cadastrada_ha=300)
    Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
    datar_evento(a, 20, situacao="excluida")
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["removidas"], cidade["mortas"], cidade["perdas"]) == (1, 0, 1)
    # Num período anterior à remoção, a árvore ainda não era perda.
    antes = consultar(cliente, gestor_municipal, inicio=200, fim=100)["cidade"]
    assert antes["perdas"] == 0


def test_morta_vem_da_condicao_no_historico(cliente, gestor_municipal):
    a = arvore(cadastrada_ha=300)
    Arvore.objects.filter(pk=a.pk).update(condicao_aparente="morta")
    datar_evento(a, 15, condicao_aparente="morta")
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["mortas"], cidade["removidas"]) == (1, 0)


def test_arvore_morta_e_depois_removida_conta_uma_vez_na_primeira_data(cliente, gestor_municipal):
    a = arvore(cadastrada_ha=300)
    Arvore.objects.filter(pk=a.pk).update(condicao_aparente="morta")
    datar_evento(a, 90, condicao_aparente="morta")
    Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
    datar_evento(a, 10, situacao="excluida")
    # A morte (há 90 dias) vem antes do período de 60 dias; a remoção, depois, não conta de novo.
    assert consultar(cliente, gestor_municipal, inicio=60)["cidade"]["perdas"] == 0
    cidade = consultar(cliente, gestor_municipal, inicio=120)["cidade"]
    assert (cidade["mortas"], cidade["removidas"], cidade["perdas"]) == (1, 0, 1)


def test_arvore_fundida_nao_e_perda(cliente, gestor_municipal):
    a, b = arvore(), arvore()
    Arvore.objects.filter(pk=a.pk).update(situacao="fundida", fundida_em=b)
    assert consultar(cliente, gestor_municipal)["cidade"]["perdas"] == 0


def test_registro_que_nasceu_excluido_ou_morto_nao_e_evento(cliente, gestor_municipal):
    arvore(situacao="excluida")
    arvore(condicao_aparente="morta")
    assert consultar(cliente, gestor_municipal)["cidade"]["perdas"] == 0


def test_saldo_e_ganhos_menos_perdas_confirmadas(cliente, gestor_municipal):
    arvore(plantada_ha=5)
    arvore(plantada_ha=6)
    arvore(cadastrada_ha=7)
    a = arvore(cadastrada_ha=300)
    Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["ganhos"], cidade["perdas"], cidade["saldo"]) == (3, 1, 2)
    b = linha_do(consultar(cliente, gestor_municipal), "Bairro A")
    assert b["saldo"] == b["ganhos"] - b["perdas"]


# --- Possíveis remoções da detecção ------------------------------------------------------------


@pytest.fixture
def lote_deteccao(admin):
    return LoteDeteccao.objects.create(
        id_externo="L1",
        projeto_origem="p",
        versao_modelo="v1",
        sensor="satelite",
        capturado_em=_dia(5),
        canal="api",
        enviado_por=admin,
    )


def test_possivel_remocao_fica_separada_e_fora_do_saldo(cliente, gestor_municipal, lote_deteccao):
    a = arvore(cadastrada_ha=300)
    SinalRemocao.objects.create(arvore=a, lote=lote_deteccao)
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert cidade["possiveis_remocoes"] == 1
    assert (cidade["perdas"], cidade["saldo"]) == (0, 0)


def test_sinal_decidido_ou_de_arvore_ja_excluida_nao_e_pendente(
    cliente, gestor_municipal, lote_deteccao
):
    a = arvore(cadastrada_ha=300)
    SinalRemocao.objects.create(arvore=a, lote=lote_deteccao, situacao=SituacaoSinal.DESCARTADO)
    b = arvore(cadastrada_ha=300)
    SinalRemocao.objects.create(arvore=b, lote=lote_deteccao)
    Arvore.objects.filter(pk=b.pk).update(situacao="excluida")
    assert consultar(cliente, gestor_municipal)["cidade"]["possiveis_remocoes"] == 0


def test_remocao_confirmada_vira_perda_e_sai_dos_possiveis(
    cliente, gestor_municipal, lote_deteccao
):
    a = arvore(cadastrada_ha=300)
    SinalRemocao.objects.create(arvore=a, lote=lote_deteccao)
    Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
    cidade = consultar(cliente, gestor_municipal)["cidade"]
    assert (cidade["possiveis_remocoes"], cidade["removidas"]) == (0, 1)


# --- Pontos de plantio e URBFOR ---------------------------------------------------------------


def test_pontos_de_plantio_abertos_no_periodo_por_tipo_e_fora_do_saldo(
    cliente, gestor_municipal, lote_deteccao, territorios
):
    def ponto(tipo, dias, ident):
        PontoPlantio.objects.create(
            lote=lote_deteccao,
            id_deteccao=ident,
            tipo=tipo,
            geom=_ponto(PONTO_A),
            incerteza_m=1,
            confianca=0.9,
            capturado_em=_dia(dias),
            ultima_vez_visto_em=_dia(dias),
            bairro=territorios["a"],
        )

    ponto("berco_vazio", 10, "1")
    ponto("berco_vazio", 12, "2")
    ponto("toco", 15, "3")
    ponto("toco", 400, "4")  # fora do período
    corpo = consultar(cliente, gestor_municipal)
    a = linha_do(corpo, "Bairro A")
    assert (a["pontos_berco_vazio"], a["pontos_toco"]) == (2, 1)
    assert (a["ganhos"], a["saldo"]) == (0, 0)


def _ficha_urbfor(bairro, data=None, ano=2022, mes=None, mudas=10, linha=1):
    return RegistroPlantio.objects.create(
        ano=ano,
        mes=mes,
        data=data,
        bairro=bairro,
        total_mudas=mudas,
        linha_origem=linha,
        fonte="URBFOR",
        ingerido_em=timezone.now(),
    )


def test_plantios_urbfor_com_bairro_dentro_do_periodo(cliente, gestor_municipal, territorios):
    _ficha_urbfor(territorios["a"], data=_dia(10), mudas=30, linha=1)
    _ficha_urbfor(territorios["a"], data=_dia(1000), mudas=99, linha=2)  # fora do período
    _ficha_urbfor(None, data=_dia(10), mudas=7, linha=3)  # sem bairro: não entra
    corpo = consultar(cliente, gestor_municipal)
    assert linha_do(corpo, "Bairro A")["mudas_urbfor"] == 30
    assert corpo["cidade"]["mudas_urbfor"] == 30


def test_ficha_urbfor_sem_dia_vale_pelo_mes(cliente, gestor_municipal, territorios):
    _ficha_urbfor(territorios["a"], ano=2022, mes=3, mudas=12)
    hoje = timezone.localdate()
    dentro = (hoje - date(2022, 2, 1)).days  # o período começa em fevereiro de 2022
    assert consultar(cliente, gestor_municipal, inicio=dentro)["cidade"]["mudas_urbfor"] == 12
    # Começando depois de 1º de março, a ficha de março (sem dia) fica fora.
    depois = (hoje - date(2022, 3, 2)).days
    assert consultar(cliente, gestor_municipal, inicio=depois)["cidade"]["mudas_urbfor"] == 0


# --- Escopo, contagem, validação -------------------------------------------------------------


def test_escopo_limita_bairros_e_total(cliente, territorios):
    gestor_a = com_escopo(criar_usuario("ga@itree.teste", ["gestor"]), territorios["a"])
    arvore(PONTO_A, plantada_ha=5)
    arvore(PONTO_B, plantada_ha=5)
    corpo = consultar(cliente, gestor_a)
    assert [b["nome"] for b in corpo["bairros"]] == ["Bairro A"]
    assert corpo["cidade"]["ganhos"] == 1


def test_contagem_confirmadas_tira_as_detectadas_sem_revisao(cliente, gestor_municipal):
    arvore(origem="web", cadastrada_ha=5)
    arvore(origem="deteccao_satelite", cadastrada_ha=5)
    todas = consultar(cliente, gestor_municipal)["cidade"]
    conf = consultar(cliente, gestor_municipal, contagem="confirmadas")
    assert (todas["novas_deteccao"], todas["novas_cadastro"]) == (1, 1)
    assert (conf["cidade"]["novas_deteccao"], conf["cidade"]["novas_cadastro"]) == (0, 1)
    assert conf["contagem"] == "confirmadas"


def test_contagem_invalida_e_400(cliente, gestor_municipal):
    r = cliente.como(gestor_municipal).get(URL, {"contagem": "metade"})
    assert r.status_code == 400


def test_sem_permissao_de_relatorios_e_403(cliente, territorios):
    sem = com_escopo(criar_usuario("sem@itree.teste", []), territorios["municipio"])
    assert cliente.como(sem).get(URL).status_code == 403


@pytest.mark.parametrize(
    "params",
    [{"inicio": "ontem"}, {"inicio": "2026-12-01", "fim": "2026-01-01"}, {"inicio": "1990-01-01"}],
)
def test_periodo_invalido_e_400(cliente, gestor_municipal, params):
    assert cliente.como(gestor_municipal).get(URL, params).status_code == 400


def test_periodo_padrao_sao_os_ultimos_12_meses(cliente, gestor_municipal):
    arvore(plantada_ha=300)
    arvore(plantada_ha=500)
    r = cliente.como(gestor_municipal).get(URL).json()
    assert r["cidade"]["plantadas"] == 1
    assert r["periodo"]["fim"] == timezone.localdate().isoformat()


def test_filtro_de_um_bairro(cliente, gestor_municipal, territorios):
    arvore(PONTO_A, plantada_ha=5)
    arvore(PONTO_B, plantada_ha=5)
    corpo = consultar(cliente, gestor_municipal, bairro=str(territorios["b"].id))
    assert [b["nome"] for b in corpo["bairros"]] == ["Bairro B"]
    assert corpo["cidade"]["ganhos"] == 1


def test_serie_mensal_da_cidade(cliente, gestor_municipal):
    hoje = timezone.localdate()
    arvore(plantada_ha=2)
    a = arvore(cadastrada_ha=300)
    Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
    serie = consultar(cliente, gestor_municipal, inicio=100)["serie_mensal"]
    assert serie["meses"][-1] == f"{hoje.year:04d}-{hoje.month:02d}"
    ganhos, perdas = (s["valores"] for s in serie["series"])
    assert sum(ganhos) == 1 and sum(perdas) == 1
    assert len(ganhos) == len(serie["meses"]) >= 3


# --- Consultas ---------------------------------------------------------------------------------


def _consultas(cliente, usuario):
    cliente.como(usuario)
    cliente.get(URL)
    with CaptureQueriesContext(connection) as ctx:
        assert cliente.get(URL).status_code == 200
    return len(ctx)


def test_numero_de_consultas_nao_cresce_com_os_dados(cliente, gestor_municipal, lote_deteccao):
    vazio = _consultas(cliente, gestor_municipal)
    for i in range(12):
        a = arvore(PONTO_A if i % 2 else PONTO_B, plantada_ha=5 + i, cadastrada_ha=300)
        arvore(PONTO_B, origem="deteccao_video", cadastrada_ha=3)
        if i % 3 == 0:
            Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
        if i % 4 == 0:
            SinalRemocao.objects.create(arvore=arvore(), lote=lote_deteccao)
    assert _consultas(cliente, gestor_municipal) == vazio


# --- Ficha do bairro ---------------------------------------------------------------------------


def test_ficha_do_bairro_traz_o_cartao_de_mudancas_dos_ultimos_12_meses(
    cliente, gestor_municipal, territorios
):
    arvore(PONTO_A, plantada_ha=30)
    arvore(PONTO_A, plantada_ha=700, cadastrada_ha=800)  # fora dos 12 meses
    arvore(PONTO_B, plantada_ha=30)  # outro bairro
    a = arvore(PONTO_A, cadastrada_ha=900)
    Arvore.objects.filter(pk=a.pk).update(situacao="excluida")
    r = cliente.como(gestor_municipal).get(f"/api/v1/bairros/{territorios['a'].id}/ficha")
    assert r.status_code == 200, r.content
    m = r.json()["mudancas"]
    assert (m["ganhos"], m["perdas"], m["saldo"], m["plantadas"]) == (1, 1, 0, 1)
    assert m["periodo"]["fim"] == timezone.localdate().isoformat()
    assert m["ressalvas"]
