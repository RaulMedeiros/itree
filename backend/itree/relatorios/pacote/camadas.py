"""Camadas do pacote de dados para pesquisa.

Cada camada sabe: quais colunas tem (com tipo, unidade, descrição, fonte e método, que alimentam
o ``dicionario.csv``), quantas linhas terá, como gerá-las em fluxo (sem trazer tudo para a
memória), de que fontes vêm e que permissão exige. O recorte e o escopo da pessoa valem para
todas (``Recorte.filtrar``).

**Privacidade.** Nenhuma camada leva dado pessoal: nem nomes, e-mails ou telefones, nem autor,
responsável, adotante ou texto livre de ocorrência e observação. Fotos não entram, só a contagem.
"""

from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import islice

from django.contrib.gis.db.models import Extent
from django.contrib.gis.db.models.functions import AsWKB, PointOnSurface
from django.db import connection
from django.db.models import Count, F, FloatField, Func, Sum

from itree.areas_verdes.models import AreaVerde
from itree.contas.models import Usuario
from itree.deteccao.models import LoteDeteccao, Observacao
from itree.evidencias.models import EstadoEvidencia, Evidencia
from itree.iluminacao.models import LoteIluminacao, PontoIluminacao
from itree.imoveis.models import Edificacao, LoteEdificacoes
from itree.indicadores import contagem as cont
from itree.indicadores import instantaneos, regra_3_30_300
from itree.indicadores.models import IndicadorTerritorialExterno, RegistroPlantio
from itree.inventario.models import (
    ORIGENS_DETECCAO,
    UNIDADES_POR_TIPO,
    Arvore,
    LoteImportacao,
    Medida,
    TipoMedida,
)
from itree.ocorrencias.models import Ocorrencia
from itree.territorio.ficha import AreaM2
from itree.territorio.models import Territorio

from .fontes import FONTE_PLATAFORMA, Fonte, de_proveniencia
from .recorte import Recorte

TEXTO, INTEIRO, DECIMAL, BOOLEANO, DATA, DATA_HORA = (
    "texto",
    "inteiro",
    "decimal",
    "booleano",
    "data",
    "data_hora",
)
INTERNA = "Registros da plataforma iTree"


@dataclass(frozen=True)
class Coluna:
    nome: str
    tipo: str
    descricao: str
    unidade: str = ""
    fonte: str = INTERNA
    metodo: str = ""


@dataclass
class Contexto:
    usuario: Usuario
    recorte: Recorte
    contagem: str


class _X(Func):
    function = "ST_X"
    output_field = FloatField()


class _Y(Func):
    function = "ST_Y"
    output_field = FloatField()


def _lon_lat(campo: str, representativo: bool = False) -> dict:
    expr = PointOnSurface(campo) if representativo else F(campo)
    return {"_lon": _X(expr), "_lat": _Y(expr), "_wkb": AsWKB(campo)}


def _em_lotes(iterador: Iterator[dict], tamanho: int = 2000) -> Iterator[list[dict]]:
    while bloco := list(islice(iterador, tamanho)):
        yield bloco


def _ponto(linha: dict) -> dict:
    """Troca ``_lon``/``_lat`` pelas colunas ``longitude`` e ``latitude`` (6 casas)."""
    lon, lat = linha.pop("_lon"), linha.pop("_lat")
    linha["longitude"] = round(lon, 6) if lon is not None else None
    linha["latitude"] = round(lat, 6) if lat is not None else None
    return linha


def _contagem_por(modelo_qs, campo: str, ids) -> dict:
    return {
        r[campo]: r["n"]
        for r in modelo_qs.filter(**{f"{campo}__in": ids})
        .values(campo)
        .annotate(n=Count("pk"))
        .order_by()
    }


def _fotos(campo: str, ids: list) -> dict:
    """Quantas fotos disponíveis cada item tem. As fotos em si nunca entram no pacote."""
    return _contagem_por(Evidencia.objects.filter(estado=EstadoEvidencia.DISPONIVEL), campo, ids)


COL_LON = Coluna(
    "longitude",
    DECIMAL,
    "Longitude do ponto (WGS 84).",
    unidade="graus",
    metodo="6 casas decimais.",
)
COL_LAT = Coluna(
    "latitude", DECIMAL, "Latitude do ponto (WGS 84).", unidade="graus", metodo="6 casas decimais."
)


class Camada:
    id = ""
    titulo = ""
    descricao = ""
    geometria = "POINT"
    permissao = "inventario.ler"
    # Bytes aproximados por linha no ZIP (CSV + GeoPackage, compactados); só para a estimativa.
    bytes_por_linha = 250
    filtro = ""

    def __init__(self, ctx: Contexto):
        self.ctx = ctx

    def colunas(self) -> list[Coluna]:
        raise NotImplementedError

    def consulta(self):
        return None

    def contar(self) -> int:
        return self.consulta().count()

    def linhas(self) -> Iterator[dict]:
        raise NotImplementedError

    def extensao(self):
        consulta = self.consulta()
        return consulta.aggregate(e=Extent(self.campo_geom))["e"] if consulta is not None else None

    campo_geom = "geom"

    def fontes(self) -> list[Fonte]:
        return [FONTE_PLATAFORMA]

    def observacoes(self) -> str:
        return ""


def _fontes_de_deteccao(recorte: Recorte) -> list[Fonte]:
    lotes = LoteDeteccao.objects.filter(observacoes__geom__intersects=recorte.geom).distinct()
    saida = []
    for lote in (
        lotes.order_by("projeto_origem", "versao_modelo")
        .values("projeto_origem", "versao_modelo")
        .distinct()
    ):
        saida.append(
            Fonte(
                fonte=f"Detecção automática: projeto {lote['projeto_origem']}, "
                f"modelo {lote['versao_modelo']}",
                licenca="Não declarada",
            )
        )
    return saida


class Arvores(Camada):
    id = "arvores"
    titulo = "Árvores"
    descricao = (
        "Árvores ativas, com localização e origem conhecida (registro válido), dentro do recorte."
    )
    geometria = "POINT"
    permissao = "inventario.ler"
    bytes_por_linha = 330

    def consulta(self):
        qs = instantaneos.arvores_validas(Arvore.objects.all())
        qs = self.ctx.recorte.filtrar(qs, "geom", "bairro_id")
        return cont.filtrar(qs, self.ctx.contagem)

    def observacoes(self) -> str:
        return (
            "Contagem: " + cont.ROTULOS[self.ctx.contagem] + ". Registro válido: situação ativa, "
            "com geometria e origem da localização."
        )

    def colunas(self) -> list[Coluna]:
        cols = [
            Coluna("id", TEXTO, "Identificador único da árvore (UUID)."),
            Coluna("codigo", TEXTO, "Código legível da árvore (ARV-000000)."),
            Coluna("especie_cientifico", TEXTO, "Nome científico da espécie, quando identificada."),
            Coluna(
                "especie_comum",
                TEXTO,
                "Primeiro nome popular do catálogo de espécies.",
                metodo="Primeiro item de `nomes_comuns` da espécie.",
            ),
            Coluna("especie_familia", TEXTO, "Família botânica da espécie."),
            Coluna(
                "especie_estado",
                TEXTO,
                "Confiança na identificação da espécie: confirmada, sugerida_ia, informada ou "
                "nao_identificada.",
            ),
            Coluna(
                "condicao_aparente",
                TEXTO,
                "Condição aparente da última inspeção validada (boa, regular, ruim, morta). É o "
                "que foi observado, não diagnóstico.",
            ),
            Coluna("condicao_aparente_em", DATA_HORA, "Quando a condição aparente foi registrada."),
        ]
        for tipo in TipoMedida:
            unidade = UNIDADES_POR_TIPO[tipo]
            rotulo = tipo.label
            cols += [
                Coluna(
                    f"{tipo.value}_{unidade}",
                    DECIMAL,
                    f"{rotulo}: medida mais recente aplicada ao cadastro.",
                    unidade=unidade,
                    metodo="Medida aplicada de data de medição mais recente (RN-INV-002).",
                ),
                Coluna(
                    f"{tipo.value}_origem",
                    TEXTO,
                    f"Origem da medida de {rotulo.lower()}: medido, estimado, inferido ou "
                    "importado.",
                ),
                Coluna(
                    f"{tipo.value}_data",
                    DATA,
                    f"Data da medição de {rotulo.lower()}.",
                ),
            ]
        cols += [
            Coluna(
                "origem_registro",
                TEXTO,
                "Como o registro entrou: web, app, importacao, deteccao_satelite ou "
                "deteccao_video.",
            ),
            Coluna(
                "localizacao_origem",
                TEXTO,
                "Como a localização foi obtida: gps_campo, importada, estimada_web, "
                "geocodificada ou detectada.",
            ),
            Coluna("precisao_m", DECIMAL, "Precisão horizontal informada.", unidade="m"),
            Coluna(
                "confirmada",
                BOOLEANO,
                "Falso só para árvore detectada automaticamente e ainda sem revisão humana.",
            ),
            Coluna(
                "confianca",
                DECIMAL,
                "Confiança da detecção automática (0 a 1); vazia nas árvores não detectadas.",
            ),
            Coluna("confirmada_em", DATA_HORA, "Quando a árvore foi confirmada."),
            Coluna("bairro_id", TEXTO, "Identificador do bairro que contém a árvore."),
            Coluna(
                "bairro",
                TEXTO,
                "Nome do bairro que contém o ponto.",
                fonte="Limites oficiais dos bairros (ver fontes.csv)",
                metodo="Bairro derivado da geometria da árvore, nunca informado à mão.",
            ),
            Coluna("data_plantio", DATA, "Data de plantio, quando conhecida (veja a precisão)."),
            Coluna(
                "data_plantio_precisao",
                TEXTO,
                "Precisão da data de plantio: dia, mes, ano ou estimada.",
            ),
            Coluna("data_plantio_fonte", TEXTO, "De onde veio a data de plantio."),
            Coluna("cadastrada_em", DATA_HORA, "Quando o registro foi criado no iTree."),
            Coluna("atualizada_em", DATA_HORA, "Última alteração do registro."),
            Coluna("ultima_inspecao_em", DATA_HORA, "Data da inspeção validada mais recente."),
            Coluna(
                "ultima_vez_vista_em",
                DATA_HORA,
                "Captura mais recente em que uma detecção automática viu a árvore.",
            ),
            Coluna(
                "n_fotos",
                INTEIRO,
                "Quantidade de fotos disponíveis da árvore. As fotos não fazem parte do pacote.",
            ),
            Coluna(
                "n_observacoes_deteccao",
                INTEIRO,
                "Quantidade de observações de detecção automática da árvore.",
            ),
            COL_LON,
            COL_LAT,
        ]
        return cols

    def fontes(self) -> list[Fonte]:
        recorte = self.ctx.recorte
        saida = [FONTE_PLATAFORMA]
        lotes = LoteImportacao.objects.filter(
            pk__in=self.consulta().exclude(lote=None).values("lote_id").distinct()
        )
        for lote in lotes.values("fonte", "fonte_url", "data_referencia").distinct():
            saida.append(
                Fonte(
                    fonte=lote["fonte"],
                    url=lote["fonte_url"],
                    licenca="Não declarada",
                    data_referencia=lote["data_referencia"],
                )
            )
        if self.consulta().filter(origem_registro__in=ORIGENS_DETECCAO).exists():
            saida += _fontes_de_deteccao(recorte)
        return saida

    def linhas(self) -> Iterator[dict]:
        base = (
            self.consulta()
            .annotate(**_lon_lat("geom"))
            .order_by("numero")
            .values(
                "id",
                "numero",
                "especie__nome_cientifico",
                "especie__nomes_comuns",
                "especie__familia",
                "especie_estado",
                "condicao_aparente",
                "condicao_aparente_em",
                "origem_registro",
                "localizacao_origem",
                "precisao_m",
                "confirmada",
                "confianca",
                "confirmada_em",
                "bairro_id",
                "bairro__nome",
                "criado_em",
                "data_plantio",
                "data_plantio_precisao",
                "data_plantio_fonte",
                "atualizado_em",
                "ultima_inspecao_em",
                "ultima_vez_vista_em",
                "_lon",
                "_lat",
                "_wkb",
            )
        )
        for bloco in _em_lotes(base.iterator(chunk_size=2000)):
            ids = [r["id"] for r in bloco]
            medidas: dict = defaultdict(dict)
            for aid, tipo, valor, origem, data in (
                Medida.objects.filter(arvore_id__in=ids, aplicada=True)
                .order_by(
                    "arvore_id", "tipo", F("data_medicao").desc(nulls_last=True), "-criado_em"
                )
                .distinct("arvore_id", "tipo")
                .values_list("arvore_id", "tipo", "valor", "origem", "data_medicao")
            ):
                medidas[aid][tipo] = (valor, origem, data)
            fotos = _fotos("arvore_id", ids)
            observacoes = _contagem_por(Observacao.objects.all(), "arvore_id", ids)
            for r in bloco:
                comuns = r["especie__nomes_comuns"] or []
                linha = {
                    "id": str(r["id"]),
                    "codigo": f"ARV-{r['numero']:06d}" if r["numero"] else "ARV-?",
                    "especie_cientifico": r["especie__nome_cientifico"],
                    "especie_comum": comuns[0] if comuns else None,
                    "especie_familia": r["especie__familia"],
                    "especie_estado": r["especie_estado"],
                    "condicao_aparente": r["condicao_aparente"],
                    "condicao_aparente_em": r["condicao_aparente_em"],
                    "origem_registro": r["origem_registro"],
                    "localizacao_origem": r["localizacao_origem"],
                    "precisao_m": r["precisao_m"],
                    "confirmada": r["confirmada"],
                    "confianca": r["confianca"],
                    "confirmada_em": r["confirmada_em"],
                    "bairro_id": str(r["bairro_id"]) if r["bairro_id"] else None,
                    "bairro": r["bairro__nome"],
                    "data_plantio": r["data_plantio"],
                    "data_plantio_precisao": r["data_plantio_precisao"] or "",
                    "data_plantio_fonte": r["data_plantio_fonte"] or "",
                    "cadastrada_em": r["criado_em"],
                    "atualizada_em": r["atualizado_em"],
                    "ultima_inspecao_em": r["ultima_inspecao_em"],
                    "ultima_vez_vista_em": r["ultima_vez_vista_em"],
                    "n_fotos": fotos.get(r["id"], 0),
                    "n_observacoes_deteccao": observacoes.get(r["id"], 0),
                    "_lon": r["_lon"],
                    "_lat": r["_lat"],
                    "_wkb": r["_wkb"],
                }
                for tipo in TipoMedida:
                    valor, origem, data = medidas.get(r["id"], {}).get(tipo.value, (None,) * 3)
                    linha[f"{tipo.value}_{UNIDADES_POR_TIPO[tipo]}"] = valor
                    linha[f"{tipo.value}_origem"] = origem
                    linha[f"{tipo.value}_data"] = data
                yield _ponto(linha)


class Ocorrencias(Camada):
    id = "ocorrencias"
    titulo = "Ocorrências"
    descricao = (
        "Ocorrências registradas no recorte, sem dados pessoais: sem autor, responsável, "
        "endereço nem texto livre."
    )
    geometria = "POINT"
    permissao = "ocorrencias.ler"
    bytes_por_linha = 220

    def consulta(self):
        return self.ctx.recorte.filtrar(Ocorrencia.objects.all(), "geom", "bairro_id")

    def colunas(self) -> list[Coluna]:
        return [
            Coluna("id", TEXTO, "Identificador único da ocorrência (UUID)."),
            Coluna("codigo", TEXTO, "Código legível (OCO-000000)."),
            Coluna("tipo", TEXTO, "Tipo da ocorrência, do catálogo configurável."),
            Coluna(
                "estado",
                TEXTO,
                "Estado: aberta, em_triagem, encaminhada, em_atendimento, concluida ou cancelada.",
            ),
            Coluna("prioridade", TEXTO, "Prioridade operacional definida pela gestão, se houver."),
            Coluna(
                "risco_confirmado",
                BOOLEANO,
                "Verdadeiro quando uma avaliação técnica competente confirmou risco.",
            ),
            Coluna(
                "origem",
                TEXTO,
                "Como a ocorrência entrou: web, app, importacao, alerta ou inspecao.",
            ),
            Coluna("arvore_id", TEXTO, "Árvore vinculada, quando há."),
            Coluna("bairro_id", TEXTO, "Identificador do bairro que contém a ocorrência."),
            Coluna(
                "bairro",
                TEXTO,
                "Nome do bairro.",
                fonte="Limites oficiais dos bairros (ver fontes.csv)",
            ),
            Coluna("registrada_em", DATA_HORA, "Quando a ocorrência foi registrada."),
            Coluna("concluida_em", DATA_HORA, "Quando foi concluída."),
            Coluna("prazo", DATA, "Prazo de atendimento definido pela gestão."),
            Coluna(
                "n_fotos",
                INTEIRO,
                "Quantidade de fotos disponíveis. As fotos não fazem parte do pacote.",
            ),
            COL_LON,
            COL_LAT,
        ]

    def linhas(self) -> Iterator[dict]:
        base = (
            self.consulta()
            .annotate(**_lon_lat("geom"))
            .order_by("numero")
            .values(
                "id", "numero", "tipo__nome", "estado", "prioridade", "risco_confirmado",
                "origem", "arvore_id", "bairro_id", "bairro__nome", "criado_em",
                "concluida_em", "prazo", "_lon", "_lat", "_wkb",
            )
        )  # fmt: skip
        for bloco in _em_lotes(base.iterator(chunk_size=2000)):
            fotos = _fotos("ocorrencia_id", [r["id"] for r in bloco])
            for r in bloco:
                yield _ponto(
                    {
                        "id": str(r["id"]),
                        "codigo": f"OCO-{r['numero']:06d}" if r["numero"] else "OCO-?",
                        "tipo": r["tipo__nome"],
                        "estado": r["estado"],
                        "prioridade": r["prioridade"],
                        "risco_confirmado": r["risco_confirmado"],
                        "origem": r["origem"],
                        "arvore_id": str(r["arvore_id"]) if r["arvore_id"] else None,
                        "bairro_id": str(r["bairro_id"]) if r["bairro_id"] else None,
                        "bairro": r["bairro__nome"],
                        "registrada_em": r["criado_em"],
                        "concluida_em": r["concluida_em"],
                        "prazo": r["prazo"],
                        "n_fotos": fotos.get(r["id"], 0),
                        "_lon": r["_lon"],
                        "_lat": r["_lat"],
                        "_wkb": r["_wkb"],
                    }
                )


class Deteccoes(Camada):
    id = "deteccoes"
    titulo = "Detecções (observações)"
    descricao = (
        "Observações de detecção automática (satélite e vídeo de rua) dentro do recorte: cada "
        "passagem de um lote por uma árvore, com confiança e data da captura."
    )
    geometria = "POINT"
    permissao = "deteccao.ler"
    bytes_por_linha = 260

    def consulta(self):
        qs = self.ctx.recorte.filtrar(Observacao.objects.all(), "geom", "arvore__bairro_id")
        if self.ctx.contagem == cont.CONFIRMADAS:
            qs = qs.filter(arvore__confirmada=True)
        return qs

    def observacoes(self) -> str:
        return "Com a contagem `confirmadas`, só observações de árvores confirmadas."

    def colunas(self) -> list[Coluna]:
        return [
            Coluna("id", TEXTO, "Identificador único da observação (UUID)."),
            Coluna("arvore_id", TEXTO, "Árvore que a observação criou ou a que se juntou."),
            Coluna("arvore_codigo", TEXTO, "Código legível da árvore (ARV-000000)."),
            Coluna("projeto_origem", TEXTO, "Projeto de detecção que enviou o lote."),
            Coluna("versao_modelo", TEXTO, "Versão do modelo de detecção."),
            Coluna("sensor", TEXTO, "Sensor: satelite ou video_rua."),
            Coluna("resultado", TEXTO, "criou (nova árvore) ou juntou (árvore existente)."),
            Coluna(
                "confianca",
                DECIMAL,
                "Confiança da detecção (0 a 1).",
                fonte="Projeto de detecção (ver fontes.csv)",
            ),
            Coluna("capturada_em", DATA, "Data da captura das imagens."),
            Coluna(
                "incerteza_m", DECIMAL, "Incerteza horizontal da posição detectada.", unidade="m"
            ),
            Coluna("bairro", TEXTO, "Bairro da árvore observada."),
            Coluna(
                "n_fotos",
                INTEIRO,
                "Quantidade de fotos disponíveis da observação. As fotos não fazem parte do "
                "pacote.",
            ),
            COL_LON,
            COL_LAT,
        ]

    def fontes(self) -> list[Fonte]:
        return _fontes_de_deteccao(self.ctx.recorte) or [FONTE_PLATAFORMA]

    def linhas(self) -> Iterator[dict]:
        base = (
            self.consulta()
            .annotate(**_lon_lat("geom"))
            .order_by("capturada_em", "id")
            .values(
                "id", "arvore_id", "arvore__numero", "lote__projeto_origem", "lote__versao_modelo",
                "sensor", "resultado", "confianca", "capturada_em", "incerteza_m",
                "arvore__bairro__nome", "_lon", "_lat", "_wkb",
            )
        )  # fmt: skip
        for bloco in _em_lotes(base.iterator(chunk_size=2000)):
            fotos = _fotos("observacao_id", [r["id"] for r in bloco])
            for r in bloco:
                n = r["arvore__numero"]
                yield _ponto(
                    {
                        "id": str(r["id"]),
                        "arvore_id": str(r["arvore_id"]),
                        "arvore_codigo": f"ARV-{n:06d}" if n else "ARV-?",
                        "projeto_origem": r["lote__projeto_origem"],
                        "versao_modelo": r["lote__versao_modelo"],
                        "sensor": r["sensor"],
                        "resultado": r["resultado"],
                        "confianca": r["confianca"],
                        "capturada_em": r["capturada_em"],
                        "incerteza_m": r["incerteza_m"],
                        "bairro": r["arvore__bairro__nome"],
                        "n_fotos": fotos.get(r["id"], 0),
                        "_lon": r["_lon"],
                        "_lat": r["_lat"],
                        "_wkb": r["_wkb"],
                    }
                )


class Edificacoes(Camada):
    id = "edificacoes"
    titulo = "Edificações"
    descricao = (
        "Contornos de edificações (Google Open Buildings v3) com centro dentro do recorte. É a "
        "camada mais pesada: em Fortaleza são cerca de 700 mil contornos."
    )
    geometria = "POLYGON"
    permissao = "mapa.ler"
    campo_geom = "centro"
    bytes_por_linha = 420

    def consulta(self):
        return self.ctx.recorte.filtrar(Edificacao.objects.all(), "centro", "bairro_id")

    def extensao(self):
        return self.consulta().aggregate(e=Extent("geom"))["e"]

    def colunas(self) -> list[Coluna]:
        origem = "Edificações (ver fontes.csv)"
        return [
            Coluna("id", INTEIRO, "Identificador numérico da edificação no iTree.", fonte=origem),
            Coluna("codigo_externo", TEXTO, "Plus code da edificação na fonte.", fonte=origem),
            Coluna("fonte", TEXTO, "Fonte do contorno: open_buildings ou osm.", fonte=origem),
            Coluna(
                "area_m2",
                DECIMAL,
                "Área do contorno informada pela fonte.",
                unidade="m²",
                fonte=origem,
            ),
            Coluna(
                "confianca",
                DECIMAL,
                "Confiança da fonte de que é uma edificação (0 a 1).",
                fonte=origem,
            ),
            Coluna(
                "uso",
                TEXTO,
                "Uso predominante do lote que contém o centro: residencial, nao_residencial, "
                "misto ou territorial. Vazio sem classificação.",
                fonte="Uso predominante por lote, SEFIN 2022 (ver fontes.csv)",
                metodo="Uso do lote que contém o centro da edificação.",
            ),
            Coluna("bairro_id", TEXTO, "Identificador do bairro que contém o centro."),
            Coluna("bairro", TEXTO, "Nome do bairro."),
            Coluna(
                "longitude",
                DECIMAL,
                "Longitude do centro (ponto dentro do polígono).",
                unidade="graus",
                fonte=origem,
            ),
            Coluna(
                "latitude",
                DECIMAL,
                "Latitude do centro (ponto dentro do polígono).",
                unidade="graus",
                fonte=origem,
            ),
        ]

    def fontes(self) -> list[Fonte]:
        lotes = LoteEdificacoes.objects.filter(pk__in=self.consulta().values("lote_id").distinct())
        return de_proveniencia(lotes, fonte="fonte_texto", versao=None) or [FONTE_PLATAFORMA]

    def linhas(self) -> Iterator[dict]:
        base = (
            self.consulta()
            .annotate(_lon=_X("centro"), _lat=_Y("centro"), _wkb=AsWKB("geom"))
            .order_by("id")
            .values(
                "id", "codigo_externo", "fonte", "area_m2", "confianca", "uso", "bairro_id",
                "bairro__nome", "_lon", "_lat", "_wkb",
            )
        )  # fmt: skip
        for r in base.iterator(chunk_size=5000):
            yield _ponto(
                {
                    "id": r["id"],
                    "codigo_externo": r["codigo_externo"],
                    "fonte": r["fonte"],
                    "area_m2": r["area_m2"],
                    "confianca": r["confianca"],
                    "uso": r["uso"],
                    "bairro_id": str(r["bairro_id"]) if r["bairro_id"] else None,
                    "bairro": r["bairro__nome"],
                    "_lon": r["_lon"],
                    "_lat": r["_lat"],
                    "_wkb": r["_wkb"],
                }
            )


class Iluminacao(Camada):
    id = "iluminacao"
    titulo = "Iluminação pública"
    descricao = "Pontos de serviço da iluminação pública (SEINF) dentro do recorte."
    geometria = "POINT"
    permissao = "mapa.ler"
    bytes_por_linha = 200

    def consulta(self):
        return self.ctx.recorte.filtrar(PontoIluminacao.objects.all(), "geom", "bairro_id")

    def colunas(self) -> list[Coluna]:
        origem = "Iluminação pública, SEINF (ver fontes.csv)"
        return [
            Coluna("codigo", TEXTO, "Código do ponto de serviço na fonte.", fonte=origem),
            Coluna("regional", TEXTO, "Regional, como na fonte.", fonte=origem),
            Coluna("bairro_fonte", TEXTO, "Bairro, como escrito na fonte.", fonte=origem),
            Coluna("bairro_id", TEXTO, "Identificador do bairro oficial que contém o ponto."),
            Coluna(
                "bairro",
                TEXTO,
                "Nome do bairro oficial.",
                metodo="Bairro resolvido pela geometria do ponto.",
            ),
            Coluna("logradouro", TEXTO, "Logradouro, como na fonte.", fonte=origem),
            Coluna("poste_tipo", TEXTO, "Tipo do poste, sem a faixa de altura.", fonte=origem),
            Coluna(
                "altura_poste_min_m", DECIMAL, "Altura mínima do poste.", unidade="m", fonte=origem
            ),
            Coluna(
                "altura_poste_max_m", DECIMAL, "Altura máxima do poste.", unidade="m", fonte=origem
            ),
            Coluna("n_lampadas", INTEIRO, "Quantidade de lâmpadas do ponto.", fonte=origem),
            Coluna(
                "potencia_nominal_total_w",
                DECIMAL,
                "Soma das potências nominais das lâmpadas do ponto.",
                unidade="W",
                fonte=origem,
                metodo="Soma de `potencia_nominal_w` das lâmpadas.",
            ),
            Coluna(
                "tipos_lampada",
                TEXTO,
                "Tipos de lâmpada do ponto, separados por ponto e vírgula.",
                fonte=origem,
            ),
            COL_LON,
            COL_LAT,
        ]

    def fontes(self) -> list[Fonte]:
        lotes = LoteIluminacao.objects.filter(pk__in=self.consulta().values("lote_id").distinct())
        return de_proveniencia(lotes) or [FONTE_PLATAFORMA]

    def linhas(self) -> Iterator[dict]:
        base = (
            self.consulta()
            .annotate(**_lon_lat("geom"))
            .order_by("codigo")
            .values(
                "codigo", "regional", "bairro_fonte", "bairro_id", "bairro__nome", "logradouro",
                "poste_tipo", "altura_poste_min_m", "altura_poste_max_m", "lampadas",
                "_lon", "_lat", "_wkb",
            )
        )  # fmt: skip
        for r in base.iterator(chunk_size=5000):
            lampadas = [x for x in (r["lampadas"] or []) if isinstance(x, dict)]
            potencias = []
            for x in lampadas:
                try:
                    potencias.append(float(x.get("potencia_nominal_w")))
                except (TypeError, ValueError):
                    continue
            tipos = sorted({str(x["tipo"]) for x in lampadas if x.get("tipo")})
            yield _ponto(
                {
                    "codigo": r["codigo"],
                    "regional": r["regional"],
                    "bairro_fonte": r["bairro_fonte"],
                    "bairro_id": str(r["bairro_id"]) if r["bairro_id"] else None,
                    "bairro": r["bairro__nome"],
                    "logradouro": r["logradouro"],
                    "poste_tipo": r["poste_tipo"],
                    "altura_poste_min_m": r["altura_poste_min_m"],
                    "altura_poste_max_m": r["altura_poste_max_m"],
                    "n_lampadas": len(lampadas),
                    "potencia_nominal_total_w": sum(potencias) if potencias else None,
                    "tipos_lampada": "; ".join(tipos),
                    "_lon": r["_lon"],
                    "_lat": r["_lat"],
                    "_wkb": r["_wkb"],
                }
            )


class AreasVerdes(Camada):
    id = "areas_verdes"
    titulo = "Áreas verdes"
    descricao = (
        "Praças, parques urbanos e unidades de conservação que tocam o recorte. É camada de "
        "contexto, com a proveniência de cada feição."
    )
    geometria = "MULTIPOLYGON"
    permissao = "inventario.ler"
    bytes_por_linha = 1500

    def consulta(self):
        return self.ctx.recorte.filtrar(AreaVerde.objects.all(), "geom")

    def colunas(self) -> list[Coluna]:
        origem = "Áreas verdes oficiais (ver fontes.csv)"
        return [
            Coluna("id", TEXTO, "Identificador único da área verde (UUID).", fonte=origem),
            Coluna("tipo", TEXTO, "praca, parque ou unidade_conservacao.", fonte=origem),
            Coluna(
                "subtipo",
                TEXTO,
                "Só nas praças: praca, areninha, calcadao, rotatoria ou sem_denominacao.",
                fonte=origem,
                metodo="Derivado do nome da praça.",
            ),
            Coluna("nome", TEXTO, "Nome oficial.", fonte=origem),
            Coluna("nome_popular", TEXTO, "Nome popular, quando a fonte traz.", fonte=origem),
            Coluna(
                "codigo_externo",
                TEXTO,
                "Identificador do registro na fonte, quando há.",
                fonte=origem,
            ),
            Coluna(
                "orgao_gestor", TEXTO, "Órgão que a fonte indica como responsável.", fonte=origem
            ),
            Coluna("esfera", TEXTO, "Esfera administrativa informada pela fonte.", fonte=origem),
            Coluna(
                "codigo_cnuc",
                TEXTO,
                "Código no Cadastro Nacional de UCs (MMA), quando casado.",
                fonte="CNUC, MMA",
            ),
            Coluna("ato_legal", TEXTO, "Ato legal de criação, quando informado.", fonte=origem),
            Coluna(
                "area_informada_m2",
                DECIMAL,
                "Área informada pela fonte.",
                unidade="m²",
                fonte=origem,
            ),
            Coluna(
                "area_calculada_m2",
                DECIMAL,
                "Área calculada do polígono.",
                unidade="m²",
                metodo="ST_Area sobre a geografia (esferoide WGS 84).",
            ),
            Coluna("fonte", TEXTO, "Fonte da feição (órgão e conjunto de dados).", fonte=origem),
            Coluna("licenca", TEXTO, "Licença ou termos de uso da fonte.", fonte=origem),
            Coluna("data_referencia", DATA, "Data do dado na fonte.", fonte=origem),
            Coluna("ingerido_em", DATA_HORA, "Quando o dado foi ingerido no iTree."),
            Coluna(
                "longitude",
                DECIMAL,
                "Longitude de um ponto dentro da área.",
                unidade="graus",
                metodo="Ponto na superfície do polígono (ST_PointOnSurface).",
            ),
            Coluna(
                "latitude",
                DECIMAL,
                "Latitude de um ponto dentro da área.",
                unidade="graus",
                metodo="Ponto na superfície do polígono (ST_PointOnSurface).",
            ),
        ]

    def fontes(self) -> list[Fonte]:
        return de_proveniencia(self.consulta()) or [FONTE_PLATAFORMA]

    def linhas(self) -> Iterator[dict]:
        base = (
            self.consulta()
            .annotate(**_lon_lat("geom", representativo=True), _area=AreaM2(F("geom")))
            .order_by("tipo", "nome", "id")
            .values(
                "id", "tipo", "subtipo", "nome", "nome_popular", "codigo_externo", "orgao_gestor",
                "esfera", "codigo_cnuc", "ato_legal", "area_m2", "_area", "fonte", "licenca",
                "data_referencia", "ingerido_em", "_lon", "_lat", "_wkb",
            )
        )  # fmt: skip
        for r in base.iterator(chunk_size=1000):
            yield _ponto(
                {
                    "id": str(r["id"]),
                    "tipo": r["tipo"],
                    "subtipo": r["subtipo"],
                    "nome": r["nome"],
                    "nome_popular": r["nome_popular"],
                    "codigo_externo": r["codigo_externo"],
                    "orgao_gestor": r["orgao_gestor"],
                    "esfera": r["esfera"],
                    "codigo_cnuc": r["codigo_cnuc"],
                    "ato_legal": r["ato_legal"],
                    "area_informada_m2": r["area_m2"],
                    "area_calculada_m2": round(r["_area"], 1) if r["_area"] is not None else None,
                    "fonte": r["fonte"],
                    "licenca": r["licenca"] or None,
                    "data_referencia": r["data_referencia"],
                    "ingerido_em": r["ingerido_em"],
                    "_lon": r["_lon"],
                    "_lat": r["_lat"],
                    "_wkb": r["_wkb"],
                }
            )


class Bairros(Camada):
    """Limites dos bairros e **todos** os indicadores por bairro, uma coluna por indicador."""

    id = "bairros"
    titulo = "Bairros e indicadores"
    descricao = (
        "Limites dos bairros do recorte e todos os indicadores por bairro (população, densidade, "
        "renda, IDH, Censo do entorno, árvores por 1.000 habitantes, 3-30-300, iluminação, "
        "plantio...), uma coluna por indicador. Os indicadores valem para o bairro inteiro, "
        "mesmo que o recorte o corte (veja `bairro_inteiro_no_recorte`)."
    )
    geometria = "MULTIPOLYGON"
    permissao = "inventario.ler"
    bytes_por_linha = 6000

    def __init__(self, ctx: Contexto):
        super().__init__(ctx)
        self._indicadores: dict | None = None

    def consulta(self):
        return self.ctx.recorte.bairros_da_camada()

    def contar(self) -> int:
        return self.consulta().count()

    def _externos(self) -> dict:
        """{indicador: {"linha": primeira linha (metadados), "valores": {bairro_id: valor}}}."""
        if self._indicadores is None:
            ids = list(self.consulta().values_list("pk", flat=True))
            saida: dict = {}
            linhas = IndicadorTerritorialExterno.objects.filter(territorio_id__in=ids).order_by(
                "indicador", "territorio__nome"
            )
            for i in linhas:
                item = saida.setdefault(i.indicador, {"linha": i, "valores": {}, "fontes": set()})
                valor = i.valor if i.valor is not None else i.numerador
                item["valores"][i.territorio_id] = float(valor) if valor is not None else None
                item["fontes"].add(
                    Fonte(
                        fonte=i.fonte,
                        url=i.fonte_url,
                        licenca=i.licenca,
                        data_referencia=i.data_referencia,
                        ingerido_em=i.ingerido_em,
                        versao=i.versao,
                    )
                )
            self._indicadores = saida
        return self._indicadores

    def colunas(self) -> list[Coluna]:
        limites = "Limites oficiais dos bairros (ver fontes.csv)"
        cols = [
            Coluna("id", TEXTO, "Identificador único do bairro (UUID).", fonte=limites),
            Coluna(
                "codigo",
                TEXTO,
                "Código do bairro na fonte (IBGE, quando informado).",
                fonte=limites,
            ),
            Coluna("nome", TEXTO, "Nome do bairro.", fonte=limites),
            Coluna("regional", TEXTO, "Regional a que o bairro pertence.", fonte=limites),
            Coluna(
                "area_km2",
                DECIMAL,
                "Área do bairro.",
                unidade="km²",
                fonte=limites,
                metodo="ST_Area sobre a geografia (esferoide WGS 84).",
            ),
            Coluna(
                "bairro_inteiro_no_recorte",
                BOOLEANO,
                "Verdadeiro quando o bairro está inteiro dentro do recorte e do seu escopo. Falso "
                "quando só uma parte entrou: as camadas de pontos trazem só os itens do recorte, "
                "mas os indicadores desta tabela são do bairro inteiro.",
                metodo="Bairro contido na geometria do recorte (com folga de cerca de 1 mm).",
            ),
            Coluna(
                "arvores_total",
                INTEIRO,
                "Árvores válidas do bairro (todas), no seu escopo.",
                metodo="Árvores ativas, com localização e origem, contadas pelo bairro gravado.",
            ),
            Coluna(
                "arvores_confirmadas",
                INTEIRO,
                "Árvores válidas do bairro confirmadas por inspeção ou revisão humana.",
                metodo="Mesma contagem, só `confirmada = verdadeiro`.",
            ),
            Coluna(
                "arvores_contagem",
                INTEIRO,
                f"Árvores na contagem escolhida para o pacote ({cont.ROTULOS[self.ctx.contagem]}).",
            ),
            Coluna(
                "arvores_por_mil_habitantes",
                DECIMAL,
                "Árvores cadastradas por 1.000 habitantes. Indicador complementar e provisório: "
                "o inventário é parcial, então valor baixo pode indicar falta de cadastro.",
                unidade="árvores/1.000 hab.",
                fonte="Inventário do iTree e Censo 2022, IBGE (população)",
                metodo="`arvores_contagem` × 1.000 ÷ `populacao_censo`, arredondado a 2 casas.",
            ),
            Coluna(
                "habitantes_por_arvore",
                DECIMAL,
                "Habitantes por árvore cadastrada (inverso do indicador acima).",
                unidade="hab./árvore",
                fonte="Inventário do iTree e Censo 2022, IBGE (população)",
                metodo="`populacao_censo` ÷ `arvores_contagem`, arredondado a 1 casa.",
            ),
        ]
        for chave, item in sorted(self._externos().items()):
            i = item["linha"]
            cols.append(
                Coluna(
                    chave,
                    DECIMAL,
                    i.definicao,
                    unidade=i.unidade,
                    fonte=i.fonte + (f" ({i.fonte_url})" if i.fonte_url else ""),
                    metodo=i.metodo,
                )
            )
        regra = (
            "Regra 3-30-300 (Konijnendijk, 2022), cálculo do iTree (docs/indicadores/3-30-300.md)"
        )
        metodo = (
            "Último cálculo gravado do bairro, na contagem escolhida; vazio sem cálculo ou sem "
            "a fonte de uma das partes."
        )
        cols += [
            Coluna(
                "regra_data", DATA, "Dia do cálculo da regra 3-30-300.", fonte=regra, metodo=metodo
            ),
            Coluna(
                "regra_edificacoes",
                INTEIRO,
                "Edificações da base de cálculo no bairro.",
                fonte=regra,
                metodo=metodo,
            ),
            Coluna(
                "regra_3_pct",
                DECIMAL,
                "Percentual de edificações com 3 árvores ou mais a até 30 m.",
                unidade="%",
                fonte=regra,
                metodo=metodo,
            ),
            Coluna(
                "regra_30_pct",
                DECIMAL,
                "Cobertura vegetal do bairro (pixels de NDVI de 10 m acima do limiar).",
                unidade="%",
                fonte=regra,
                metodo=metodo,
            ),
            Coluna(
                "regra_300_pct",
                DECIMAL,
                "Percentual de edificações a até 300 m de área verde pública de 0,5 ha ou mais.",
                unidade="%",
                fonte=regra,
                metodo=metodo,
            ),
            Coluna(
                "pontos_iluminacao",
                INTEIRO,
                "Pontos de iluminação pública no bairro.",
                fonte="Iluminação pública, SEINF (ver fontes.csv)",
                metodo="Contagem de pontos pelo bairro oficial resolvido pela geometria.",
            ),
            Coluna(
                "areas_verdes",
                INTEIRO,
                "Áreas verdes (praças, parques, UCs) que tocam o bairro.",
                fonte="Áreas verdes oficiais (ver fontes.csv)",
                metodo="Contagem de feições que intersectam o limite do bairro.",
            ),
            Coluna(
                "mudas_plantadas_urbfor_2022",
                INTEIRO,
                "Mudas plantadas pela URBFOR em 2022 com o bairro lido do texto do endereço da "
                "ficha. Cobre só parte das fichas: vazio ou zero não significa que não houve "
                "plantio.",
                fonte="URBFOR, plantio de mudas 2022 (ver fontes.csv)",
                metodo="Soma de mudas das fichas ligadas ao bairro pelo texto do endereço.",
            ),
            Coluna("limite_fonte", TEXTO, "Fonte do limite do bairro.", fonte=limites),
            Coluna("limite_data_referencia", DATA, "Data de referência do limite.", fonte=limites),
            Coluna(
                "longitude",
                DECIMAL,
                "Longitude de um ponto dentro do bairro.",
                unidade="graus",
                metodo="Ponto na superfície do polígono (ST_PointOnSurface).",
            ),
            Coluna(
                "latitude",
                DECIMAL,
                "Latitude de um ponto dentro do bairro.",
                unidade="graus",
                metodo="Ponto na superfície do polígono (ST_PointOnSurface).",
            ),
        ]
        return cols

    def extensao(self):
        return self.consulta().aggregate(e=Extent("geom"))["e"]

    def fontes(self) -> list[Fonte]:
        saida = de_proveniencia(self.consulta(), url="fonte_url")
        for item in self._externos().values():
            saida += sorted(item["fontes"], key=lambda f: (f.fonte, f.versao))
        resultados = regra_3_30_300.resultados(
            self.consulta().values_list("pk", flat=True), self.ctx.contagem
        )
        if resultados:
            r = next(iter(resultados.values()))
            saida.append(
                Fonte(
                    fonte="Regra 3-30-300 calculada pelo iTree. " + regra_3_30_300.FONTE_METODO,
                    url=regra_3_30_300.FONTE_URL,
                    licenca="Dados de fontes com licenças próprias; cálculo do iTree",
                    data_referencia=r.data,
                    ingerido_em=r.calculado_em,
                )
            )
        if PontoIluminacao.objects.filter(bairro__in=self.consulta()).exists():
            saida += Iluminacao(self.ctx).fontes()
        saida += de_proveniencia(RegistroPlantio.objects.filter(bairro__in=self.consulta()))
        saida += de_proveniencia(AreaVerde.objects.filter(geom__intersects=self.ctx.recorte.geom))
        return saida

    def linhas(self) -> Iterator[dict]:
        recorte, usuario = self.ctx.recorte, self.ctx.usuario
        bairros = list(
            self.consulta()
            .select_related("pai")
            .annotate(**_lon_lat("geom", representativo=True), _area=AreaM2(F("geom")))
            .order_by("nome")
        )
        ids = [b.pk for b in bairros]
        validas = instantaneos.arvores_validas(Arvore.objects.filter(bairro_id__in=ids))
        validas = recorte.filtrar(validas, "geom") if recorte.tipo == "cidade" else validas
        if recorte.tipo != "cidade":
            from itree.contas.acesso import filtrar_por_escopo

            validas = filtrar_por_escopo(validas, usuario)
        arvores = cont.por_grupo(validas, "bairro_id")
        externos = self._externos()
        regras = regra_3_30_300.resultados(ids, self.ctx.contagem)
        iluminacao = {
            r["bairro_id"]: r["n"]
            for r in PontoIluminacao.objects.filter(bairro_id__in=ids)
            .values("bairro_id")
            .annotate(n=Count("pk"))
            .order_by()
        }
        plantio = {
            r["bairro_id"]: r["n"]
            for r in RegistroPlantio.objects.filter(bairro_id__in=ids)
            .values("bairro_id")
            .annotate(n=Sum("total_mudas"))
            .order_by()
        }
        with connection.cursor() as cursor:
            cursor.execute(
                f"SELECT t.id, count(av.id) FROM {Territorio._meta.db_table} t "  # noqa: S608
                f"JOIN {AreaVerde._meta.db_table} av ON ST_Intersects(av.geom, t.geom) "
                "WHERE t.id = ANY(%s) GROUP BY t.id",
                [ids],
            )
            areas_verdes = dict(cursor.fetchall())
        # Folga de ~1 mm: o bairro que coincide com o recorte conta como inteiro.
        dentro_do_recorte = recorte.geom.buffer(1e-8).prepared
        for b in bairros:
            total, confirmadas = arvores.get(b.pk, (0, 0))
            n = cont.escolher(total, confirmadas, self.ctx.contagem)
            populacao = (externos.get("populacao_censo") or {}).get("valores", {}).get(b.pk)
            regra = regras.get(b.pk)
            partes = regra_3_30_300.partes_do_resultado(regra) if regra else None
            linha = {
                "id": str(b.pk),
                "codigo": b.codigo,
                "nome": b.nome,
                "regional": b.pai.nome if b.pai and b.pai.tipo == "regional" else None,
                "area_km2": round(b._area / 1e6, 4) if b._area is not None else None,
                "bairro_inteiro_no_recorte": dentro_do_recorte.contains(b.geom),
                "arvores_total": total,
                "arvores_confirmadas": confirmadas,
                "arvores_contagem": n,
                "arvores_por_mil_habitantes": round(1000 * n / populacao, 2) if populacao else None,
                "habitantes_por_arvore": round(populacao / n, 1) if populacao and n else None,
                "regra_data": regra.data if regra else None,
                "regra_edificacoes": regra.edificacoes if regra else None,
                "regra_3_pct": partes["3"].pct if partes else None,
                "regra_30_pct": partes["30"].pct if partes else None,
                "regra_300_pct": partes["300"].pct if partes else None,
                "pontos_iluminacao": iluminacao.get(b.pk, 0),
                "areas_verdes": areas_verdes.get(b.pk, 0),
                "mudas_plantadas_urbfor_2022": plantio.get(b.pk),
                "limite_fonte": b.fonte,
                "limite_data_referencia": b.data_referencia,
                "_lon": b._lon,
                "_lat": b._lat,
                "_wkb": b._wkb,
            }
            for chave, item in externos.items():
                linha[chave] = item["valores"].get(b.pk)
            yield _ponto(linha)


CAMADAS = {
    c.id: c
    for c in (Arvores, Bairros, AreasVerdes, Ocorrencias, Deteccoes, Edificacoes, Iluminacao)
}
PADRAO = ("arvores", "bairros", "areas_verdes")
OPCIONAIS = ("ocorrencias", "deteccoes", "edificacoes", "iluminacao")
