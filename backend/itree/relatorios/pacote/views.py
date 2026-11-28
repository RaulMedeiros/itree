"""Pacote de dados para pesquisa: pedido, estimativa, andamento e download."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, PermissionDenied, Throttled
from rest_framework.request import Request
from rest_framework.response import Response

from itree.core import armazenamento
from itree.indicadores import contagem as cont
from itree.relatorios.models import EstadoPacote, PacotePesquisa

from . import montagem, recorte
from .camadas import CAMADAS, PADRAO, Contexto

LIMITE_HISTORICO = 30
JANELA_EM_ANDAMENTO = timedelta(hours=2)


class PacoteEntradaSerializer(serializers.Serializer):
    recorte = recorte.RecorteSerializer()
    contagem = serializers.ChoiceField(
        choices=list(cont.OPCOES),
        default=cont.TODAS,
        help_text="`todas` (padrão) ou `confirmadas`: quais árvores entram nas camadas e nos "
        "indicadores por bairro.",
    )
    camadas = serializers.ListField(
        child=serializers.ChoiceField(choices=list(CAMADAS)),
        default=lambda: list(PADRAO),
        min_length=1,
        help_text="Camadas do pacote. Padrão: arvores, bairros e areas_verdes. Opcionais: "
        "ocorrencias (sem dados pessoais), deteccoes, edificacoes (pesada) e iluminacao.",
    )

    def validate_camadas(self, valor):
        return list(dict.fromkeys(valor))


class EstimativaEntradaSerializer(serializers.Serializer):
    recorte = recorte.RecorteSerializer()
    contagem = serializers.ChoiceField(choices=list(cont.OPCOES), default=cont.TODAS)


class CamadaEstimativaSerializer(serializers.Serializer):
    id = serializers.CharField()
    titulo = serializers.CharField()
    descricao = serializers.CharField()
    linhas = serializers.IntegerField()
    bytes_estimados = serializers.IntegerField(
        help_text="Tamanho aproximado desta camada dentro do ZIP (estimativa grosseira)."
    )
    padrao = serializers.BooleanField(help_text="Camada incluída por padrão.")
    permitida = serializers.BooleanField(help_text="A pessoa tem permissão para esta camada.")


class EstimativaSaidaSerializer(serializers.Serializer):
    recorte = serializers.CharField(help_text="Descrição do recorte, já limitado ao seu escopo.")
    contagem = serializers.CharField()
    camadas = CamadaEstimativaSerializer(many=True)
    limite_imediato = serializers.IntegerField(
        help_text="Até esta quantidade de linhas (sem edificações) o pacote sai na hora; "
        "acima, é gerado em segundo plano."
    )


class PacoteSerializer(serializers.ModelSerializer):
    camadas = serializers.ListField(child=serializers.CharField(), read_only=True)
    linhas_por_camada = serializers.DictField(
        child=serializers.IntegerField(),
        read_only=True,
        help_text="Linhas de cada camada já gravada (todas, quando o pacote está pronto).",
    )
    recorte_descricao = serializers.SerializerMethodField()
    estado = serializers.SerializerMethodField()
    url_download = serializers.SerializerMethodField(
        help_text="URL assinada e de curta duração; só enquanto o pacote está pronto e não expirou."
    )
    sintetico = serializers.SerializerMethodField(
        help_text="Pacote gerado em ambiente de demonstração: dados sintéticos."
    )

    class Meta:
        model = PacotePesquisa
        fields = [
            "id",
            "estado",
            "recorte_descricao",
            "contagem",
            "camadas",
            "etapa",
            "camadas_prontas",
            "camadas_total",
            "linhas_por_camada",
            "nome_arquivo",
            "tamanho_bytes",
            "sha256",
            "erro",
            "criado_em",
            "concluido_em",
            "expira_em",
            "url_download",
            "sintetico",
        ]
        read_only_fields = fields

    def get_recorte_descricao(self, p) -> str:
        return (p.recorte or {}).get("descricao", "")

    def get_estado(self, p) -> str:
        if (
            p.estado == EstadoPacote.CONCLUIDO
            and p.expira_em is not None
            and p.expira_em < timezone.now()
        ):
            return EstadoPacote.EXPIRADO
        return p.estado

    def get_url_download(self, p) -> str | None:
        if self.get_estado(p) != EstadoPacote.CONCLUIDO or not p.chave:
            return None
        if not armazenamento.s3_configurado():
            return None
        return armazenamento.url_download(
            p.chave, settings.PACOTE_PESQUISA_URL_SEGUNDOS, p.nome_arquivo
        )

    def get_sintetico(self, p) -> bool:
        return montagem.sintetico()


def _exigir_permissoes(usuario, camadas: list[str]) -> None:
    if not usuario.tem_permissao("relatorios.exportar"):
        raise PermissionDenied()
    for id_ in camadas:
        if not usuario.tem_permissao(CAMADAS[id_].permissao):
            raise PermissionDenied(f"Você não tem permissão para a camada «{CAMADAS[id_].titulo}».")


def _pedido_gravavel(entrada: dict, resolvido: recorte.Recorte) -> dict:
    pedido = {"tipo": entrada["tipo"], "descricao": resolvido.descricao()}
    if entrada["tipo"] == recorte.BAIRROS:
        pedido["bairros"] = sorted(str(i) for i in entrada["bairros"])
    if entrada["tipo"] == recorte.AREA:
        pedido["geometria"] = entrada["geometria"]
    return pedido


@extend_schema(
    operation_id="exportacoes_pacote_estimativa",
    request=EstimativaEntradaSerializer,
    responses=EstimativaSaidaSerializer,
)
@api_view(["POST"])
def pacote_estimativa(request: Request):
    """Linhas e tamanho aproximado de cada camada do pacote para o recorte escolhido, dentro
    do escopo de quem pede. Serve para escolher as camadas antes de gerar."""
    entrada = EstimativaEntradaSerializer(data=request.data)
    entrada.is_valid(raise_exception=True)
    dados = entrada.validated_data
    if not request.user.tem_permissao("relatorios.exportar"):
        raise PermissionDenied()
    resolvido = recorte.resolver(request.user, dados["recorte"])
    ctx = Contexto(request.user, resolvido, dados["contagem"])
    return Response(
        {
            "recorte": resolvido.descricao(),
            "contagem": dados["contagem"],
            "camadas": montagem.estimar(ctx),
            "limite_imediato": settings.PACOTE_PESQUISA_LIMITE_IMEDIATO,
        }
    )


@extend_schema(
    operation_id="exportacoes_pacote_criar",
    request=PacoteEntradaSerializer,
    responses={201: PacoteSerializer, 202: PacoteSerializer},
)
@api_view(["POST"])
def pacote_criar(request: Request):
    """Pede um pacote de dados para pesquisa (ZIP com GeoPackage, CSVs, dicionário, fontes e
    metadados). Pacote pequeno sai na hora (201, já pronto); pacote grande vai para a fila (202)
    e o andamento é acompanhado em `GET /exportacoes/pacotes/{id}`."""
    entrada = PacoteEntradaSerializer(data=request.data)
    entrada.is_valid(raise_exception=True)
    dados = entrada.validated_data
    usuario = request.user
    _exigir_permissoes(usuario, dados["camadas"])
    resolvido = recorte.resolver(usuario, dados["recorte"])
    if not armazenamento.s3_configurado():
        return Response(
            {"detail": "O armazenamento de arquivos não está configurado."},
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    em_andamento = PacotePesquisa.objects.filter(
        usuario=usuario,
        estado__in=[EstadoPacote.PENDENTE, EstadoPacote.EM_ANDAMENTO],
        criado_em__gte=timezone.now() - JANELA_EM_ANDAMENTO,
    ).count()
    if em_andamento >= settings.PACOTE_PESQUISA_MAXIMO_EM_ANDAMENTO:
        raise Throttled(
            detail="Você já tem pacotes demais em geração. Espere algum terminar e tente de novo."
        )
    ctx = Contexto(usuario, resolvido, dados["contagem"])
    estimativa = montagem.estimar(ctx, montagem.ordenar_camadas(dados["camadas"]))
    linhas = sum(c["linhas"] for c in estimativa)
    pacote = PacotePesquisa.objects.create(
        usuario=usuario,
        recorte=_pedido_gravavel(dados["recorte"], resolvido),
        contagem=dados["contagem"],
        camadas=montagem.ordenar_camadas(dados["camadas"]),
        camadas_total=len(dados["camadas"]),
    )
    imediato = (
        linhas <= settings.PACOTE_PESQUISA_LIMITE_IMEDIATO and "edificacoes" not in dados["camadas"]
    )
    if imediato:
        montagem.executar(pacote)
        pacote.refresh_from_db()
        return Response(PacoteSerializer(pacote).data, status=status.HTTP_201_CREATED)
    from itree.relatorios.tasks import gerar_pacote_pesquisa

    gerar_pacote_pesquisa.delay(str(pacote.pk))
    return Response(PacoteSerializer(pacote).data, status=status.HTTP_202_ACCEPTED)


@extend_schema(operation_id="exportacoes_pacotes_listar", responses=PacoteSerializer(many=True))
@api_view(["GET"])
def pacotes_listar(request: Request):
    """Histórico dos pacotes da própria pessoa (os 30 mais recentes), com download enquanto
    não expirarem."""
    if not request.user.tem_permissao("relatorios.exportar"):
        raise PermissionDenied()
    pacotes = PacotePesquisa.objects.filter(usuario=request.user)[:LIMITE_HISTORICO]
    return Response(PacoteSerializer(pacotes, many=True).data)


@extend_schema(operation_id="exportacoes_pacotes_obter", responses=PacoteSerializer)
@api_view(["GET"])
def pacote_obter(request: Request, pk):
    """Andamento e, quando pronto, a URL assinada de download de um pacote da própria pessoa."""
    if not request.user.tem_permissao("relatorios.exportar"):
        raise PermissionDenied()
    pacote = PacotePesquisa.objects.filter(usuario=request.user, pk=pk).first()
    if pacote is None:
        raise NotFound()
    return Response(PacoteSerializer(pacote).data)
