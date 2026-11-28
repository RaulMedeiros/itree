import pghistory
from django.conf import settings
from django.db import models

from itree.core.auditoria import eventos
from itree.core.models import ModeloBase


@pghistory.track(*eventos())
class Exportacao(ModeloBase):
    """Toda exportação fica registrada (RF-REL-004)."""

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    conjunto = models.CharField(max_length=40)
    formato = models.CharField(max_length=10)
    filtros = models.JSONField(default=dict)
    linhas = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-criado_em"]


class EstadoPacote(models.TextChoices):
    PENDENTE = "pendente", "Na fila"
    EM_ANDAMENTO = "em_andamento", "Em andamento"
    CONCLUIDO = "concluido", "Pronto"
    FALHOU = "falhou", "Falhou"
    EXPIRADO = "expirado", "Expirado"


@pghistory.track(*eventos())
class PacotePesquisa(ModeloBase):
    """Pacote de dados para pesquisa (ZIP com GeoPackage, CSVs, dicionário, fontes e metadados).

    Guarda o pedido (recorte, contagem, camadas), o andamento da geração em segundo plano e o
    resultado no armazenamento S3. O arquivo expira (``expira_em``) e a URL de download é
    assinada a cada consulta, com validade curta. A geração é registrada como ``Exportacao``.
    """

    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    estado = models.CharField(
        max_length=20, choices=EstadoPacote.choices, default=EstadoPacote.PENDENTE
    )
    recorte = models.JSONField(
        default=dict, help_text="{tipo: cidade|bairros|area, bairros: [ids], geometria: GeoJSON}."
    )
    contagem = models.CharField(max_length=20, default="todas")
    camadas = models.JSONField(default=list)
    etapa = models.CharField(max_length=60, blank=True, help_text="O que está sendo gerado agora.")
    camadas_prontas = models.PositiveSmallIntegerField(default=0)
    camadas_total = models.PositiveSmallIntegerField(default=0)
    linhas_por_camada = models.JSONField(default=dict, blank=True)
    chave = models.CharField(max_length=300, blank=True, help_text="Chave do ZIP no armazenamento.")
    nome_arquivo = models.CharField(max_length=200, blank=True)
    tamanho_bytes = models.BigIntegerField(null=True, blank=True)
    sha256 = models.CharField(max_length=64, blank=True)
    erro = models.CharField(max_length=300, blank=True)
    iniciado_em = models.DateTimeField(null=True, blank=True)
    concluido_em = models.DateTimeField(null=True, blank=True)
    expira_em = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-criado_em"]
        indexes = [models.Index(fields=["usuario", "-criado_em"], name="pacote_usuario_idx")]

    def __str__(self) -> str:
        return f"Pacote {self.pk} ({self.estado})"
