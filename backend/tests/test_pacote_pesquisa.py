"""Pacote de dados para pesquisa: conteúdo do ZIP, hashes, privacidade, escopo, recortes,
contagem, segundo plano, expiração e auditoria."""

import hashlib
import io
import json
import re
import sqlite3
import zipfile
from datetime import date, timedelta

import pytest
import yaml
from django.contrib.gis.gdal import DataSource
from django.contrib.gis.geos import GEOSGeometry, Point, Polygon
from django.utils import timezone

from itree.areas_verdes.models import AreaVerde
from itree.contas.models import Usuario
from itree.core import armazenamento
from itree.deteccao.models import LoteDeteccao, Observacao
from itree.evidencias.models import Evidencia
from itree.iluminacao.models import LoteIluminacao, PontoIluminacao
from itree.imoveis.models import Edificacao, LoteEdificacoes
from itree.indicadores.models import IndicadorTerritorialExterno, ResultadoRegra330300
from itree.inventario.models import Arvore, Especie, Medida
from itree.ocorrencias.models import Ocorrencia, TipoOcorrencia
from itree.relatorios import tasks
from itree.relatorios.models import EstadoPacote, Exportacao, PacotePesquisa
from itree.relatorios.pacote import montagem
from itree.relatorios.pacote.camadas import CAMADAS

from .conftest import PONTO_A, PONTO_B, com_escopo, criar_territorio, criar_usuario, quadrado
from .test_galeria_miniaturas import s3 as _armazenamento  # noqa: F401 (S3 simulado)

pytestmark = pytest.mark.django_db


@pytest.fixture
def s3(request):
    return request.getfixturevalue("_armazenamento")


URL = "/api/v1/exportacoes/pacote"
EMAIL_SEMEADO = "fulano.denunciante@exemplo.com.br"
TELEFONE_SEMEADO = "85 99999-1111"
NOME_SEMEADO = "Maria Sentinela dos Santos"


def ponto(p, dx=0.0, dy=0.0) -> Point:
    return Point(p["longitude"] + dx, p["latitude"] + dy, srid=4326)


def _com_nome(usuario, nome):
    usuario.nome = nome
    usuario.save(update_fields=["nome"])
    return usuario


@pytest.fixture
def pessoas(territorios):
    """Gestora com escopo municipal e gestor só do bairro A; ambos com nome e e-mail semeados."""
    municipal = com_escopo(
        _com_nome(criar_usuario("gestora.municipal@itree.teste", ["gestor"]), NOME_SEMEADO),
        territorios["municipio"],
    )
    do_bairro_a = com_escopo(
        _com_nome(criar_usuario("gestor.bairro.a@itree.teste", ["gestor"]), "Joao Sentinela Lima"),
        territorios["a"],
    )
    return {"municipal": municipal, "a": do_bairro_a}


@pytest.fixture
def cenario(territorios, pessoas):
    """Árvores, ocorrência, detecção, áreas verdes, iluminação, edificação e indicadores."""
    a, b = territorios["a"], territorios["b"]
    autor = pessoas["municipal"]
    especie = Especie.objects.create(
        nome_cientifico="Licania tomentosa", familia="Chrysobalanaceae", nomes_comuns=["oiti"]
    )

    def arvore(p, dx=0.0, **extras):
        dados = {"origem_registro": "web", "localizacao_origem": "gps_campo", **extras}
        return Arvore.objects.create(
            geom=ponto(p, dx),
            criado_por=autor,
            observacoes=f"Vista por {NOME_SEMEADO}, {EMAIL_SEMEADO}",
            **dados,
        )

    a1 = arvore(
        PONTO_A,
        especie=especie,
        especie_estado="confirmada",
        condicao_aparente="boa",
        data_plantio=date(2019, 1, 1),
        data_plantio_precisao="ano",
        data_plantio_fonte="inventário",
    )
    a2 = arvore(
        PONTO_A,
        -0.002,
        origem_registro="deteccao_video",
        confirmada=False,
        confianca=0.7,
    )
    a3 = arvore(PONTO_A, -0.004, confirmada=True)
    b1 = arvore(PONTO_B)
    arvore(PONTO_A, -0.006, situacao="excluida")
    Arvore.objects.create(origem_registro="web", geom=ponto(PONTO_A, -0.007))  # sem origem
    medida = dict(arvore=a1, unidade="m", metodo="trena", origem="medido", responsavel=autor)
    Medida.objects.create(tipo="altura", valor=5, data_medicao=date(2025, 1, 1), **medida)
    Medida.objects.create(tipo="altura", valor=8.5, data_medicao=date(2026, 5, 1), **medida)
    Medida.objects.create(
        tipo="altura", valor=20, data_medicao=date(2026, 6, 1), aplicada=False, **medida
    )
    Evidencia.objects.create(
        chave="fotos/1.jpg",
        nome_original="foto.jpg",
        tipo_conteudo="image/jpeg",
        tamanho=10,
        enviada_por=autor,
        arvore=a1,
        estado="disponivel",
    )
    tipo = TipoOcorrencia.objects.create(nome="Queda de galho")
    ocorrencia = Ocorrencia.objects.create(
        tipo=tipo,
        geom=ponto(PONTO_A, -0.001),
        arvore=a1,
        descricao=f"Ligar para {NOME_SEMEADO}: {EMAIL_SEMEADO}, {TELEFONE_SEMEADO}",
        origem="web",
        registrada_por=autor,
        responsavel=autor,
    )
    lote = LoteDeteccao.objects.create(
        id_externo="L1",
        projeto_origem="deteccao-arvores",
        versao_modelo="v1.0",
        sensor="video_rua",
        capturado_em=date(2026, 11, 20),
        canal="api",
        enviado_por=autor,
    )
    Observacao.objects.create(
        arvore=a2,
        lote=lote,
        id_deteccao="d1",
        sensor="video_rua",
        resultado="criou",
        confianca=0.7,
        capturada_em=date(2026, 11, 20),
        geom=a2.geom,
        incerteza_m=1.5,
    )
    agora = timezone.now()
    AreaVerde.objects.create(
        tipo="praca",
        nome='=HYPERLINK("http://x")',
        geom=quadrado(-38.559, -3.759, 0.002),
        fonte="Prefeitura de Fortaleza, URBFOR",
        fonte_url="https://dados.fortaleza.ce.gov.br/praca",
        licenca="",
        data_referencia=date(2024, 2, 1),
        ingerido_em=agora,
    )
    ponto_a = PontoIluminacao.objects.create(
        codigo="P1",
        bairro=a,
        geom=ponto(PONTO_A, -0.003),
        bairro_fonte="BAIRRO A",
        logradouro="Rua das Flores",
        lampadas=[
            {"tipo": "LED", "potencia_nominal_w": 100},
            {"tipo": "LED", "potencia_nominal_w": 50},
        ],
        lote=LoteIluminacao.objects.create(
            fonte="Prefeitura de Fortaleza, SEINF",
            licenca="cc-by-sa",
            data_referencia=date(2022, 11, 16),
            ingerido_em=agora,
        ),
    )
    lote_edif = LoteEdificacoes.objects.create(
        fonte="open_buildings",
        fonte_texto="Google Open Buildings v3",
        licenca="CC BY 4.0",
        ingerido_em=agora,
    )
    centro = ponto(PONTO_A, -0.005)
    Edificacao.objects.create(
        lote=lote_edif,
        fonte="open_buildings",
        geom=Polygon.from_bbox(
            (centro.x - 0.0001, centro.y - 0.0001, centro.x + 0.0001, centro.y + 0.0001)
        ),
        centro=centro,
        area_m2=120.5,
        bairro=a,
    )
    for bairro, populacao in ((a, 1000), (b, 2000)):
        IndicadorTerritorialExterno.objects.create(
            territorio=bairro,
            indicador="populacao_censo",
            valor=populacao,
            numerador=populacao,
            unidade="pessoas",
            fonte="IBGE, Censo Demográfico 2022",
            fonte_url="https://ftp.ibge.gov.br/Censos/",
            licenca="",
            data_referencia=date(2022, 8, 1),
            ingerido_em=agora,
            definicao="Pessoas residentes no bairro.",
            metodo="Agregados por bairro do Censo.",
            versao="20260520",
        )
    ResultadoRegra330300.objects.create(
        bairro=a,
        data=date(2026, 11, 1),
        contagem="todas",
        base_edificacoes="todas",
        edificacoes=100,
        com_3_arvores=40,
        pixels_vegetacao=30,
        pixels_medidos=100,
        perto_de_area_verde=50,
        calculado_em=agora,
    )
    return {"a1": a1, "a2": a2, "a3": a3, "b1": b1, "ocorrencia": ocorrencia, "ponto": ponto_a}


@pytest.fixture(autouse=True)
def fila(monkeypatch):
    enfileiradas: list[str] = []
    monkeypatch.setattr(tasks.gerar_pacote_pesquisa, "delay", lambda i: enfileiradas.append(i))
    return enfileiradas


def pedir(cliente, usuario, recorte=None, **corpo):
    recorte = recorte or {"tipo": "cidade"}
    return cliente.como(usuario).post(URL, {"recorte": recorte, **corpo}, format="json")


def ler_zip(s3, pacote_id) -> dict[str, bytes]:
    pacote = PacotePesquisa.objects.get(pk=pacote_id)
    corpo = s3.get_object(Bucket="itree-teste", Key=pacote.chave)["Body"].read()
    with zipfile.ZipFile(io.BytesIO(corpo)) as z:
        raiz = {n.split("/")[0] for n in z.namelist()}
        assert len(raiz) == 1  # tudo dentro de uma pasta
        return {n.split("/", 1)[1]: z.read(n) for n in z.namelist()}


def gerar(cliente, s3, usuario, recorte=None, **corpo) -> tuple[dict, dict[str, bytes]]:
    r = pedir(cliente, usuario, recorte, **corpo)
    if r.status_code == 202:  # pacote grande: roda a tarefa que o Celery rodaria
        tasks.gerar_pacote_pesquisa(r.json()["id"])
        final = cliente.get(f"{URL}s/{r.json()['id']}")
        return final.json(), ler_zip(s3, r.json()["id"])
    assert r.status_code == 201, r.json()
    return r.json(), ler_zip(s3, r.json()["id"])


def linhas_csv(arquivos, nome) -> list[dict]:
    import csv

    return list(csv.DictReader(io.StringIO(arquivos[nome].decode("utf-8"))))


def tabela_gpkg(arquivos, tmp_path, tabela) -> tuple[list[str], list[tuple]]:
    caminho = tmp_path / "itree.gpkg"
    caminho.write_bytes(arquivos["itree.gpkg"])
    con = sqlite3.connect(caminho)
    colunas = [c[1] for c in con.execute(f'PRAGMA table_info("{tabela}")')]
    linhas = con.execute(f'SELECT * FROM "{tabela}"').fetchall()  # noqa: S608
    con.close()
    return colunas, linhas


# --- Conteúdo do ZIP ------------------------------------------------------------


def test_zip_traz_os_arquivos_e_as_camadas_padrao(cliente, s3, pessoas, cenario, tmp_path):
    resposta, arquivos = gerar(cliente, s3, pessoas["municipal"])
    assert set(arquivos) == {
        "itree.gpkg",
        "arvores.csv",
        "bairros.csv",
        "areas_verdes.csv",
        "dicionario.csv",
        "fontes.csv",
        "LEIAME.md",
        "CITATION.cff",
        "metadados.json",
    }
    (tmp_path / "itree.gpkg").write_bytes(arquivos["itree.gpkg"])
    con = sqlite3.connect(tmp_path / "itree.gpkg")
    camadas = {r[0] for r in con.execute("SELECT table_name FROM gpkg_contents")}
    assert camadas == {"arvores", "bairros", "areas_verdes"}
    assert con.execute("PRAGMA application_id").fetchone()[0] == 0x47504B47
    assert {r[0] for r in con.execute("SELECT srs_id FROM gpkg_contents")} == {4326}
    con.close()
    assert resposta["estado"] == "concluido"
    assert resposta["linhas_por_camada"]["arvores"] == 4  # só as válidas


def test_gpkg_abre_no_gdal_com_geometria_e_atributos(cliente, s3, pessoas, cenario, tmp_path):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    caminho = tmp_path / "itree.gpkg"
    caminho.write_bytes(arquivos["itree.gpkg"])
    fonte = DataSource(str(caminho))
    camadas = {c.name: c for c in fonte}
    assert set(camadas) == {"arvores", "bairros", "areas_verdes"}
    arvores = camadas["arvores"]
    assert len(arvores) == 4
    assert arvores.srs.srid == 4326
    assert arvores.geom_type.name == "Point"
    assert "especie_cientifico" in arvores.fields
    primeira = next(iter(arvores))
    assert -39 < primeira.geom.x < -38 and -4 < primeira.geom.y < -3
    assert camadas["bairros"].geom_type.name == "MultiPolygon"


def test_geometria_do_gpkg_e_a_do_banco(cliente, s3, pessoas, cenario, tmp_path):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    colunas, linhas = tabela_gpkg(arquivos, tmp_path, "arvores")
    i_id, i_geom = colunas.index("id"), colunas.index("geom")
    linha = next(r for r in linhas if r[i_id] == str(cenario["a1"].pk))
    blob = bytes(linha[i_geom])
    assert blob[:2] == b"GP"
    geom = GEOSGeometry(memoryview(blob[8:]))
    assert geom.equals_exact(cenario["a1"].geom, tolerance=1e-9)


def test_colunas_do_gpkg_dos_csv_e_do_dicionario_coincidem(
    cliente,
    s3,
    pessoas,
    cenario,
    tmp_path,
):
    _, arquivos = gerar(
        cliente,
        s3,
        pessoas["municipal"],
        camadas=list(CAMADAS),
    )
    dicionario: dict[str, set[str]] = {}
    for linha in linhas_csv(arquivos, "dicionario.csv"):
        dicionario.setdefault(linha["camada"], set()).add(linha["coluna"])
        assert linha["descricao"], f"coluna sem descrição: {linha}"
        assert linha["tipo"]
    assert set(dicionario) == set(CAMADAS)
    for camada in CAMADAS:
        cabecalho = linhas_csv(arquivos, f"{camada}.csv")[0].keys() if camada != "x" else []
        colunas, _ = tabela_gpkg(arquivos, tmp_path, camada)
        atributos = set(colunas) - {"fid", "geom"}
        assert set(cabecalho) == atributos, camada
        assert dicionario[camada] == atributos | {"geom"}, camada


def test_dicionario_traz_unidade_fonte_e_metodo(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    d = {(r["camada"], r["coluna"]): r for r in linhas_csv(arquivos, "dicionario.csv")}
    assert d[("arvores", "altura_m")]["unidade"] == "m"
    assert d[("arvores", "dap_cm")]["unidade"] == "cm"
    assert "Medida aplicada" in d[("arvores", "altura_m")]["metodo"]
    pop = d[("bairros", "populacao_censo")]
    assert pop["unidade"] == "pessoas"
    assert "IBGE" in pop["fonte"]
    assert pop["metodo"] == "Agregados por bairro do Censo."
    assert d[("bairros", "arvores_por_mil_habitantes")]["unidade"]


def test_arvores_colunas_e_medida_mais_recente(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    por_id = {r["id"]: r for r in linhas_csv(arquivos, "arvores.csv")}
    a1 = por_id[str(cenario["a1"].pk)]
    assert a1["especie_cientifico"] == "Licania tomentosa"
    assert a1["especie_comum"] == "oiti"
    assert a1["altura_m"] == "8.50"  # a mais recente aplicada, não a de 20 m não aplicada
    assert a1["altura_origem"] == "medido"
    assert a1["altura_data"] == "2026-05-01"
    assert a1["n_fotos"] == "1"
    assert a1["bairro"] == "Bairro A"
    assert a1["confirmada"] == "true"
    a2 = por_id[str(cenario["a2"].pk)]
    assert a2["confirmada"] == "false"
    assert a2["confianca"] == "0.7"
    assert a2["origem_registro"] == "deteccao_video"
    assert a2["n_observacoes_deteccao"] == "1"
    assert {"longitude", "latitude"} <= set(a1)
    assert a1["cadastrada_em"].endswith("Z")
    assert (a1["data_plantio"], a1["data_plantio_precisao"]) == ("2019-01-01", "ano")
    assert a1["data_plantio_fonte"] == "inventário" and a2["data_plantio"] == ""


def test_bairros_com_um_indicador_por_coluna_e_por_mil(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    por_nome = {r["nome"]: r for r in linhas_csv(arquivos, "bairros.csv")}
    a, b = por_nome["Bairro A"], por_nome["Bairro B"]
    assert a["populacao_censo"] == "1000.0"
    assert (a["arvores_total"], a["arvores_confirmadas"], a["arvores_contagem"]) == ("3", "2", "3")
    assert a["arvores_por_mil_habitantes"] == "3.0"  # 3 × 1000 ÷ 1000
    assert a["habitantes_por_arvore"] == "333.3"
    assert b["arvores_por_mil_habitantes"] == "0.5"  # 1 × 1000 ÷ 2000
    assert a["regra_3_pct"] == "40.0" and a["regra_30_pct"] == "30.0"
    assert a["regra_300_pct"] == "50.0"
    assert b["regra_3_pct"] == ""  # sem cálculo para B: vazio, nunca zero
    assert a["pontos_iluminacao"] == "1"
    assert a["areas_verdes"] == "1"
    assert a["bairro_inteiro_no_recorte"] == "true"


def test_hash_no_metadados_confere_com_cada_arquivo(cliente, s3, pessoas, cenario):
    resposta, arquivos = gerar(cliente, s3, pessoas["municipal"])
    meta = json.loads(arquivos["metadados.json"])
    nomes = {a["nome"] for a in meta["arquivos"]}
    assert nomes == set(arquivos) - {"metadados.json"}
    for item in meta["arquivos"]:
        conteudo = arquivos[item["nome"]]
        assert item["sha256"] == hashlib.sha256(conteudo).hexdigest(), item["nome"]
        assert item["bytes"] == len(conteudo)
    assert meta["linhas_por_camada"] == {"arvores": 4, "bairros": 2, "areas_verdes": 1}
    pacote = PacotePesquisa.objects.get(pk=resposta["id"])
    corpo = s3.get_object(Bucket="itree-teste", Key=pacote.chave)["Body"].read()
    assert pacote.sha256 == hashlib.sha256(corpo).hexdigest()
    assert pacote.tamanho_bytes == len(corpo)


def test_metadados_trazem_versao_data_usuario_recorte_e_filtros(
    cliente,
    s3,
    pessoas,
    cenario,
    settings,
):
    settings.ITREE_COMMIT = "abc1234"
    montagem.versao_itree.cache_clear()
    try:
        _, arquivos = gerar(cliente, s3, pessoas["municipal"], contagem="confirmadas")
    finally:
        montagem.versao_itree.cache_clear()
    meta = json.loads(arquivos["metadados.json"])
    assert meta["versao_itree"] == "abc1234"
    assert meta["usuario_id"] == str(pessoas["municipal"].pk)
    assert "email" not in json.dumps(meta).lower().replace("e-mails", "")
    assert meta["contagem"] == "confirmadas"
    assert meta["recorte"]["tipo"] == "cidade"
    assert meta["camadas"] == ["arvores", "bairros", "areas_verdes"]
    assert "só as confirmadas" in meta["filtros"]["arvores"]
    assert meta["sistema_de_referencia"].startswith("EPSG:4326")
    assert meta["gerado_em"].endswith("Z")
    assert meta["sintetico"] is False


# --- Fontes e citação -----------------------------------------------------------


def test_fontes_com_licenca_nao_declarada_e_como_citar(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    fontes = linhas_csv(arquivos, "fontes.csv")
    censo = next(f for f in fontes if f["fonte"].startswith("IBGE"))
    assert censo["licenca_ou_termos"] == "Não declarada"  # nunca presumida
    assert censo["data_referencia"] == "2022-08-01"
    assert censo["data_ingestao"] == timezone.now().date().isoformat()
    assert censo["versao"] == "20260520"
    assert "Disponível em: https://ftp.ibge.gov.br/Censos/" in censo["como_citar"]
    assert "bairros" in censo["camadas"]
    praca = next(f for f in fontes if "URBFOR" in f["fonte"])
    assert set(praca["camadas"].split(";")) == {"areas_verdes", "bairros"}
    assert len({f["id_fonte"] for f in fontes}) == len(fontes)
    leiame = arquivos["LEIAME.md"].decode()
    assert "Como citar" in leiame and "IBGE, Censo Demográfico 2022" in leiame


def test_citation_cff_valido_com_as_fontes_como_referencias(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    cff = yaml.safe_load(arquivos["CITATION.cff"])
    assert cff["cff-version"] == "1.2.0"
    assert cff["type"] == "dataset"
    assert cff["title"].startswith("iTree: pacote de dados para pesquisa")
    assert cff["date-released"] == timezone.now().date()
    assert cff["authors"][0]["name"]
    nomes = {r["title"] for r in cff["references"]}
    assert any(n.startswith("IBGE") for n in nomes)
    assert all(r["type"] == "data" and r["authors"] for r in cff["references"])
    censo = next(r for r in cff["references"] if r["title"].startswith("IBGE"))
    assert censo["year"] == 2022 and censo["url"] == "https://ftp.ibge.gov.br/Censos/"
    assert "Não declarada" in censo["notes"]


# --- Privacidade ----------------------------------------------------------------


def test_sentinela_nenhum_dado_pessoal_no_pacote(cliente, s3, pessoas, cenario):
    """Procura, em todos os arquivos (inclusive dentro do GeoPackage), os e-mails e nomes de
    quem foi semeado: usuários, autores, responsáveis e o texto livre da ocorrência."""
    camadas = list(CAMADAS)
    _, arquivos = gerar(cliente, s3, pessoas["municipal"], camadas=camadas)
    sentinelas = {EMAIL_SEMEADO, TELEFONE_SEMEADO, NOME_SEMEADO, "Sentinela"}
    for u in Usuario.objects.all():
        sentinelas |= {u.email, u.username}
        if u.nome:
            sentinelas.add(u.nome)
    assert len(sentinelas) > 6
    padrao_email = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
    for nome, conteudo in arquivos.items():
        texto = conteudo.decode("utf-8", errors="ignore")
        for s in sentinelas:
            assert s not in texto, f"{s!r} vazou em {nome}"
        if nome != "itree.gpkg":
            assert not padrao_email.search(texto), f"e-mail em {nome}"
    # O texto livre e a identidade de quem registrou nem existem como coluna.
    cabecalhos = {c: set(linhas_csv(arquivos, f"{c}.csv")[0]) for c in camadas}
    proibidas = {
        "descricao",
        "observacoes",
        "criado_por",
        "registrada_por",
        "responsavel",
        "email",
        "nome_adotante",
        "endereco",
        "risco_descricao",
    }
    for c, colunas in cabecalhos.items():
        assert not colunas & proibidas, (c, colunas & proibidas)


def test_fotos_nao_entram_so_a_contagem(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    assert not any(n.endswith((".jpg", ".png", ".webp", ".heic")) for n in arquivos)
    assert b"fotos/1.jpg" not in b"".join(arquivos.values())
    assert any(r["n_fotos"] == "1" for r in linhas_csv(arquivos, "arvores.csv"))


# --- Camadas opcionais ------------------------------------------------------------


def test_camadas_opcionais_so_dentro_do_recorte(cliente, s3, pessoas, cenario, tmp_path):
    _, arquivos = gerar(
        cliente,
        s3,
        pessoas["municipal"],
        recorte={"tipo": "bairros", "bairros": [str(cenario["a1"].bairro_id)]},
        camadas=["ocorrencias", "deteccoes", "edificacoes", "iluminacao"],
    )
    assert set(arquivos) >= {
        "ocorrencias.csv",
        "deteccoes.csv",
        "edificacoes.csv",
        "iluminacao.csv",
    }
    assert "arvores.csv" not in arquivos
    oco = linhas_csv(arquivos, "ocorrencias.csv")
    assert [o["codigo"] for o in oco] == [cenario["ocorrencia"].codigo]
    assert oco[0]["tipo"] == "Queda de galho" and oco[0]["n_fotos"] == "0"
    det = linhas_csv(arquivos, "deteccoes.csv")
    assert len(det) == 1 and det[0]["projeto_origem"] == "deteccao-arvores"
    assert det[0]["arvore_codigo"] == cenario["a2"].codigo
    edif = linhas_csv(arquivos, "edificacoes.csv")
    assert len(edif) == 1 and edif[0]["area_m2"] == "120.5"
    ilu = linhas_csv(arquivos, "iluminacao.csv")
    assert ilu[0]["n_lampadas"] == "2" and ilu[0]["potencia_nominal_total_w"] == "150.0"
    assert ilu[0]["tipos_lampada"] == "LED"
    _, g = tabela_gpkg(arquivos, tmp_path, "edificacoes")
    assert len(g) == 1


def test_csv_protege_texto_que_vira_formula_e_gpkg_guarda_o_original(
    cliente,
    s3,
    pessoas,
    cenario,
    tmp_path,
):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"])
    nome_csv = linhas_csv(arquivos, "areas_verdes.csv")[0]["nome"]
    assert nome_csv == '\'=HYPERLINK("http://x")'
    colunas, linhas = tabela_gpkg(arquivos, tmp_path, "areas_verdes")
    assert linhas[0][colunas.index("nome")] == '=HYPERLINK("http://x")'


# --- Recortes --------------------------------------------------------------------


def test_recorte_por_bairros(cliente, s3, pessoas, cenario, territorios):
    _, arquivos = gerar(
        cliente,
        s3,
        pessoas["municipal"],
        recorte={"tipo": "bairros", "bairros": [str(territorios["b"].pk)]},
    )
    arvores = linhas_csv(arquivos, "arvores.csv")
    assert [a["id"] for a in arvores] == [str(cenario["b1"].pk)]
    assert [b["nome"] for b in linhas_csv(arquivos, "bairros.csv")] == ["Bairro B"]
    assert linhas_csv(arquivos, "areas_verdes.csv") == []  # a praça é do bairro A
    meta = json.loads(arquivos["metadados.json"])
    assert meta["recorte"]["tipo"] == "bairros"
    assert [b["nome"] for b in meta["recorte"]["bairros"]] == ["Bairro B"]


def test_recorte_por_dois_bairros(cliente, s3, pessoas, cenario, territorios):
    _, arquivos = gerar(
        cliente,
        s3,
        pessoas["municipal"],
        recorte={
            "tipo": "bairros",
            "bairros": [str(territorios["a"].pk), str(territorios["b"].pk)],
        },
    )
    assert len(linhas_csv(arquivos, "arvores.csv")) == 4
    assert len(linhas_csv(arquivos, "bairros.csv")) == 2


def test_recorte_por_poligono(cliente, s3, pessoas, cenario):
    """O polígono cobre só o pedaço leste do bairro A (onde estão a1 e a ocorrência)."""
    x0 = PONTO_A["longitude"] - 0.001
    poligono = {
        "type": "Polygon",
        "coordinates": [
            [[x0, -3.76], [-38.549, -3.76], [-38.549, -3.75], [x0, -3.75], [x0, -3.76]]
        ],
    }
    _, arquivos = gerar(
        cliente, s3, pessoas["municipal"], recorte={"tipo": "area", "geometria": poligono}
    )
    ids = {a["id"] for a in linhas_csv(arquivos, "arvores.csv")}
    assert ids == {str(cenario["a1"].pk)}  # a2 e a3 estão a oeste do polígono; b1, em outro bairro
    bairros = linhas_csv(arquivos, "bairros.csv")
    assert [b["nome"] for b in bairros] == ["Bairro A"]  # o B fica a leste do polígono
    assert bairros[0]["bairro_inteiro_no_recorte"] == "false"
    assert bairros[0]["arvores_total"] == "3"  # indicador do bairro inteiro
    meta = json.loads(arquivos["metadados.json"])
    assert meta["recorte"]["tipo"] == "area" and meta["recorte"]["geometria"]["type"] == "Polygon"


def test_poligono_que_so_encosta_no_bairro_nao_traz_o_bairro(cliente, s3, pessoas, cenario):
    """O polígono ocupa o vão entre A e B e toca o limite de A, sem entrar nele."""
    poligono = {
        "type": "Polygon",
        "coordinates": [
            [[-38.55, -3.76], [-38.54, -3.76], [-38.54, -3.75], [-38.55, -3.75], [-38.55, -3.76]]
        ],
    }
    _, arquivos = gerar(
        cliente,
        s3,
        pessoas["municipal"],
        recorte={"tipo": "area", "geometria": poligono},
    )
    assert [b["nome"] for b in linhas_csv(arquivos, "bairros.csv")] == []


# --- Contagem ---------------------------------------------------------------------


def test_contagem_confirmadas_deixa_de_fora_as_detectadas(cliente, s3, pessoas, cenario):
    resposta, arquivos = gerar(cliente, s3, pessoas["municipal"], contagem="confirmadas")
    ids = {a["id"] for a in linhas_csv(arquivos, "arvores.csv")}
    assert str(cenario["a2"].pk) not in ids and len(ids) == 3
    assert all(a["confirmada"] == "true" for a in linhas_csv(arquivos, "arvores.csv"))
    a = next(b for b in linhas_csv(arquivos, "bairros.csv") if b["nome"] == "Bairro A")
    assert (a["arvores_total"], a["arvores_confirmadas"], a["arvores_contagem"]) == ("3", "2", "2")
    assert a["arvores_por_mil_habitantes"] == "2.0"
    assert resposta["contagem"] == "confirmadas"


def test_contagem_confirmadas_vale_para_as_deteccoes(cliente, s3, pessoas, cenario):
    _, todas = gerar(cliente, s3, pessoas["municipal"], camadas=["deteccoes"])
    _, confirmadas = gerar(
        cliente, s3, pessoas["municipal"], camadas=["deteccoes"], contagem="confirmadas"
    )
    assert len(linhas_csv(todas, "deteccoes.csv")) == 1
    assert linhas_csv(confirmadas, "deteccoes.csv") == []


def test_contagem_invalida_e_400(cliente, pessoas, cenario):
    r = pedir(cliente, pessoas["municipal"], contagem="algumas")
    assert r.status_code == 400 and "contagem" in r.json()


# --- Escopo e permissões ------------------------------------------------------------


def test_escopo_so_do_bairro_a_na_cidade(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["a"], camadas=["arvores", "bairros", "ocorrencias"])
    ids = {a["id"] for a in linhas_csv(arquivos, "arvores.csv")}
    assert str(cenario["b1"].pk) not in ids and len(ids) == 3
    assert [b["nome"] for b in linhas_csv(arquivos, "bairros.csv")] == ["Bairro A"]
    assert {a["bairro"] for a in linhas_csv(arquivos, "arvores.csv")} == {"Bairro A"}


def test_bairro_fora_do_escopo_e_403(cliente, pessoas, cenario, territorios):
    r = pedir(
        cliente,
        pessoas["a"],
        {"tipo": "bairros", "bairros": [str(territorios["b"].pk)]},
    )
    assert r.status_code == 403
    assert not PacotePesquisa.objects.exists()


def test_poligono_fora_do_escopo_e_400(cliente, pessoas, cenario):
    poligono = {
        "type": "Polygon",
        "coordinates": [
            [
                [-38.543, -3.759],
                [-38.532, -3.759],
                [-38.532, -3.751],
                [-38.543, -3.751],
                [-38.543, -3.759],
            ]
        ],
    }
    r = pedir(cliente, pessoas["a"], {"tipo": "area", "geometria": poligono})
    assert r.status_code == 400 and "geometria" in r.json()


def test_poligono_que_passa_do_escopo_e_cortado_nele(cliente, s3, pessoas, cenario):
    """A área pegaria A e B, mas o pacote só leva o que está no escopo de A."""
    poligono = {
        "type": "Polygon",
        "coordinates": [
            [
                [-38.562, -3.762],
                [-38.532, -3.762],
                [-38.532, -3.748],
                [-38.562, -3.748],
                [-38.562, -3.762],
            ]
        ],
    }
    _, arquivos = gerar(cliente, s3, pessoas["a"], recorte={"tipo": "area", "geometria": poligono})
    assert {a["bairro"] for a in linhas_csv(arquivos, "arvores.csv")} == {"Bairro A"}


def test_sem_permissao_de_exportar_e_403(cliente, pessoas, cenario, territorios):
    consulta = com_escopo(
        criar_usuario("consulta@itree.teste", ["consulta"]), territorios["municipio"]
    )
    assert pedir(cliente, consulta).status_code == 403
    assert (
        cliente.como(consulta)
        .post(f"{URL}/estimativa", {"recorte": {"tipo": "cidade"}}, format="json")
        .status_code
        == 403
    )
    assert cliente.como(consulta).get(f"{URL}s").status_code == 403


def test_sem_escopo_e_403(cliente, cenario):
    sem_escopo = criar_usuario("sem.escopo@itree.teste", ["gestor"])
    assert pedir(cliente, sem_escopo).status_code == 403


def test_camada_sem_permissao_e_403(cliente, pessoas, cenario, monkeypatch):
    monkeypatch.setattr(CAMADAS["deteccoes"], "permissao", "admin.auditoria")
    r = pedir(cliente, pessoas["municipal"], camadas=["arvores", "deteccoes"])
    assert r.status_code == 403 and "Detecções" in r.json()["detail"]
    assert not PacotePesquisa.objects.exists()


def test_sem_login_e_401(cliente):
    assert cliente.post(URL, {"recorte": {"tipo": "cidade"}}, format="json").status_code in (
        401,
        403,
    )


@pytest.mark.parametrize(
    "corpo",
    [
        {"recorte": {"tipo": "bairros", "bairros": []}},
        {"recorte": {"tipo": "area"}},
        {"recorte": {"tipo": "area", "geometria": {"type": "Point", "coordinates": [0, 0]}}},
        {"recorte": {"tipo": "regional"}},
        {"recorte": {"tipo": "cidade"}, "camadas": []},
        {"recorte": {"tipo": "cidade"}, "camadas": ["fotos"]},
    ],
)
def test_pedidos_invalidos_sao_400(cliente, pessoas, cenario, corpo):
    r = cliente.como(pessoas["municipal"]).post(URL, corpo, format="json")
    assert r.status_code == 400, r.json()


def test_bairro_inexistente_e_400(cliente, pessoas, cenario):
    r = pedir(
        cliente,
        pessoas["municipal"],
        {"tipo": "bairros", "bairros": ["00000000-0000-0000-0000-000000000001"]},
    )
    assert r.status_code == 400


# --- Estimativa --------------------------------------------------------------------


def test_estimativa_por_camada_no_recorte(cliente, pessoas, cenario):
    r = cliente.como(pessoas["municipal"]).post(
        f"{URL}/estimativa", {"recorte": {"tipo": "cidade"}}, format="json"
    )
    assert r.status_code == 200, r.json()
    camadas = {c["id"]: c for c in r.json()["camadas"]}
    assert set(camadas) == set(CAMADAS)
    assert camadas["arvores"]["linhas"] == 4 and camadas["arvores"]["padrao"] is True
    assert camadas["bairros"]["linhas"] == 2
    assert camadas["edificacoes"]["linhas"] == 1 and camadas["edificacoes"]["padrao"] is False
    assert camadas["arvores"]["bytes_estimados"] > 0
    assert all(c["permitida"] for c in camadas.values())
    assert r.json()["limite_imediato"] > 0


def test_estimativa_respeita_o_escopo_e_a_contagem(cliente, pessoas, cenario):
    r = cliente.como(pessoas["a"]).post(
        f"{URL}/estimativa",
        {"recorte": {"tipo": "cidade"}, "contagem": "confirmadas"},
        format="json",
    )
    camadas = {c["id"]: c for c in r.json()["camadas"]}
    assert camadas["arvores"]["linhas"] == 2  # a1 e a3 (b1 é de B; a2 não é confirmada)


# --- Segundo plano ---------------------------------------------------------------------


def test_pacote_pequeno_sai_na_hora(cliente, s3, pessoas, cenario, fila):
    r = pedir(cliente, pessoas["municipal"])
    assert r.status_code == 201
    assert r.json()["estado"] == "concluido" and r.json()["url_download"]
    assert fila == []


def test_pacote_grande_vai_para_segundo_plano(cliente, s3, pessoas, cenario, fila, settings):
    settings.PACOTE_PESQUISA_LIMITE_IMEDIATO = 3  # a cidade tem 4 + 2 + 1 linhas
    r = pedir(cliente, pessoas["municipal"])
    assert r.status_code == 202, r.json()
    corpo = r.json()
    assert corpo["estado"] == "pendente" and corpo["url_download"] is None
    assert fila == [corpo["id"]]
    assert s3.list_objects_v2(Bucket="itree-teste").get("KeyCount", 0) == 0  # nada na requisição
    assert not Exportacao.objects.exists()

    tasks.gerar_pacote_pesquisa(fila[0])
    final = cliente.get(f"{URL}s/{corpo['id']}").json()
    assert final["estado"] == "concluido"
    assert final["camadas_prontas"] == final["camadas_total"] == 3
    assert final["url_download"] and "X-Amz-Signature" in final["url_download"]
    assert final["linhas_por_camada"]["arvores"] == 4
    assert set(ler_zip(s3, corpo["id"])) >= {"itree.gpkg", "metadados.json"}


def test_edificacoes_sempre_vao_para_segundo_plano(cliente, s3, pessoas, cenario, fila):
    r = pedir(cliente, pessoas["municipal"], camadas=["edificacoes"])
    assert r.status_code == 202 and fila == [r.json()["id"]]


def test_andamento_registra_a_etapa_de_cada_camada(
    cliente,
    s3,
    pessoas,
    cenario,
    fila,
    settings,
    monkeypatch,
):
    settings.PACOTE_PESQUISA_LIMITE_IMEDIATO = 0
    r = pedir(cliente, pessoas["municipal"])
    etapas: list[tuple[str, int]] = []
    original = montagem.montar

    def espiar(*args, progresso=None, **kwargs):
        def registrar(etapa, prontas, total, linhas):
            etapas.append((etapa, prontas))
            progresso(etapa, prontas, total, linhas)
            assert PacotePesquisa.objects.get(pk=r.json()["id"]).etapa == etapa

        return original(*args, progresso=registrar, **kwargs)

    monkeypatch.setattr(montagem, "montar", espiar)
    tasks.gerar_pacote_pesquisa(r.json()["id"])
    assert [e for e, _ in etapas] == [
        "Árvores",
        "Bairros e indicadores",
        "Áreas verdes",
        "Dicionário, fontes e metadados",
    ]
    assert [n for _, n in etapas] == [0, 1, 2, 3]


def test_reentrega_da_tarefa_nao_gera_de_novo(cliente, s3, pessoas, cenario, fila, settings):
    settings.PACOTE_PESQUISA_LIMITE_IMEDIATO = 0
    r = pedir(cliente, pessoas["municipal"])
    tasks.gerar_pacote_pesquisa(r.json()["id"])
    tasks.gerar_pacote_pesquisa(r.json()["id"])
    assert Exportacao.objects.filter(conjunto="pacote_pesquisa").count() == 1


def test_falha_na_geracao_marca_o_pacote_e_nao_registra_exportacao(
    cliente,
    s3,
    pessoas,
    cenario,
    monkeypatch,
):
    def quebrar(*args, **kwargs):
        raise RuntimeError("falha do armazenamento: segredo interno")

    monkeypatch.setattr(armazenamento, "enviar_arquivo", quebrar)
    r = pedir(cliente, pessoas["municipal"])
    assert r.status_code == 201
    corpo = r.json()
    assert corpo["estado"] == "falhou" and corpo["url_download"] is None
    assert "segredo" not in corpo["erro"]  # o detalhe vai para o log, não para a pessoa
    assert not Exportacao.objects.exists()


def test_limite_de_pacotes_em_andamento_por_pessoa(cliente, s3, pessoas, cenario, fila, settings):
    settings.PACOTE_PESQUISA_LIMITE_IMEDIATO = 0
    settings.PACOTE_PESQUISA_MAXIMO_EM_ANDAMENTO = 2
    assert pedir(cliente, pessoas["municipal"]).status_code == 202
    assert pedir(cliente, pessoas["municipal"]).status_code == 202
    assert pedir(cliente, pessoas["municipal"]).status_code == 429
    assert pedir(cliente, pessoas["a"]).status_code == 202  # o limite é por pessoa


def test_sem_armazenamento_configurado_e_503(cliente, pessoas, cenario, settings):
    settings.S3_BUCKET = ""
    assert pedir(cliente, pessoas["municipal"]).status_code == 503


# --- Histórico, download e expiração -------------------------------------------------------


def test_historico_so_da_propria_pessoa(cliente, s3, pessoas, cenario):
    meu = pedir(cliente, pessoas["municipal"]).json()
    pedir(cliente, pessoas["a"])
    historico = cliente.como(pessoas["municipal"]).get(f"{URL}s").json()
    assert [p["id"] for p in historico] == [meu["id"]]
    assert historico[0]["url_download"] and historico[0]["tamanho_bytes"] > 0
    assert "usuario" not in historico[0]
    assert cliente.como(pessoas["a"]).get(f"{URL}s/{meu['id']}").status_code == 404


def test_download_por_url_assinada_com_expiracao_curta(cliente, s3, pessoas, cenario, settings):
    settings.PACOTE_PESQUISA_URL_SEGUNDOS = 600
    corpo = pedir(cliente, pessoas["municipal"]).json()
    url = corpo["url_download"]
    assert "X-Amz-Expires=600" in url and "X-Amz-Signature=" in url
    assert "attachment" in url and corpo["nome_arquivo"] in url
    assert corpo["expira_em"] > timezone.now().isoformat()


def test_pacote_vencido_nao_oferece_download_e_a_tarefa_apaga_o_arquivo(
    cliente,
    s3,
    pessoas,
    cenario,
):
    corpo = pedir(cliente, pessoas["municipal"]).json()
    pacote = PacotePesquisa.objects.get(pk=corpo["id"])
    chave = pacote.chave
    pacote.expira_em = timezone.now() - timedelta(minutes=1)
    pacote.save()
    visto = cliente.get(f"{URL}s/{corpo['id']}").json()
    assert visto["estado"] == "expirado" and visto["url_download"] is None
    assert tasks.expirar_pacotes_pesquisa() == 1
    assert s3.list_objects_v2(Bucket="itree-teste").get("KeyCount", 0) == 0
    pacote.refresh_from_db()
    assert pacote.estado == EstadoPacote.EXPIRADO and pacote.chave == ""
    assert chave not in str(s3.list_objects_v2(Bucket="itree-teste"))


def test_pacote_valido_nao_e_apagado_pela_tarefa(cliente, s3, pessoas, cenario):
    pedir(cliente, pessoas["municipal"])
    assert tasks.expirar_pacotes_pesquisa() == 0
    assert s3.list_objects_v2(Bucket="itree-teste")["KeyCount"] == 1


def test_validade_vem_da_configuracao(cliente, s3, pessoas, cenario, settings):
    settings.PACOTE_PESQUISA_VALIDADE_DIAS = 2
    pacote = PacotePesquisa.objects.get(pk=pedir(cliente, pessoas["municipal"]).json()["id"])
    assert timedelta(days=1, hours=23) < pacote.expira_em - pacote.concluido_em <= timedelta(days=2)


# --- Auditoria ------------------------------------------------------------------------------


def test_exportacao_registrada_na_auditoria(cliente, s3, pessoas, cenario):
    r = pedir(cliente, pessoas["municipal"], contagem="confirmadas", camadas=["arvores", "bairros"])
    exportacao = Exportacao.objects.get()
    assert exportacao.usuario == pessoas["municipal"]
    assert (exportacao.conjunto, exportacao.formato) == ("pacote_pesquisa", "zip")
    assert exportacao.linhas == 3 + 2  # árvores confirmadas + bairros
    assert exportacao.filtros["pacote_id"] == r.json()["id"]
    assert exportacao.filtros["contagem"] == "confirmadas"
    assert exportacao.filtros["recorte"]["tipo"] == "cidade"
    assert exportacao.filtros["camadas"] == ["arvores", "bairros"]


# --- Dado sintético ---------------------------------------------------------------------------


def test_demonstracao_declara_dados_sinteticos(cliente, s3, pessoas, cenario, settings):
    settings.AMBIENTE = "demonstracao"
    resposta, arquivos = gerar(cliente, s3, pessoas["municipal"])
    leiame = arquivos["LEIAME.md"].decode()
    assert "SINTÉTICOS" in leiame and "árvores, as ocorrências e as detecções" in leiame
    assert leiame.index("SINTÉTICOS") < leiame.index("O que há no pacote")
    meta = json.loads(arquivos["metadados.json"])
    assert meta["sintetico"] is True and "SINTÉTICOS" in meta["aviso"]
    assert meta["ambiente"] == "demonstracao"
    cff = yaml.safe_load(arquivos["CITATION.cff"])
    assert cff["title"].startswith("[DADOS SINTÉTICOS DE DEMONSTRAÇÃO]")
    assert "SINTÉTICOS" in cff["message"]
    assert resposta["sintetico"] is True


def test_fora_da_demonstracao_nao_ha_aviso_de_sintetico(cliente, s3, pessoas, cenario, settings):
    settings.AMBIENTE = "producao"
    resposta, arquivos = gerar(cliente, s3, pessoas["municipal"])
    assert "SINTÉTICOS" not in arquivos["LEIAME.md"].decode()
    assert json.loads(arquivos["metadados.json"])["aviso"] == ""
    assert resposta["sintetico"] is False


def test_leiame_explica_contagem_privacidade_e_cuidados(cliente, s3, pessoas, cenario):
    _, arquivos = gerar(cliente, s3, pessoas["municipal"], contagem="confirmadas")
    leiame = arquivos["LEIAME.md"].decode()
    for trecho in (
        "só as confirmadas",
        "Dados pessoais",
        "Fotos: só a contagem",
        "inventário de árvores é parcial",
        "EPSG:4326",
        "sha256",
        "| `arvores.csv` | Árvores: 3 linhas, sem geometria; pontos",
        "| `areas_verdes.csv` | Áreas verdes: 1 linha, sem geometria",
    ):
        assert trecho.lower() in leiame.lower(), trecho


# --- Exemplo da documentação (docs/pesquisa.md) ---------------------------------------------------


def test_exemplo_da_documentacao_reproduz_o_indicador_por_mil_habitantes(
    cliente, s3, pessoas, cenario, settings
):
    """Cinco bairros sintéticos: o indicador refeito só com as camadas `arvores` e `bairros` do
    pacote bate com a coluna exportada. Com `ITREE_PACOTE_EXEMPLO=arquivo.zip`, o teste grava o ZIP
    gerado, que é o usado nos exemplos em Python e em R de `docs/pesquisa.md`."""
    import os
    import random

    settings.AMBIENTE = "demonstracao"
    sorteio = random.Random(7)  # noqa: S311 - dados de teste, não é criptografia
    especie = Especie.objects.get(nome_cientifico="Licania tomentosa")
    for i, (nome, populacao, n) in enumerate(
        [("Bairro C", 5200, 11), ("Bairro D", 800, 2), ("Bairro E", 12000, 9)]
    ):
        x0 = -38.52 + i * 0.012
        bairro = criar_territorio(nome, geom=quadrado(x0, -3.76, 0.01))
        IndicadorTerritorialExterno.objects.create(
            territorio=bairro,
            indicador="populacao_censo",
            valor=populacao,
            numerador=populacao,
            unidade="pessoas",
            fonte="IBGE, Censo Demográfico 2022",
            fonte_url="https://ftp.ibge.gov.br/Censos/",
            data_referencia=date(2022, 8, 1),
            ingerido_em=timezone.now(),
            definicao="Pessoas residentes no bairro.",
            metodo="Agregados por bairro do Censo.",
        )
        for _ in range(n):
            Arvore.objects.create(
                origem_registro="web",
                localizacao_origem="gps_campo",
                especie=especie,
                geom=Point(
                    x0 + sorteio.uniform(0.001, 0.009),
                    -3.76 + sorteio.uniform(0.001, 0.009),
                    srid=4326,
                ),
            )
    resposta, arquivos = gerar(cliente, s3, pessoas["municipal"])
    bairros = linhas_csv(arquivos, "bairros.csv")
    assert len(bairros) == 5
    por_bairro: dict[str, int] = {}
    for a in linhas_csv(arquivos, "arvores.csv"):
        por_bairro[a["bairro_id"]] = por_bairro.get(a["bairro_id"], 0) + 1
    for b in bairros:
        refeito = round(1000 * por_bairro.get(b["id"], 0) / float(b["populacao_censo"]), 2)
        assert refeito == float(b["arvores_por_mil_habitantes"]), b["nome"]
    destino = os.environ.get("ITREE_PACOTE_EXEMPLO")
    if destino:
        pacote = PacotePesquisa.objects.get(pk=resposta["id"])
        corpo = s3.get_object(Bucket="itree-teste", Key=pacote.chave)["Body"].read()
        with open(destino, "wb") as arquivo:
            arquivo.write(corpo)
