"""Data de plantio: leitura com precisão, importação (criar e atualizar), edição da árvore,
contrato da detecção e linha do tempo do mapa."""

from datetime import date, timedelta

import pytest
from django.contrib.gis.geos import Point
from django.utils import timezone

from itree.deteccao.contrato import RecusaDeteccao, validar_deteccao
from itree.inventario import datas_plantio
from itree.inventario.models import Arvore

from .auditoria_util import eventos_de
from .conftest import PONTO_A
from .deteccao_util import det
from .test_deteccao_juncao import enviar as enviar_deteccao
from .test_deteccao_juncao import envio  # noqa: F401 - fixture
from .test_importacao import URL, enviar
from .test_importacao_atualizacao import linha
from .test_mapa_linha_tempo import _arvore, _mes, _situacao, _tile_arvores

pytestmark = pytest.mark.django_db

CABECALHO = "codigo;lat;lon;plantio\n"


# --- Leitura de datas e precisão ------------------------------------------------------------


@pytest.mark.parametrize(
    ("texto", "data", "precisao"),
    [
        ("05/03/2019", date(2019, 3, 5), "dia"),
        ("5/3/2019", date(2019, 3, 5), "dia"),
        ("2019-03-05", date(2019, 3, 5), "dia"),
        ("2019-03-05T00:00:00", date(2019, 3, 5), "dia"),
        ("03/2019", date(2019, 3, 1), "mes"),
        ("2019-03", date(2019, 3, 1), "mes"),
        ("2019", date(2019, 1, 1), "ano"),
        ("2019.0", date(2019, 1, 1), "ano"),
        (2019, date(2019, 1, 1), "ano"),
    ],
)
def test_formatos_aceitos_definem_a_precisao(texto, data, precisao):
    assert datas_plantio.interpretar(texto) == (data, precisao)


@pytest.mark.parametrize("vazio", [None, "", "  "])
def test_vazio_nao_e_erro(vazio):
    assert datas_plantio.interpretar(vazio) is None


@pytest.mark.parametrize(
    ("texto", "trecho"),
    [
        ("ontem", "não reconhecida"),
        ("31/02/2019", "inexistente"),
        ("13/2019", "inexistente"),
        ("1700", "anterior a 1800"),
        ("2999", "futuro"),
        ("01/01/2999", "futuro"),
    ],
)
def test_data_invalida_traz_motivo(texto, trecho):
    with pytest.raises(ValueError, match=trecho):
        datas_plantio.interpretar(texto)


def test_texto_da_data_segue_a_precisao():
    assert datas_plantio.texto_da_data(date(2019, 3, 5), "dia") == "05/03/2019"
    assert datas_plantio.texto_da_data(date(2019, 3, 1), "mes") == "03/2019"
    assert datas_plantio.texto_da_data(date(2019, 1, 1), "ano") == "2019"
    assert datas_plantio.texto_da_data(date(2019, 1, 1), "estimada") == "c. 2019"
    assert datas_plantio.texto_da_data(None, "") == ""


# --- Importação -----------------------------------------------------------------------------


def _com_plantio(cliente, conteudo, **campos):
    return enviar(cliente, conteudo, campo_data_plantio="plantio", **campos)


def test_importacao_le_a_data_e_a_precisao_de_cada_linha(cliente, revisor):
    csv = CABECALHO + (
        "P1;-3,755;-38,555;05/03/2019\n"
        "P2;-3,756;-38,556;03/2019\n"
        "P3;-3,757;-38,557;2019\n"
        "P4;-3,758;-38,558;\n"
    )
    r = _com_plantio(cliente.como(revisor), csv)
    assert r.status_code == 201, r.json()
    lote = r.json()
    dados = {x["indice"]: x["dados"] for x in lote["linhas"]}
    assert (dados[1]["data_plantio"], dados[1]["data_plantio_precisao"]) == ("2019-03-05", "dia")
    assert (dados[2]["data_plantio"], dados[2]["data_plantio_precisao"]) == ("2019-03-01", "mes")
    assert (dados[3]["data_plantio"], dados[3]["data_plantio_precisao"]) == ("2019-01-01", "ano")
    assert "data_plantio" not in dados[4]

    assert cliente.post(f"{URL}/{lote['id']}/confirmar").status_code == 200
    a = Arvore.objects.get(identificadores__valor="P2")
    assert (a.data_plantio, a.data_plantio_precisao) == (date(2019, 3, 1), "mes")
    assert a.data_plantio_fonte == "importação: Inventário 2019"
    sem = Arvore.objects.get(identificadores__valor="P4")
    assert sem.data_plantio is None and sem.data_plantio_precisao == ""


def test_data_invalida_recusa_so_a_linha_com_o_motivo(cliente, revisor):
    csv = CABECALHO + "P1;-3,755;-38,555;31/02/2019\nP2;-3,756;-38,556;2019\n"
    lote = _com_plantio(cliente.como(revisor), csv).json()
    assert any("inexistente" in e for e in lote["linhas"][0]["erros"])
    assert lote["linhas"][1]["erros"] == [] and lote["linhas_validas"] == 1


def test_sem_mapear_a_coluna_a_data_e_ignorada(cliente, revisor):
    lote = enviar(cliente.como(revisor), CABECALHO + "P1;-3,755;-38,555;2019\n").json()
    assert "data_plantio" not in lote["linhas"][0]["dados"]


def test_modelo_de_mapeamento_guarda_a_coluna_da_data(cliente, revisor):
    r = cliente.como(revisor).post(
        "/api/v1/modelos-importacao",
        {
            "nome": "Com data",
            "fonte": "Inventário 2019",
            "mapeamento": {"latitude": "lat", "longitude": "lon", "data_plantio": "plantio"},
        },
        format="json",
    )
    assert r.status_code == 201, r.json()
    assert r.json()["mapeamento"]["data_plantio"] == "plantio"


BASE = CABECALHO + "P1;-3,755;-38,555;2018\nP2;-3,756;-38,556;03/2019\n"


@pytest.fixture
def base(cliente, revisor):
    c = cliente.como(revisor)
    lote = _com_plantio(c, BASE).json()
    assert c.post(f"{URL}/{lote['id']}/confirmar").status_code == 200
    return c


def test_modo_atualizar_mostra_a_diferenca_da_data_e_aplica(base):
    lote = _com_plantio(
        base, CABECALHO + "P1;-3,755;-38,555;12/06/2018\nP2;-3,756;-38,556;03/2019\n"
    ).json()
    p1 = linha(lote, 1)["existente"]["diferencas"]
    assert [(d["campo"], d["antigo"], d["novo"]) for d in p1] == [
        ("data_plantio", "2018", "12/06/2018")
    ]
    assert linha(lote, 2)["existente"]["diferencas"] == []  # mesma data e precisão

    r = base.post(f"{URL}/{lote['id']}/confirmar", {"modo": "atualizar"}, format="json")
    assert r.status_code == 200, r.json()
    assert r.json()["linhas_atualizadas"] == 1
    a1 = Arvore.objects.get(identificadores__valor="P1")
    assert (a1.data_plantio, a1.data_plantio_precisao) == (date(2018, 6, 12), "dia")


def test_importacao_nao_troca_data_informada_por_pessoa(base):
    a1 = Arvore.objects.get(identificadores__valor="P1")
    a1.data_plantio, a1.data_plantio_precisao = date(2015, 1, 1), "ano"
    a1.data_plantio_fonte = "informada em campo"
    a1.save()
    lote = _com_plantio(base, CABECALHO + "P1;-3,755;-38,555;2018\n").json()
    existente = linha(lote, 1)["existente"]
    assert existente["diferencas"] == []
    assert any("Data de plantio mantida" in a for a in linha(lote, 1)["avisos"])


def test_importacao_preenche_data_estimada_pela_deteccao(base):
    a1 = Arvore.objects.get(identificadores__valor="P1")
    a1.data_plantio_precisao, a1.data_plantio_fonte = "estimada", "estimada pela detecção"
    a1.save()
    lote = _com_plantio(base, CABECALHO + "P1;-3,755;-38,555;2018\n").json()
    assert linha(lote, 1)["existente"]["diferencas"] == [
        {"campo": "data_plantio", "rotulo": "Data de plantio", "antigo": "c. 2018", "novo": "2018"}
    ]


def test_atualizacao_da_data_fica_na_auditoria(base, cliente, admin):
    lote = _com_plantio(base, CABECALHO + "P1;-3,755;-38,555;2017\n").json()
    base.post(f"{URL}/{lote['id']}/confirmar", {"modo": "atualizar"}, format="json")
    a1 = Arvore.objects.get(identificadores__valor="P1")
    r = cliente.como(admin).get("/api/v1/admin/auditoria", {"objeto": str(a1.id)})
    assert r.status_code == 200
    eventos = eventos_de(r.json())
    assert any("data_plantio" in str(e) for e in eventos)


# --- Edição pela API --------------------------------------------------------------------------


def test_edicao_normaliza_mes_e_ano_para_o_inicio_do_periodo(cliente, tecnico_a):
    c = cliente.como(tecnico_a)
    a = c.post("/api/v1/arvores", {"localizacao": PONTO_A}, format="json").json()
    r = c.patch(
        f"/api/v1/arvores/{a['id']}",
        {"data_plantio": "2019-07-23", "data_plantio_precisao": "ano"},
        format="json",
    )
    assert r.status_code == 200, r.json()
    corpo = r.json()
    assert (corpo["data_plantio"], corpo["data_plantio_precisao"]) == ("2019-01-01", "ano")
    assert corpo["data_plantio_fonte"] == "inventário"

    r = c.patch(
        f"/api/v1/arvores/{a['id']}",
        {"data_plantio": "2019-07-23", "data_plantio_precisao": "mes"},
        format="json",
    )
    assert r.json()["data_plantio"] == "2019-07-01"


def test_edicao_sem_precisao_assume_dia_e_limpar_apaga_tudo(cliente, tecnico_a):
    c = cliente.como(tecnico_a)
    a = c.post(
        "/api/v1/arvores", {"localizacao": PONTO_A, "data_plantio": "2020-02-10"}, format="json"
    )
    assert a.status_code == 201, a.json()
    assert a.json()["data_plantio_precisao"] == "dia"
    r = c.patch(f"/api/v1/arvores/{a.json()['id']}", {"data_plantio": None}, format="json")
    assert r.status_code == 200
    assert r.json()["data_plantio"] is None
    assert (r.json()["data_plantio_precisao"], r.json()["data_plantio_fonte"]) == ("", "")


def test_edicao_recusa_data_no_futuro_e_fonte_desconhecida(cliente, tecnico_a):
    c = cliente.como(tecnico_a)
    amanha = (timezone.localdate() + timedelta(days=1)).isoformat()
    r = c.post("/api/v1/arvores", {"localizacao": PONTO_A, "data_plantio": amanha}, format="json")
    assert r.status_code == 400 and "data_plantio" in r.json()
    r = c.post(
        "/api/v1/arvores",
        {"localizacao": PONTO_A, "data_plantio": "2020-02-10", "data_plantio_fonte": "chute"},
        format="json",
    )
    assert r.status_code == 400 and "data_plantio_fonte" in r.json()
    r = c.post(
        "/api/v1/arvores",
        {
            "localizacao": PONTO_A,
            "data_plantio": "2020-02-10",
            "data_plantio_fonte": "informada em campo",
        },
        format="json",
    )
    assert r.status_code == 201 and r.json()["data_plantio_fonte"] == "informada em campo"


# --- Contrato da detecção ---------------------------------------------------------------------


def test_contrato_aceita_ano_estimado_opcional():
    assert validar_deteccao(det())["data_plantio_estimada"] is None
    assert validar_deteccao(det(data_plantio_estimada=2018))["data_plantio_estimada"] == 2018
    assert validar_deteccao(det(data_plantio_estimada="2018"))["data_plantio_estimada"] == 2018


@pytest.mark.parametrize("ano", [1850, 2999, "abc", 2018.5, True])
def test_contrato_recusa_ano_estimado_invalido(ano):
    with pytest.raises(RecusaDeteccao, match="data_plantio_estimada"):
        validar_deteccao(det(data_plantio_estimada=ano))


def test_deteccao_nova_grava_data_estimada_com_precisao_estimada(envio):  # noqa: F811
    enviar_deteccao(envio, [det(data_plantio_estimada=2018)])
    a = Arvore.objects.get()
    assert (a.data_plantio, a.data_plantio_precisao) == (date(2018, 1, 1), "estimada")
    assert a.data_plantio_fonte == "estimada pela detecção"


def test_deteccao_sem_ano_nao_poe_data(envio):  # noqa: F811
    enviar_deteccao(envio, [det()])
    assert Arvore.objects.get().data_plantio is None


def test_passagem_nova_preenche_so_arvore_sem_data_e_refina_estimativa(envio):  # noqa: F811
    ponto = Point(PONTO_A["longitude"], PONTO_A["latitude"], srid=4326)
    sem = Arvore.objects.create(geom=ponto, origem_registro="web", localizacao_origem="gps_campo")
    enviar_deteccao(envio, [det(data_plantio_estimada=2015)])
    sem.refresh_from_db()
    assert (sem.data_plantio, sem.data_plantio_precisao) == (date(2015, 1, 1), "estimada")
    # Nova passagem: a estimativa da própria detecção pode mudar.
    enviar_deteccao(envio, [det("d2", data_plantio_estimada=2016)])
    sem.refresh_from_db()
    assert sem.data_plantio == date(2016, 1, 1)
    # Data informada por pessoa nunca é trocada.
    Arvore.objects.filter(pk=sem.pk).update(
        data_plantio=date(2012, 5, 5),
        data_plantio_precisao="dia",
        data_plantio_fonte="informada em campo",
    )
    enviar_deteccao(envio, [det("d3", data_plantio_estimada=2019)])
    sem.refresh_from_db()
    assert (sem.data_plantio, sem.data_plantio_fonte) == (
        date(2012, 5, 5),
        "informada em campo",
    )


def test_rastreamento_usa_a_mediana_dos_anos(envio):  # noqa: F811
    enviar_deteccao(
        envio,
        [
            det("a", id_rastreamento="t1", data_plantio_estimada=2010),
            det("b", id_rastreamento="t1", data_plantio_estimada=2014),
            det("c", id_rastreamento="t1", data_plantio_estimada=2012),
        ],
    )
    assert Arvore.objects.get().data_plantio == date(2012, 1, 1)


def test_pacote_plano_traz_o_ano_estimado():
    from itree.deteccao.contrato import deteccao_de_registro

    bruta = deteccao_de_registro(
        {"id_deteccao": "x", "__lon": -38.5, "__lat": -3.7, "data_plantio_estimada": 2018}
    )
    assert bruta["data_plantio_estimada"] == 2018


# --- Linha do tempo ---------------------------------------------------------------------------


def _plantada(ponto=PONTO_A, cadastrada_ha=100, plantada_em=None, precisao="dia"):
    a = _arvore(ponto, cadastrada_ha=cadastrada_ha)
    Arvore.objects.filter(pk=a.pk).update(
        data_plantio=plantada_em, data_plantio_precisao=precisao if plantada_em else ""
    )
    return a


def _dia(dias):
    return timezone.localdate() - timedelta(days=dias)


def test_situacao_usa_a_data_de_plantio_quando_existe(cliente, revisor):
    # Cadastrada há 100 dias, mas plantada há 400: já existia 200 dias atrás.
    _plantada(cadastrada_ha=100, plantada_em=_dia(400))
    r = _situacao(cliente, revisor, ate=_mes(200))
    assert r["arvores"] == 1 and r["arvores_com_data_plantio"] == 1


def test_sem_data_de_plantio_vale_o_cadastro_como_antes(cliente, revisor):
    _plantada(cadastrada_ha=100)
    assert _situacao(cliente, revisor, ate=_mes(200))["arvores"] == 0
    r = _situacao(cliente, revisor, ate=_mes(50))
    assert (r["arvores"], r["arvores_com_data_plantio"]) == (1, 0)


def test_data_de_plantio_posterior_ao_cadastro_adia_a_arvore(cliente, revisor):
    # Cadastrada há 300 dias, plantada há 50: no mês de 200 dias atrás ainda não existia.
    _plantada(cadastrada_ha=300, plantada_em=_dia(50))
    assert _situacao(cliente, revisor, ate=_mes(200))["arvores"] == 0
    assert _situacao(cliente, revisor, ate=_mes(0))["arvores"] == 1


def test_contagens_separam_as_que_usam_plantio_das_que_usam_cadastro(cliente, revisor):
    _plantada(cadastrada_ha=100, plantada_em=_dia(400))
    _plantada(cadastrada_ha=100)
    _plantada(cadastrada_ha=100, plantada_em=_dia(300), precisao="ano")
    r = _situacao(cliente, revisor, ate=_mes(0))
    assert (r["arvores"], r["arvores_com_data_plantio"]) == (3, 2)


def test_ano_sem_dia_vale_pelo_inicio_do_ano(cliente, revisor):
    hoje = timezone.localdate()
    _plantada(cadastrada_ha=10, plantada_em=date(hoje.year, 1, 1), precisao="ano")
    # No fim de dezembro do ano anterior ela ainda não existia; em janeiro deste ano, sim.
    assert _situacao(cliente, revisor, ate=f"{hoje.year - 1}-12")["arvores"] == 0
    assert _situacao(cliente, revisor, ate=f"{hoje.year}-01")["arvores"] == 1


def test_primeiro_dia_do_mes_conta_no_mes_pelo_fuso_local(cliente, revisor):
    hoje = timezone.localdate()
    _plantada(cadastrada_ha=10, plantada_em=date(hoje.year, 3, 1), precisao="mes")
    assert _situacao(cliente, revisor, ate=f"{hoje.year}-02")["arvores"] == 0
    assert _situacao(cliente, revisor, ate=f"{hoje.year}-03")["arvores"] == 1


def test_intervalo_usa_a_data_de_plantio(cliente, revisor):
    _plantada(cadastrada_ha=10, plantada_em=_dia(400))  # plantada antes do intervalo
    _plantada(cadastrada_ha=300, plantada_em=_dia(60))  # plantada dentro dele
    r = _situacao(cliente, revisor, desde=_mes(100), ate=_mes(0))
    assert r["arvores"] == 1


def test_tile_usa_a_data_de_plantio(cliente, revisor):
    _plantada(cadastrada_ha=100, plantada_em=_dia(400))
    lon, lat = PONTO_A["longitude"], PONTO_A["latitude"]
    assert len(_tile_arvores(cliente, revisor, lon, lat, ate=_mes(200))) == 1


def test_serie_temporal_conta_pelo_plantio_ou_pelo_cadastro(cliente, revisor):
    _plantada(cadastrada_ha=10, plantada_em=date(2020, 5, 20), precisao="dia")
    _plantada(cadastrada_ha=10)
    r = cliente.como(revisor).get("/api/v1/mapa/serie-temporal").json()
    por_mes = {m["mes"]: m["arvores"] for m in r["meses"]}
    assert r["primeiro_mes"] == "2020-05" and por_mes["2020-05"] == 1
    assert sum(por_mes.values()) == 2
