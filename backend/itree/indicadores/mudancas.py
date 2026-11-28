"""Mudanças: ganhos e perdas de árvores por bairro e na cidade, num período.

Objetivo "monitoramento de mudanças" (decisão de 21/11/2026). Tudo sai dos registros da
plataforma, com o escopo territorial de quem consulta e a contagem ``todas`` ou ``confirmadas``
(``indicadores.contagem``). O número de consultas não depende da quantidade de bairros nem de
registros: uma por tipo de movimento, agrupada por bairro e mês.

**Ganhos** (árvores)

* *plantadas*: ``data_plantio`` dentro do período. Data só com mês ou ano vale pelo início do
  período (a data guardada já é o início);
* *novas cadastradas*: ``criado_em`` dentro do período, das que **não** entram em "plantadas"
  (nunca se conta a mesma árvore duas vezes), separando a detecção automática do cadastro e da
  importação.

**Perdas** (árvores), pelo histórico (pghistory): a primeira vez em que a árvore aparece com
situação ``excluida`` (removida) ou com condição aparente ``morta``, dentro do período. Árvore
que morre e depois é removida conta uma vez só, na primeira dessas datas. Árvore ``fundida`` em
outra não é perda, e o registro que já nasceu excluído ou morto não é um evento. A **possível
remoção** apontada pela detecção é um sinal pendente de revisão: aparece à parte e fica fora do
saldo.

**Saldo** = ganhos − perdas confirmadas. Pontos de plantio possível (berço vazio e toco) e mudas
plantadas pela URBFOR não são árvores do inventário: aparecem ao lado, sem entrar no saldo.
"""

from collections import defaultdict
from datetime import date, datetime, time, timedelta

from django.db import connection
from django.db.models import Count, Q, QuerySet
from django.db.models.functions import TruncMonth
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from itree.contas.acesso import filtrar_por_escopo
from itree.core.parametros import uuid_do_parametro
from itree.deteccao.models import PontoPlantio, SinalRemocao, SituacaoSinal, TipoPontoPlantio
from itree.indicadores import contagem as cont
from itree.indicadores.models import RegistroPlantio
from itree.inventario.models import ORIGENS_DETECCAO, Arvore, SituacaoArvore
from itree.territorio.models import Territorio

FONTE = (
    "Registros da plataforma: cadastro e histórico de alterações das árvores, detecção "
    "automática e fichas de plantio da URBFOR"
)
MESES_PADRAO_DIAS = 365
MAX_PERIODO_DIAS = 366 * 15

DEFINICAO = (
    "Ganhos: árvores plantadas no período (pela data de plantio) e árvores novas no cadastro "
    "(sem repetir as plantadas), separando a detecção automática do cadastro e da importação. "
    "Perdas: árvores removidas (situação excluída) ou aparentemente mortas, pela primeira vez "
    "registrada no histórico dentro do período. Saldo: ganhos menos perdas confirmadas."
)
RESSALVAS = [
    "O saldo depende da cobertura do inventário e das passagens da detecção: uma árvore só "
    "entra como ganho quando é cadastrada ou detectada, e só sai quando a remoção ou a morte "
    "é registrada ou confirmada. Saldo positivo não prova mais árvores na cidade.",
    "Possíveis remoções apontadas pela detecção ficam pendentes de revisão e não entram nas "
    "perdas nem no saldo.",
    "Pontos de plantio possível e mudas da URBFOR não são árvores do inventário e não entram "
    "no saldo.",
    "Árvores cadastradas por importação de bases antigas contam como novas no cadastro, mesmo "
    "sendo antigas na rua; o campo de data de plantio separa o que foi plantado no período.",
]

_ZERO = {
    "plantadas": 0,
    "novas_deteccao": 0,
    "novas_cadastro": 0,
    "removidas": 0,
    "mortas": 0,
    "possiveis_remocoes": 0,
    "pontos_berco_vazio": 0,
    "pontos_toco": 0,
    "mudas_urbfor": 0,
}


def _mes(d: date | datetime) -> str:
    return f"{d.year:04d}-{d.month:02d}"


def _meses_do_periodo(inicio: date, fim: date) -> list[str]:
    ano, mes = inicio.year, inicio.month
    meses = []
    while (ano, mes) <= (fim.year, fim.month):
        meses.append(f"{ano:04d}-{mes:02d}")
        ano, mes = (ano + 1, 1) if mes == 12 else (ano, mes + 1)
    return meses


def _limites(inicio: date, fim: date) -> tuple[datetime, datetime]:
    """Instantes locais: começo do primeiro dia e começo do dia seguinte ao último."""
    zona = timezone.get_current_timezone()
    return (
        timezone.make_aware(datetime.combine(inicio, time.min), zona),
        timezone.make_aware(datetime.combine(fim + timedelta(days=1), time.min), zona),
    )


# Histórico (pghistory) de cada árvore candidata a perda, numa só passada: a primeira vez em que
# aparece excluída e a primeira em que aparece morta, sem contar a criação (o registro que já
# nasceu excluído ou morto não é uma mudança). A perda é a mais antiga das duas; se coincidem, é
# remoção. ``%s`` recebe, na ordem: a consulta das candidatas (id, bairro_id), o começo e o fim
# do período (instantes) e o fuso do mês.
SQL_PERDAS = """
WITH candidatas AS ({candidatas}),
historico AS (
    SELECT c.bairro_id,
           CASE WHEN bool_or(e.pgh_label = 'insert' AND e.situacao = 'excluida') THEN NULL
                ELSE min(e.pgh_created_at)
                     FILTER (WHERE e.situacao = 'excluida' AND e.pgh_label <> 'insert')
           END AS removida_em,
           CASE WHEN bool_or(e.pgh_label = 'insert' AND e.condicao_aparente = 'morta') THEN NULL
                ELSE min(e.pgh_created_at)
                     FILTER (WHERE e.condicao_aparente = 'morta' AND e.pgh_label <> 'insert')
           END AS morta_em
      FROM candidatas c
      JOIN inventario_arvoreevent e ON e.pgh_obj_id = c.pk
     WHERE e.situacao = 'excluida' OR e.condicao_aparente = 'morta'
     GROUP BY c.pk, c.bairro_id
),
perdas AS (
    SELECT bairro_id, removida_em, LEAST(removida_em, morta_em) AS perda_em FROM historico
)
SELECT bairro_id,
       to_char(date_trunc('month', perda_em AT TIME ZONE %s), 'YYYY-MM') AS mes,
       count(*) FILTER (WHERE removida_em = perda_em) AS removidas,
       count(*) FILTER (WHERE removida_em IS DISTINCT FROM perda_em) AS mortas
  FROM perdas
 WHERE perda_em >= %s AND perda_em < %s
 GROUP BY bairro_id, mes
"""


def _perdas_por_bairro_e_mes(arvores: QuerySet, t0: datetime, t1: datetime) -> list[tuple]:
    """Só olha árvores que hoje estão excluídas ou mortas: quem foi reavaliada como viva não é
    perda. O escopo e a contagem já vêm em ``arvores``."""
    candidatas = arvores.filter(
        Q(situacao=SituacaoArvore.EXCLUIDA) | Q(condicao_aparente="morta")
    ).values_list("pk", "bairro_id")
    sql, params = candidatas.order_by().query.sql_with_params()
    fuso = timezone.get_current_timezone_name()
    with connection.cursor() as cursor:
        cursor.execute(SQL_PERDAS.format(candidatas=sql), [*params, fuso, t0, t1])
        return cursor.fetchall()


def _soma(linhas: dict, bairro, campo: str, quantidade: int, mes: str, por_mes: dict, tipo: str):
    linhas[bairro][campo] += quantidade
    por_mes[tipo][mes] += quantidade


def calcular(
    usuario,
    inicio: date,
    fim: date,
    escolha: str = cont.TODAS,
    *,
    bairro: Territorio | None = None,
    detalhar: bool = True,
) -> dict:
    """Ganhos e perdas do período (``inicio`` e ``fim`` inclusive) no escopo de ``usuario``.

    Com ``bairro``, só aquele bairro (a ficha do bairro); com ``detalhar=False`` não monta a lista
    de bairros nem a série mensal.
    """
    t0, t1 = _limites(inicio, fim)
    linhas: dict = defaultdict(lambda: dict(_ZERO))
    por_mes: dict[str, dict[str, int]] = {
        "ganhos": defaultdict(int),
        "perdas": defaultdict(int),
    }

    arvores = filtrar_por_escopo(Arvore.objects.all(), usuario, incluir_sem_geom=True)
    arvores = cont.filtrar(arvores, escolha).exclude(situacao=SituacaoArvore.FUNDIDA)
    if bairro is not None:
        arvores = arvores.filter(bairro_id=bairro.pk)

    # Ganhos: plantadas (data de plantio) e novas no cadastro (as que não entram nas plantadas).
    plantio_no_periodo = Q(data_plantio__gte=inicio, data_plantio__lte=fim)
    plantadas = (
        arvores.filter(plantio_no_periodo)
        .order_by()
        .annotate(mes=TruncMonth("data_plantio"))
        .values("bairro_id", "mes")
        .annotate(n=Count("pk"))
    )
    for r in plantadas:
        _soma(linhas, r["bairro_id"], "plantadas", r["n"], _mes(r["mes"]), por_mes, "ganhos")
    novas = (
        arvores.filter(criado_em__gte=t0, criado_em__lt=t1)
        .exclude(plantio_no_periodo)
        .order_by()
        .annotate(mes=TruncMonth("criado_em"))
        .values("bairro_id", "mes")
        .annotate(
            deteccao=Count("pk", filter=Q(origem_registro__in=ORIGENS_DETECCAO)),
            cadastro=Count("pk", filter=~Q(origem_registro__in=ORIGENS_DETECCAO)),
        )
    )
    for r in novas:
        mes = _mes(timezone.localtime(r["mes"]))
        _soma(linhas, r["bairro_id"], "novas_deteccao", r["deteccao"], mes, por_mes, "ganhos")
        _soma(linhas, r["bairro_id"], "novas_cadastro", r["cadastro"], mes, por_mes, "ganhos")

    # Perdas, pelo histórico.
    for bairro_id, mes, removidas, mortas in _perdas_por_bairro_e_mes(arvores, t0, t1):
        _soma(linhas, bairro_id, "removidas", removidas, mes, por_mes, "perdas")
        _soma(linhas, bairro_id, "mortas", mortas, mes, por_mes, "perdas")

    # Possíveis remoções da detecção: sinais ainda pendentes, de árvores ativas.
    sinais = filtrar_por_escopo(
        SinalRemocao.objects.filter(
            situacao=SituacaoSinal.PENDENTE,
            arvore__situacao=SituacaoArvore.ATIVA,
            criado_em__gte=t0,
            criado_em__lt=t1,
        ),
        usuario,
        campo_geom="arvore__geom",
    )
    if escolha == cont.CONFIRMADAS:
        sinais = sinais.filter(arvore__confirmada=True)
    if bairro is not None:
        sinais = sinais.filter(arvore__bairro_id=bairro.pk)
    for r in (
        sinais.order_by().values("arvore__bairro_id").annotate(n=Count("arvore", distinct=True))
    ):
        linhas[r["arvore__bairro_id"]]["possiveis_remocoes"] += r["n"]

    # Oportunidades e plantios informados (não são árvores do inventário).
    pontos = filtrar_por_escopo(
        PontoPlantio.objects.filter(capturado_em__gte=inicio, capturado_em__lte=fim), usuario
    )
    if bairro is not None:
        pontos = pontos.filter(bairro_id=bairro.pk)
    for r in pontos.order_by().values("bairro_id", "tipo").annotate(n=Count("pk")):
        campo = "pontos_berco_vazio" if r["tipo"] == TipoPontoPlantio.BERCO_VAZIO else "pontos_toco"
        linhas[r["bairro_id"]][campo] += r["n"]

    bairros_do_escopo = _bairros_do_escopo(usuario)
    if bairro is not None:
        bairros_do_escopo = {bairro.pk: bairro.nome}
    for r in _plantios_urbfor(inicio, fim, set(bairros_do_escopo)):
        linhas[r[0]]["mudas_urbfor"] += r[1]

    itens = [_fechar(chave, valores, bairros_do_escopo) for chave, valores in linhas.items()]
    itens.sort(key=lambda i: (-i["movimento"], i["nome"]))
    cidade = _fechar(None, _somar(itens), {}, rotulo="Total")
    resultado = {
        "periodo": {"inicio": inicio, "fim": fim},
        "contagem": escolha,
        "calculado_em": timezone.now(),
        "cidade": cidade,
        "definicao": DEFINICAO,
        "ressalvas": RESSALVAS,
        "fonte": FONTE,
    }
    if detalhar:
        resultado["bairros"] = itens
        resultado["serie_mensal"] = _serie_mensal(inicio, fim, por_mes)
    return resultado


def _bairros_do_escopo(usuario) -> dict:
    from itree.indicadores.externos import bairros_do_escopo

    return dict(bairros_do_escopo(usuario).values_list("pk", "nome"))


def _plantios_urbfor(inicio: date, fim: date, bairros: set) -> list[tuple]:
    """(bairro, mudas) das fichas da URBFOR com bairro e dentro do período. A data da ficha é o dia,
    quando há; senão, o início do mês (ou do ano) do título da planilha."""
    somas: dict = defaultdict(int)
    fichas = RegistroPlantio.objects.filter(bairro_id__in=bairros).values_list(
        "bairro_id", "data", "ano", "mes", "total_mudas"
    )
    for bairro_id, data, ano, mes, mudas in fichas:
        quando = data or date(ano, mes or 1, 1)
        if inicio <= quando <= fim:
            somas[bairro_id] += mudas
    return list(somas.items())


def _somar(itens: list[dict]) -> dict:
    total = dict(_ZERO)
    for item in itens:
        for campo in _ZERO:
            total[campo] += item[campo]
    return total


def _fechar(chave, valores: dict, nomes: dict, rotulo: str | None = None) -> dict:
    ganhos = valores["plantadas"] + valores["novas_deteccao"] + valores["novas_cadastro"]
    perdas = valores["removidas"] + valores["mortas"]
    return {
        "territorio_id": chave,
        "nome": rotulo or nomes.get(chave) or "Sem bairro identificado",
        **valores,
        "ganhos": ganhos,
        "perdas": perdas,
        "saldo": ganhos - perdas,
        "movimento": ganhos + perdas,
    }


def _serie_mensal(inicio: date, fim: date, por_mes: dict) -> dict:
    meses = _meses_do_periodo(inicio, fim)
    return {
        "meses": meses,
        "series": [
            {"id": "ganhos", "rotulo": "Ganhos", "valores": [por_mes["ganhos"][m] for m in meses]},
            {"id": "perdas", "rotulo": "Perdas", "valores": [por_mes["perdas"][m] for m in meses]},
        ],
    }


def periodo_do_pedido(params) -> tuple[date, date]:
    hoje = timezone.localdate()
    try:
        fim = date.fromisoformat(params["fim"]) if params.get("fim") else hoje
        inicio = (
            date.fromisoformat(params["inicio"])
            if params.get("inicio")
            else fim - timedelta(days=MESES_PADRAO_DIAS)
        )
    except ValueError as exc:
        raise ValidationError({"periodo": ["Use AAAA-MM-DD."]}) from exc
    if inicio > fim:
        raise ValidationError({"inicio": ["O início deve ser anterior ao fim."]})
    if (fim - inicio).days > MAX_PERIODO_DIAS:
        raise ValidationError({"inicio": ["O período passa de 15 anos."]})
    return inicio, fim


def resumo_do_bairro(bairro: Territorio, usuario, hoje: date, escolha: str = cont.TODAS) -> dict:
    """Cartão da ficha do bairro: ganhos, perdas e saldo dos últimos 12 meses."""
    inicio = hoje - timedelta(days=MESES_PADRAO_DIAS)
    r = calcular(usuario, inicio, hoje, escolha, bairro=bairro, detalhar=False)
    c = r["cidade"]
    return {
        "periodo": r["periodo"],
        **{
            k: c[k]
            for k in (
                "ganhos",
                "perdas",
                "saldo",
                "plantadas",
                "novas_deteccao",
                "novas_cadastro",
                "removidas",
                "mortas",
                "possiveis_remocoes",
            )
        },
        "definicao": DEFINICAO,
        "ressalvas": RESSALVAS[:2],
        "fonte": FONTE,
    }


class LinhaMudancaSerializer(serializers.Serializer):
    territorio_id = serializers.UUIDField(allow_null=True)
    nome = serializers.CharField()
    plantadas = serializers.IntegerField()
    novas_deteccao = serializers.IntegerField()
    novas_cadastro = serializers.IntegerField()
    removidas = serializers.IntegerField()
    mortas = serializers.IntegerField()
    possiveis_remocoes = serializers.IntegerField()
    pontos_berco_vazio = serializers.IntegerField()
    pontos_toco = serializers.IntegerField()
    mudas_urbfor = serializers.IntegerField()
    ganhos = serializers.IntegerField()
    perdas = serializers.IntegerField()
    saldo = serializers.IntegerField()
    movimento = serializers.IntegerField()


class SerieMudancaSerializer(serializers.Serializer):
    id = serializers.CharField()
    rotulo = serializers.CharField()
    valores = serializers.ListField(child=serializers.IntegerField())


class SerieMensalMudancasSerializer(serializers.Serializer):
    meses = serializers.ListField(child=serializers.CharField())
    series = SerieMudancaSerializer(many=True)


class ResumoMudancasSerializer(serializers.Serializer):
    """Cartão da ficha do bairro (últimos 12 meses)."""

    periodo = inline_serializer(
        "PeriodoMudancas",
        {"inicio": serializers.DateField(), "fim": serializers.DateField()},
    )
    ganhos = serializers.IntegerField()
    perdas = serializers.IntegerField()
    saldo = serializers.IntegerField()
    plantadas = serializers.IntegerField()
    novas_deteccao = serializers.IntegerField()
    novas_cadastro = serializers.IntegerField()
    removidas = serializers.IntegerField()
    mortas = serializers.IntegerField()
    possiveis_remocoes = serializers.IntegerField()
    definicao = serializers.CharField()
    ressalvas = serializers.ListField(child=serializers.CharField())
    fonte = serializers.CharField()


class MudancasSerializer(serializers.Serializer):
    periodo = inline_serializer(
        "PeriodoMudancasTela",
        {"inicio": serializers.DateField(), "fim": serializers.DateField()},
    )
    contagem = serializers.CharField()
    calculado_em = serializers.DateTimeField()
    cidade = LinhaMudancaSerializer()
    bairros = LinhaMudancaSerializer(many=True)
    serie_mensal = SerieMensalMudancasSerializer()
    definicao = serializers.CharField()
    ressalvas = serializers.ListField(child=serializers.CharField())
    fonte = serializers.CharField()


@extend_schema(
    operation_id="mudancas_listar",
    parameters=[
        OpenApiParameter("inicio", str, description="AAAA-MM-DD (padrão: 12 meses atrás)"),
        OpenApiParameter("fim", str, description="AAAA-MM-DD (padrão: hoje)"),
        OpenApiParameter("bairro", str, description="Só este bairro (opcional)."),
        cont.PARAMETRO,
    ],
    responses=MudancasSerializer,
)
@api_view(["GET"])
def mudancas(request: Request):
    """Ganhos e perdas de árvores por bairro e na cidade, com a série mensal. Só bairros com
    movimento no período aparecem na lista; o total soma tudo o que o escopo enxerga."""
    usuario = request.user
    if not usuario.tem_permissao("relatorios.ler"):
        raise PermissionDenied()
    inicio, fim = periodo_do_pedido(request.query_params)
    bairro = None
    if valor := request.query_params.get("bairro"):
        bairro = Territorio.objects.filter(pk=uuid_do_parametro(valor, "bairro")).first()
        if bairro is None:
            raise ValidationError({"bairro": ["Território não encontrado."]})
    resposta = Response(calcular(usuario, inicio, fim, cont.do_pedido(request), bairro=bairro))
    resposta["Cache-Control"] = "private, max-age=60"
    return resposta
