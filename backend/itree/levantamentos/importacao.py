"""Árvores mapeadas pela SEFIN (2016 e 2023): download do WFS, conferência e carga.

Duas etapas. ``baixar`` pagina o WFS e grava um arquivo local compactado (JSON Lines: cabeçalho e
uma linha ``[id, classe, x, y]`` por ponto, nas coordenadas originais em EPSG:31984), sem tocar o
banco. ``importar`` lê o arquivo em fluxo, converte para WGS 84 e troca os pontos da edição numa
única transação. A resposta da fonte e o arquivo são dados não confiáveis.
"""

import gzip
import hashlib
import io
import json
import math
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from itertools import batched
from pathlib import Path
from urllib.parse import urlencode

from django.contrib.gis.gdal import CoordTransform, SpatialReference
from django.contrib.gis.geos import Point
from django.db import connection, transaction
from django.utils import timezone

from itree.conectores import seguranca
from itree.core.geo import SRID_METRICO, LimiteDoMunicipio, ResolvedorDeBairro

from .models import LevantamentoArvores, PontoLevantado

HOST = "geoserver.sefin.fortaleza.ce.gov.br"
URL_WFS = f"https://{HOST}/geoserver/ows"
VERSAO_WFS = "2.0.0"
LICENCA = "não declarada"
FORMATO_ARQUIVO = "itree-levantamento-sefin/1"
TAMANHO_PAGINA = 10_000
TENTATIVAS = 3
PAUSA_S = 2.0
TIMEOUT_S = 120
LIMITE_PAGINA_BYTES = 32 * 1024 * 1024
LIMITE_FEICOES = 5_000_000
LOTE_BULK = 5000
# SIRGAS 2000 / UTM 24S: faixa plausível do hemisfério sul na zona 24 (fuso de Fortaleza).
FAIXA_X = (100_000.0, 900_000.0)
FAIXA_Y = (9_000_000.0, 10_000_000.0)


@dataclass(frozen=True)
class DadosDaEdicao:
    camada: str
    data_referencia: date
    datas_dos_voos: str


# Datas dos metadados das imagens e dos modelos de elevação do mesmo servidor.
EDICOES = {
    "2016": DadosDaEdicao(
        "AEROLEVANTAMENTO:arvore_2016",
        date(2016, 12, 20),
        "voos de 20, 23 e 27/12/2016 e 06/01/2017",
    ),
    "2023": DadosDaEdicao(
        "AEROLEVANTAMENTO:ARVORES_ISOLADAS_2023",
        date(2023, 7, 1),
        "fotos em julho e laser em dezembro de 2023",
    ),
}


class ErroLevantamento(Exception):
    """Falha que interrompe a importação sem mudar o banco."""


def fonte(edicao: str) -> str:
    return (
        "Prefeitura de Fortaleza, SEFIN: árvores mapeadas por aerolevantamento "
        f"(GeoServer da SEFIN, WFS), {edicao}"
    )


def _parametros(edicao: str, inicio: int | None = None) -> dict:
    parametros = {
        "service": "WFS",
        "version": VERSAO_WFS,
        "request": "GetFeature",
        "typeNames": EDICOES[edicao].camada,
        "outputFormat": "application/json",
        "srsName": f"EPSG:{SRID_METRICO}",
    }
    if inicio is not None:
        parametros |= {"count": TAMANHO_PAGINA, "startIndex": inicio}
    return parametros


def url_da_fonte(edicao: str) -> str:
    return f"{URL_WFS}?{urlencode(_parametros(edicao), safe=':/')}"


def _interpretar_pagina(conteudo: bytes) -> tuple[int, list]:
    try:
        dados = json.loads(conteudo.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        achado = re.search(rb"ExceptionText>([^<]{0,300})<", conteudo)
        detalhe = f": {achado[1].decode(errors='replace').strip()}" if achado else ""
        raise ErroLevantamento(f"a fonte não devolveu JSON{detalhe}") from exc
    if not isinstance(dados, dict) or not isinstance(dados.get("features"), list):
        raise ErroLevantamento("a fonte não devolveu uma FeatureCollection")
    total = dados.get("numberMatched")
    if type(total) is not int or total < 0:
        raise ErroLevantamento("a fonte não informou numberMatched")
    crs = dados.get("crs")
    if crs and not str(crs).rstrip("'} ").endswith(str(SRID_METRICO)):
        raise ErroLevantamento(f"a fonte não respondeu em EPSG:{SRID_METRICO}")
    return total, dados["features"]


def _pagina(edicao: str, inicio: int) -> tuple[int, list]:
    """Uma página do WFS, com novas tentativas. Só HTTPS e só o host da SEFIN."""
    erro = None
    for tentativa in range(TENTATIVAS):
        if tentativa:
            time.sleep(PAUSA_S * tentativa)
        try:
            return _interpretar_pagina(
                seguranca.buscar(
                    URL_WFS,
                    params=_parametros(edicao, inicio),
                    limite_bytes=LIMITE_PAGINA_BYTES,
                    hosts={HOST},
                    timeout=TIMEOUT_S,
                )
            )
        except (seguranca.ErroConector, ErroLevantamento) as exc:
            erro = exc
    raise ErroLevantamento(
        f"A página a partir do ponto {inicio} falhou {TENTATIVAS} vezes. Último erro: {erro}"
    )


def _registro(feicao) -> list:
    """``[id, classe, x, y]`` da feição; sem geometria, ``x`` e ``y`` nulos. Geometria que não é
    um ponto vai como texto, para ser contada como coordenada inválida."""
    if not isinstance(feicao, dict) or not isinstance(feicao.get("id"), str) or not feicao["id"]:
        raise ErroLevantamento("A fonte devolveu uma feição sem identificador.")
    propriedades = feicao.get("properties")
    classe = propriedades.get("CLASSE") if isinstance(propriedades, dict) else None
    geometria = feicao.get("geometry")
    x = y = None
    if geometria is not None:
        x = y = "geometria inválida"
        if isinstance(geometria, dict) and geometria.get("type") == "Point":
            coordenadas = geometria.get("coordinates")
            if isinstance(coordenadas, list) and len(coordenadas) >= 2:
                x, y = coordenadas[0], coordenadas[1]
    return [feicao["id"], str(classe or ""), x, y]


class _Conferencia:
    """Ids sem repetição e total igual ao informado pela fonte."""

    def __init__(self):
        self.ids: set[str] = set()

    def registrar(self, id_fonte: str) -> None:
        if id_fonte in self.ids:
            raise ErroLevantamento(f"Identificador repetido na fonte: {id_fonte}.")
        self.ids.add(id_fonte)

    def conferir_total(self, informado: int) -> None:
        if len(self.ids) != informado:
            raise ErroLevantamento(
                f"Total recebido ({len(self.ids)}) diferente do informado pela fonte ({informado})."
            )


def _linha(valor) -> str:
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":")) + "\n"


def baixar(edicao: str, destino: Path) -> Path:
    """Baixa a edição inteira para ``destino``. O arquivo só aparece se o download passar em todas
    as conferências; um arquivo anterior no mesmo caminho é preservado em caso de falha."""
    parcial = destino.with_name(destino.name + ".parcial")
    conferencia = _Conferencia()
    try:
        total, feicoes = _pagina(edicao, 0)
        if not 0 < total <= LIMITE_FEICOES:
            raise ErroLevantamento(f"numberMatched fora do esperado: {total}.")
        cabecalho = {
            "formato": FORMATO_ARQUIVO,
            "edicao": edicao,
            "camada": EDICOES[edicao].camada,
            "fonte_url": url_da_fonte(edicao),
            "crs": f"EPSG:{SRID_METRICO}",
            "versao_wfs": VERSAO_WFS,
            "baixado_em": timezone.now().isoformat(),
            "total": total,
        }
        # mtime=0 e sem nome: o mesmo conteúdo gera os mesmos bytes (e o mesmo SHA-256).
        with (
            open(parcial, "wb") as bruto,
            gzip.GzipFile(filename="", mode="wb", fileobj=bruto, mtime=0) as compactado,
            io.TextIOWrapper(compactado, encoding="utf-8") as saida,
        ):
            saida.write(_linha(cabecalho))
            recebidos = 0
            while feicoes:
                for feicao in feicoes:
                    registro = _registro(feicao)
                    conferencia.registrar(registro[0])
                    saida.write(_linha(registro))
                recebidos += len(feicoes)
                if recebidos >= total:
                    break
                agora, feicoes = _pagina(edicao, recebidos)
                if agora != total:
                    raise ErroLevantamento(
                        f"numberMatched mudou durante o download: de {total} para {agora}."
                    )
        conferencia.conferir_total(total)
        parcial.replace(destino)
    except OSError as exc:
        raise ErroLevantamento(f"Não foi possível gravar {destino}: {exc}") from exc
    finally:
        parcial.unlink(missing_ok=True)
    return destino


def _ler(caminho: Path) -> Iterator:
    """Cabeçalho e depois os registros do arquivo, um a um."""
    try:
        with gzip.open(caminho, "rt", encoding="utf-8") as entrada:
            for linha in entrada:
                yield json.loads(linha)
    except (OSError, EOFError, UnicodeDecodeError, ValueError) as exc:
        raise ErroLevantamento(f"Arquivo ilegível ou incompleto ({caminho}): {exc}") from exc


def _cabecalho(registros: Iterator, edicao: str) -> dict:
    cabecalho = next(registros, None)
    if not isinstance(cabecalho, dict) or cabecalho.get("formato") != FORMATO_ARQUIVO:
        raise ErroLevantamento("O arquivo não é um levantamento da SEFIN gravado por este comando.")
    if cabecalho.get("edicao") != edicao:
        raise ErroLevantamento(
            f"O arquivo é da edição {cabecalho.get('edicao')}, não da edição {edicao}."
        )
    if type(cabecalho.get("total")) is not int or cabecalho["total"] <= 0:
        raise ErroLevantamento("O arquivo não informa o total de pontos da fonte.")
    return cabecalho


def _coordenada(valor, faixa) -> bool:
    return (
        isinstance(valor, int | float)
        and not isinstance(valor, bool)
        and math.isfinite(valor)
        and faixa[0] <= valor <= faixa[1]
    )


def _sha256(caminho: Path) -> str:
    with open(caminho, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def importar(caminho: Path, edicao: str, *, inicio: float | None = None) -> LevantamentoArvores:
    """Troca os pontos da edição pelos do arquivo, numa única transação.

    Se qualquer passo falhar, nada muda. Ponto sem geometria, com coordenada inválida ou fora do
    município é descartado e contado. ``inicio`` (``time.monotonic``) faz a duração registrada
    incluir o download.
    """
    inicio = time.monotonic() if inicio is None else inicio
    dados = EDICOES[edicao]
    registros = _ler(caminho)
    cabecalho = _cabecalho(registros, edicao)
    transformacao = CoordTransform(SpatialReference(SRID_METRICO), SpatialReference(4326))
    conferencia = _Conferencia()
    contagem = {"sem_geometria": 0, "coordenada_invalida": 0, "fora_do_municipio": 0}

    with transaction.atomic():
        with connection.cursor() as cursor:
            # Duas importações da mesma edição ao mesmo tempo duplicariam os pontos.
            cursor.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", [f"levantamento:{edicao}"])
        municipio = LimiteDoMunicipio()
        resolvedor = ResolvedorDeBairro()
        anteriores = list(
            LevantamentoArvores.objects.filter(edicao=edicao).values_list("id", flat=True)
        )
        levantamento = LevantamentoArvores.objects.create(
            edicao=edicao,
            fonte=fonte(edicao),
            fonte_url=url_da_fonte(edicao),
            camada=dados.camada,
            licenca=LICENCA,
            data_referencia=dados.data_referencia,
            ingerido_em=timezone.now(),
            arquivo_sha256=_sha256(caminho),
            informadas_pela_fonte=cabecalho["total"],
            metadados={
                "src_original": f"EPSG:{SRID_METRICO} (SIRGAS 2000 / UTM 24S)",
                "datas_dos_voos": dados.datas_dos_voos,
                "versao_wfs": cabecalho.get("versao_wfs", VERSAO_WFS),
                "baixado_em": cabecalho.get("baixado_em"),
            },
        )
        PontoLevantado.objects.filter(levantamento_id__in=anteriores)._raw_delete(
            PontoLevantado.objects.db
        )

        def pontos() -> Iterator[PontoLevantado]:
            for registro in registros:
                try:
                    id_fonte, classe, x, y = registro
                    conferencia.registrar(str(id_fonte)[:80])
                except (TypeError, ValueError) as exc:
                    raise ErroLevantamento("Linha fora do formato no arquivo.") from exc
                if x is None or y is None:
                    contagem["sem_geometria"] += 1
                    continue
                if not (_coordenada(x, FAIXA_X) and _coordenada(y, FAIXA_Y)):
                    contagem["coordenada_invalida"] += 1
                    continue
                geom = Point(x, y, srid=SRID_METRICO)
                geom.transform(transformacao)
                if not municipio.contem(geom):
                    contagem["fora_do_municipio"] += 1
                    continue
                yield PontoLevantado(
                    levantamento=levantamento,
                    id_fonte=str(id_fonte)[:80],
                    classe=str(classe)[:40],
                    geom=geom,
                    bairro_id=resolvedor.id_do_ponto(geom),
                )

        importadas = 0
        # ``bulk_create`` materializa o que recebe: os blocos são cortados aqui.
        for bloco in batched(pontos(), LOTE_BULK, strict=False):
            PontoLevantado.objects.bulk_create(bloco)
            importadas += len(bloco)
        conferencia.conferir_total(cabecalho["total"])
        if not importadas:
            raise ErroLevantamento("Nenhum ponto válido: a edição anterior foi mantida.")
        levantamento.lidas = len(conferencia.ids)
        levantamento.importadas = importadas
        for campo, valor in contagem.items():
            setattr(levantamento, campo, valor)
        levantamento.duracao_s = round(time.monotonic() - inicio, 1)
        levantamento.save()
    return levantamento
