"""Árvores mapeadas pela SEFIN: download paginado, conferências, descartes e troca por edição.

Dados **sintéticos**, só para teste: os pontos e as respostas do WFS são inventados. Nenhum teste
usa a rede.
"""

import gzip
import json
from datetime import date
from urllib.parse import parse_qs, urlsplit

import pytest
import responses
from django.contrib.gis.geos import Point
from django.core.management import call_command
from django.core.management.base import CommandError

from itree.conectores import seguranca
from itree.deteccao.models import Observacao, SinalRemocao
from itree.inventario.models import Arvore
from itree.levantamentos import importacao
from itree.levantamentos.models import LevantamentoArvores, PontoLevantado

from .conftest import PONTO_A, PONTO_B

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _rede_controlada(monkeypatch):
    monkeypatch.setattr(seguranca, "_resolver", lambda host: ["200.17.1.1"])
    monkeypatch.setattr(seguranca, "_por_proxy", lambda url: False)
    monkeypatch.setattr(importacao, "PAUSA_S", 0)
    monkeypatch.setattr(importacao, "TAMANHO_PAGINA", 2)


def utm(longitude, latitude):
    p = Point(longitude, latitude, srid=4326).transform(31984, clone=True)
    return [round(p.x, 3), round(p.y, 3)]


A = utm(**PONTO_A)
B = utm(**PONTO_B)


def feicao(n, coordenadas=A, edicao="2023", geometria=...):
    camada = importacao.EDICOES[edicao].camada.split(":")[1]
    if geometria is ...:
        geometria = {"type": "Point", "coordinates": coordenadas}
    return {
        "type": "Feature",
        "id": f"{camada}.{n}",
        "geometry": geometria,
        "properties": {"CLASSE": "ARVORE_SINTETICA"},
    }


def pagina(feicoes, total):
    return {
        "type": "FeatureCollection",
        "numberMatched": total,
        "numberReturned": len(feicoes),
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::31984"}},
        "features": feicoes,
    }


def servir(mock, feicoes, total=None):
    """WFS simulado: cada pedido devolve a fatia de ``startIndex`` e ``count``."""
    total = len(feicoes) if total is None else total

    def responder(pedido):
        q = parse_qs(urlsplit(pedido.url).query)
        inicio, n = int(q["startIndex"][0]), int(q["count"][0])
        return 200, {}, json.dumps(pagina(feicoes[inicio : inicio + n], total))

    mock.add_callback(responses.GET, importacao.URL_WFS, callback=responder)


def importar(edicao="2023", **opts):
    call_command("importar_arvores_sefin", edicao=edicao, **opts)


def importar_feicoes(feicoes, edicao="2023", total=None, **opts):
    with responses.RequestsMock() as mock:
        servir(mock, feicoes, total)
        importar(edicao, **opts)


def ids(edicao):
    return set(
        PontoLevantado.objects.filter(levantamento__edicao=edicao).values_list(
            "id_fonte", flat=True
        )
    )


def test_pagina_ate_a_ultima_incompleta_e_registra_a_execucao(territorios, tmp_path):
    destino = tmp_path / "a.jsonl.gz"
    with responses.RequestsMock() as mock:
        servir(mock, [feicao(n) for n in range(5)])
        importar(salvar_em=str(destino))
        pedidos = [parse_qs(urlsplit(c.request.url).query) for c in mock.calls]
    assert [p["startIndex"][0] for p in pedidos] == ["0", "2", "4"]
    assert pedidos[0]["srsName"] == ["EPSG:31984"]
    assert pedidos[0]["outputFormat"] == ["application/json"]
    assert "sortBy" not in pedidos[0]
    assert PontoLevantado.objects.count() == 5
    lev = LevantamentoArvores.objects.get()
    assert (lev.edicao, lev.informadas_pela_fonte, lev.lidas, lev.importadas) == ("2023", 5, 5, 5)
    assert lev.camada == "AEROLEVANTAMENTO:ARVORES_ISOLADAS_2023"
    assert lev.licenca == "não declarada"
    assert lev.data_referencia == date(2023, 7, 1)
    assert lev.fonte_url.startswith(importacao.URL_WFS)
    assert "SEFIN" in lev.fonte
    assert len(lev.arquivo_sha256) == 64
    assert lev.duracao_s >= 0
    assert lev.metadados["versao_wfs"] == "2.0.0"
    assert "31984" in lev.metadados["src_original"]
    assert "julho" in lev.metadados["datas_dos_voos"]
    with gzip.open(destino, "rt") as f:
        linhas = [json.loads(linha) for linha in f]
    assert linhas[1] == ["ARVORES_ISOLADAS_2023.0", "ARVORE_SINTETICA", *A]
    assert len(linhas) == 6


def test_converte_para_wgs84_e_resolve_o_bairro(territorios):
    importar_feicoes([feicao(1, A), feicao(2, B)])
    a, b = PontoLevantado.objects.order_by("id_fonte")
    assert a.geom.srid == 4326
    assert a.geom.x == pytest.approx(PONTO_A["longitude"], abs=1e-6)
    assert a.geom.y == pytest.approx(PONTO_A["latitude"], abs=1e-6)
    assert (a.bairro, b.bairro) == (territorios["a"], territorios["b"])


def test_descartes_contados_e_a_soma_fecha(territorios, capsys):
    importar_feicoes(
        [
            feicao(1),
            feicao(2, geometria=None),
            feicao(3, ["abc", 9_586_000]),
            feicao(4, [5, 5]),
            feicao(5, geometria={"type": "Polygon", "coordinates": []}),
            feicao(6, utm(-39.5, -4.5)),
        ]
    )
    lev = LevantamentoArvores.objects.get()
    assert (lev.sem_geometria, lev.coordenada_invalida, lev.fora_do_municipio) == (1, 3, 1)
    assert lev.lidas == lev.importadas + 5 == 6
    saida = capsys.readouterr().out
    assert "3 ponto(s) descartado(s) com coordenada inválida" in saida


def sem_mudanca(funcao, mensagem):
    antes = (LevantamentoArvores.objects.count(), ids("2016"), ids("2023"))
    with pytest.raises(CommandError, match=mensagem):
        funcao()
    assert (LevantamentoArvores.objects.count(), ids("2016"), ids("2023")) == antes


@pytest.mark.parametrize("informado", [4, 2])
def test_total_diferente_do_informado_aborta(territorios, informado):
    # A fonte tem 3 feições e diz 4 (falta uma) ou 2 (a última página traz uma a mais).
    importar_feicoes([feicao(9)])

    def baixar():
        with responses.RequestsMock() as mock:
            mock.get(importacao.URL_WFS, json=pagina([feicao(1), feicao(2)], informado))
            if informado == 4:
                mock.get(importacao.URL_WFS, json=pagina([feicao(3)], informado))
                mock.get(importacao.URL_WFS, json=pagina([], informado))
            else:
                mock.replace(
                    responses.GET,
                    importacao.URL_WFS,
                    json=pagina([feicao(1), feicao(2), feicao(3)], informado),
                )
            importar()

    sem_mudanca(baixar, "Total recebido")


def test_number_matched_que_muda_entre_paginas_aborta(territorios):
    def baixar():
        with responses.RequestsMock() as mock:
            mock.get(importacao.URL_WFS, json=pagina([feicao(1), feicao(2)], 4))
            mock.get(importacao.URL_WFS, json=pagina([feicao(3), feicao(4)], 5))
            importar()

    sem_mudanca(baixar, "numberMatched mudou")


def test_id_repetido_aborta(territorios):
    sem_mudanca(lambda: importar_feicoes([feicao(1), feicao(2), feicao(1)]), "repetido")


@pytest.mark.parametrize(
    ("resposta", "mensagem"),
    [
        ({"status": 500}, "código 500"),
        (
            {
                "body": "<ows:ExceptionReport><ows:ExceptionText>camada ausente"
                "</ows:ExceptionText></ows:ExceptionReport>",
                "content_type": "application/xml",
            },
            "camada ausente",
        ),
    ],
)
def test_pagina_que_falha_apos_as_tentativas_aborta(territorios, resposta, mensagem, tmp_path):
    importar_feicoes([feicao(9)])
    destino = tmp_path / "a.jsonl.gz"
    destino.write_bytes(b"arquivo anterior")

    def baixar():
        with responses.RequestsMock() as mock:
            mock.get(importacao.URL_WFS, json=pagina([feicao(1), feicao(2)], 3))
            mock.get(importacao.URL_WFS, **resposta)
            try:
                importar(salvar_em=str(destino))
            finally:
                assert len(mock.calls) == 1 + importacao.TENTATIVAS

    sem_mudanca(baixar, mensagem)
    assert destino.read_bytes() == b"arquivo anterior"
    assert list(tmp_path.iterdir()) == [destino]


def test_falha_passageira_e_superada_pela_nova_tentativa(territorios):
    with responses.RequestsMock() as mock:
        mock.get(importacao.URL_WFS, status=503)
        mock.get(importacao.URL_WFS, json=pagina([feicao(1)], 1))
        importar()
    assert PontoLevantado.objects.count() == 1


def test_reimportar_uma_edicao_preserva_a_outra(territorios):
    importar_feicoes([feicao(1, edicao="2016"), feicao(2, edicao="2016")], "2016")
    importar_feicoes([feicao(1), feicao(2), feicao(3)])
    importar_feicoes([feicao(7, edicao="2016")], "2016")
    assert ids("2016") == {"arvore_2016.7"}
    assert len(ids("2023")) == 3
    assert LevantamentoArvores.objects.count() == 3
    assert LevantamentoArvores.objects.filter(edicao="2016").first().data_referencia == date(
        2016, 12, 20
    )


def test_falha_no_meio_da_carga_preserva_os_pontos_anteriores(territorios, monkeypatch):
    importar_feicoes([feicao(9)])
    monkeypatch.setattr(importacao, "LOTE_BULK", 1)
    original = PontoLevantado.objects.bulk_create
    chamadas = []

    def falhar_no_segundo(bloco, **kw):
        chamadas.append(1)
        if len(chamadas) == 2:
            raise RuntimeError("falha simulada")
        return original(bloco, **kw)

    monkeypatch.setattr(PontoLevantado.objects, "bulk_create", falhar_no_segundo)
    with pytest.raises(RuntimeError):
        importar_feicoes([feicao(1), feicao(2)])
    assert ids("2023") == {"ARVORES_ISOLADAS_2023.9"}
    assert LevantamentoArvores.objects.count() == 1


def test_sem_nenhum_ponto_valido_a_edicao_anterior_fica(territorios):
    importar_feicoes([feicao(9)])
    sem_mudanca(lambda: importar_feicoes([feicao(1, geometria=None)]), "Nenhum ponto válido")


def test_arquivo_importa_sem_rede(territorios, tmp_path):
    destino = tmp_path / "a.jsonl.gz"
    importar_feicoes([feicao(1), feicao(2)], salvar_em=str(destino))
    PontoLevantado.objects.all().delete()
    with responses.RequestsMock():  # qualquer pedido falharia
        importar(arquivo=str(destino))
    assert PontoLevantado.objects.count() == 2
    primeiro, ultimo = LevantamentoArvores.objects.order_by("ingerido_em")
    assert ultimo.arquivo_sha256 == primeiro.arquivo_sha256


def test_arquivo_de_outra_edicao_truncado_ou_inexistente(territorios, tmp_path):
    destino = tmp_path / "a.jsonl.gz"
    importar_feicoes([feicao(1), feicao(2), feicao(3)], salvar_em=str(destino))
    sem_mudanca(lambda: importar("2016", arquivo=str(destino)), "edição 2023")
    curto = tmp_path / "curto.jsonl.gz"
    with gzip.open(destino, "rt") as f, gzip.open(curto, "wt") as g:
        g.writelines(f.readlines()[:-1])
    sem_mudanca(lambda: importar(arquivo=str(curto)), "Total recebido")
    cortado = tmp_path / "cortado.jsonl.gz"
    cortado.write_bytes(destino.read_bytes()[:-12])
    sem_mudanca(lambda: importar(arquivo=str(cortado)), "ilegível")
    sem_mudanca(lambda: importar(arquivo=str(tmp_path / "x")), "não encontrado")


@pytest.mark.parametrize(
    "url",
    ["https://exemplo.com/geoserver/ows", f"http://{importacao.HOST}/geoserver/ows"],
)
def test_host_nao_permitido_e_http_sao_recusados(monkeypatch, url):
    monkeypatch.setattr(importacao, "URL_WFS", url)
    with responses.RequestsMock() as mock:
        with pytest.raises(CommandError, match="não está na lista|HTTPS"):
            importar()
        assert len(mock.calls) == 0


def test_redirecionamento_para_outro_host_e_recusado():
    with responses.RequestsMock() as mock:
        mock.get(importacao.URL_WFS, status=302, headers={"Location": "https://exemplo.com/x"})
        with pytest.raises(CommandError, match="exemplo.com não está na lista"):
            importar()
        assert all(urlsplit(c.request.url).hostname == importacao.HOST for c in mock.calls)


def test_nao_cria_arvore_e_os_indicadores_ficam_iguais(cliente, gestor_municipal, territorios):
    Arvore.objects.create(geom=Point(PONTO_A["longitude"], PONTO_A["latitude"], srid=4326))
    contar = lambda: (  # noqa: E731
        Arvore.objects.count(),
        list(Arvore.objects.values_list("atualizado_em", flat=True)),
        Observacao.objects.count(),
        SinalRemocao.objects.count(),
    )

    def painel():
        resposta = cliente.como(gestor_municipal).get("/api/v1/indicadores/painel")
        assert resposta.status_code == 200
        corpo = resposta.json()
        corpo.pop("calculado_em")
        return corpo

    antes, indicadores = contar(), painel()
    importar_feicoes([feicao(1), feicao(2)])
    assert PontoLevantado.objects.count() == 2
    assert contar() == antes
    assert painel() == indicadores
