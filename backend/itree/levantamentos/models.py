"""Levantamentos de árvores publicados pela SEFIN (pontos de aerolevantamento).

Ponto de levantamento **não** é ``Arvore``: não foi conferido em campo, não tem espécie nem
identificador comum entre os anos, e não entra no inventário nem nos indicadores.
"""

from django.contrib.gis.db import models

from itree.core.models import ModeloBase


class Edicao(models.TextChoices):
    E2016 = "2016", "2016"
    E2023 = "2023", "2023"


class LevantamentoArvores(ModeloBase):
    """Uma importação de uma edição do levantamento, com fonte, licença e data (RN-PROV-003).

    Cada execução grava uma linha e troca os pontos da mesma edição. As linhas anteriores ficam
    como registro das execuções; só a última de cada edição tem pontos.
    """

    edicao = models.CharField(max_length=4, choices=Edicao.choices)
    fonte = models.CharField(max_length=250)
    fonte_url = models.URLField(max_length=500, blank=True)
    camada = models.CharField(max_length=120)
    licenca = models.CharField(max_length=300)
    data_referencia = models.DateField(
        help_text="Data do levantamento (a precisão está em metadados.datas_dos_voos)."
    )
    ingerido_em = models.DateTimeField(help_text="Quando o dado foi ingerido no sistema.")
    arquivo_sha256 = models.CharField(max_length=64)
    duracao_s = models.FloatField(default=0)
    informadas_pela_fonte = models.PositiveIntegerField(
        default=0, help_text="numberMatched informado pelo WFS."
    )
    lidas = models.PositiveIntegerField(default=0)
    importadas = models.PositiveIntegerField(default=0)
    sem_geometria = models.PositiveIntegerField(default=0)
    coordenada_invalida = models.PositiveIntegerField(default=0)
    fora_do_municipio = models.PositiveIntegerField(default=0)
    metadados = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-ingerido_em"]

    def __str__(self) -> str:
        return f"Árvores mapeadas pela SEFIN {self.edicao}, {self.ingerido_em:%d/%m/%Y}"


class PontoLevantado(models.Model):
    """Ponto do levantamento. Identificador numérico (e não UUID) para a carga em lote de centenas
    de milhares de linhas. ``id_fonte`` identifica o ponto só dentro de uma publicação: não liga um
    ano ao outro e pode mudar se a SEFIN republicar a camada."""

    levantamento = models.ForeignKey(
        LevantamentoArvores, on_delete=models.CASCADE, related_name="pontos"
    )
    id_fonte = models.CharField(max_length=80)
    classe = models.CharField(max_length=40, blank=True)
    geom = models.PointField(srid=4326)
    bairro = models.ForeignKey(
        "territorio.Territorio", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["levantamento", "id_fonte"], name="ponto_levantado_unico_na_fonte"
            )
        ]

    def __str__(self) -> str:
        return self.id_fonte
