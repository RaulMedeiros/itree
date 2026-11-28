"""Inventário arbóreo (W-03): espécies, árvores, medidas e importações."""

import pghistory
from django.conf import settings
from django.contrib.gis.db import models
from django.contrib.postgres.fields import ArrayField

from itree.core.auditoria import eventos
from itree.core.geo import bairro_do_ponto
from itree.core.models import ModeloBase
from itree.core.sequencias import proximo_numero


class OrigemValor(models.TextChoices):
    """Classes de origem de um valor (T-01 §2)."""

    MEDIDO = "medido", "Medido"
    ESTIMADO = "estimado", "Estimado"
    INFERIDO = "inferido", "Inferido (IA)"
    IMPORTADO = "importado", "Importado"


class OrigemLocalizacao(models.TextChoices):
    GPS_CAMPO = "gps_campo", "GPS de campo"
    IMPORTADA = "importada", "Importada"
    ESTIMADA_WEB = "estimada_web", "Estimada (web)"
    GEOCODIFICADA = "geocodificada", "Geocodificada (endereço)"
    DETECTADA = "detectada", "Detectada (imagem)"


class OrigemRegistro(models.TextChoices):
    WEB = "web", "Painel web"
    APP = "app", "Aplicativo"
    IMPORTACAO = "importacao", "Importação"
    DETECCAO_SATELITE = "deteccao_satelite", "Detecção via satélite"
    DETECCAO_VIDEO = "deteccao_video", "Detecção via vídeo de rua"


ORIGENS_DETECCAO = (OrigemRegistro.DETECCAO_SATELITE, OrigemRegistro.DETECCAO_VIDEO)


# Formatter URL (P1630) da propriedade P10701 "Reflora ID" do Wikidata,
# conferido em 2026-11: https://floradobrasil.jbrj.gov.br/$1
FLORA_BRASIL_URL = "https://floradobrasil.jbrj.gov.br/{id}"


class SituacaoReferencias(models.TextChoices):
    NAO_CONSULTADA = "nao_consultada", "Ainda não consultadas"
    ENCONTRADAS = "encontradas", "Encontradas"
    NAO_ENCONTRADAS = "nao_encontradas", "Não encontradas"
    ERRO = "erro", "Erro na consulta"


@pghistory.track(*eventos())
class Especie(ModeloBase):
    """Catálogo taxonômico (DP-02 define a taxonomia oficial)."""

    nome_cientifico = models.CharField(max_length=200, unique=True)
    familia = models.CharField(max_length=100, blank=True)
    nomes_comuns = ArrayField(models.CharField(max_length=100), default=list, blank=True)
    nativa_brasil = models.BooleanField(null=True, blank=True)
    ativa = models.BooleanField(default=True)
    sucessora = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        help_text="Nome aceito quando esta espécie é sinônimo ou obsoleta.",
    )
    fonte_taxonomica = models.CharField(max_length=200, blank=True)

    # Referências externas (M-01). Vêm de consulta automática ao Wikidata,
    # Wikipedia e Wikimedia Commons; são exibidas com fonte, licença e data e
    # nunca sobrescrevem os campos taxonômicos acima, mantidos pela administração.
    referencias_situacao = models.CharField(
        max_length=20,
        choices=SituacaoReferencias.choices,
        default=SituacaoReferencias.NAO_CONSULTADA,
    )
    referencias_mensagem = models.CharField(max_length=300, blank=True)
    referencias_consultadas_em = models.DateTimeField(null=True, blank=True)
    wikidata_id = models.CharField(max_length=20, blank=True)
    wikipedia_idioma = models.CharField(max_length=5, blank=True)
    wikipedia_titulo = models.CharField(max_length=300, blank=True)
    wikipedia_url = models.URLField(max_length=500, blank=True)
    wikipedia_descricao = models.CharField(max_length=300, blank=True)
    wikipedia_resumo = models.TextField(blank=True)
    gbif_id = models.BigIntegerField(null=True, blank=True)
    # Identificador na Flora e Funga do Brasil (Wikidata P10701, "Reflora ID"),
    # ex.: FB16857. Só vem do Wikidata, nunca de busca aproximada (M-09).
    flora_brasil_id = models.CharField(max_length=20, blank=True)
    imagem_url = models.URLField(max_length=1000, blank=True)
    imagem_pagina_url = models.URLField(max_length=1000, blank=True)
    imagem_autor = models.CharField(max_length=300, blank=True)
    imagem_licenca = models.CharField(max_length=100, blank=True)
    imagem_licenca_url = models.URLField(max_length=500, blank=True)
    # Origem da imagem: "Wikimedia Commons" ou "GBIF — <publicador>".
    imagem_fonte = models.CharField(max_length=200, blank=True)
    # Cópia local da miniatura (armazenamento S3): o painel não depende da
    # disponibilidade da Wikimedia nem expõe o navegador do usuário a terceiros.
    imagem_chave = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["nome_cientifico"]

    def __str__(self) -> str:
        return self.nome_cientifico

    @property
    def gbif_url(self) -> str:
        return f"https://www.gbif.org/species/{self.gbif_id}" if self.gbif_id else ""

    @property
    def flora_brasil_url(self) -> str:
        return FLORA_BRASIL_URL.format(id=self.flora_brasil_id) if self.flora_brasil_id else ""

    @property
    def wikidata_url(self) -> str:
        return f"https://www.wikidata.org/wiki/{self.wikidata_id}" if self.wikidata_id else ""


class EstadoEspecie(models.TextChoices):
    CONFIRMADA = "confirmada", "Confirmada"
    SUGERIDA_IA = "sugerida_ia", "Sugerida (IA)"
    INFORMADA = "informada", "Informada (não validada)"
    NAO_IDENTIFICADA = "nao_identificada", "Não identificada"


class PrecisaoData(models.TextChoices):
    """Quão exata é a data de plantio: a data guardada é sempre o **início** do período."""

    DIA = "dia", "Dia"
    MES = "mes", "Mês"
    ANO = "ano", "Ano"
    ESTIMADA = "estimada", "Estimada"


# Fontes da data de plantio com texto fixo; a importação grava "importação: <fonte>".
FONTE_PLANTIO_INVENTARIO = "inventário"
FONTE_PLANTIO_CAMPO = "informada em campo"
FONTE_PLANTIO_DETECCAO = "estimada pela detecção"


class SituacaoArvore(models.TextChoices):
    ATIVA = "ativa", "Ativa"
    EXCLUIDA = "excluida", "Excluída"
    FUNDIDA = "fundida", "Fundida em outro registro"


@pghistory.track(*eventos())
class Arvore(ModeloBase):
    """Cadastro individual georreferenciado (W-03, T-02)."""

    numero = models.BigIntegerField(unique=True, editable=False)

    especie = models.ForeignKey(Especie, null=True, blank=True, on_delete=models.PROTECT)
    especie_estado = models.CharField(
        max_length=20, choices=EstadoEspecie.choices, default=EstadoEspecie.NAO_IDENTIFICADA
    )
    especie_texto_original = models.CharField(
        max_length=200,
        blank=True,
        help_text="Nome como veio da fonte, quando não casou com o catálogo.",
    )

    geom = models.PointField(srid=4326, null=True, blank=True)
    localizacao_origem = models.CharField(
        max_length=20, choices=OrigemLocalizacao.choices, blank=True
    )
    precisao_m = models.FloatField(
        null=True, blank=True, help_text="Precisão horizontal informada, em metros."
    )
    endereco = models.CharField(max_length=300, blank=True)
    bairro = models.ForeignKey(
        "territorio.Territorio", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    situacao = models.CharField(
        max_length=20, choices=SituacaoArvore.choices, default=SituacaoArvore.ATIVA
    )
    fundida_em = models.ForeignKey(
        "self", null=True, blank=True, on_delete=models.PROTECT, related_name="fundidas"
    )
    motivo_situacao = models.TextField(blank=True)

    # Data de plantio (opcional). Com precisão de mês ou de ano, guarda o início do período
    # ("2019" vira 2019-01-01); a precisão diz como ler. A linha do tempo do mapa usa esta data
    # quando existe e, se não, a do cadastro (``criado_em``).
    data_plantio = models.DateField(null=True, blank=True)
    data_plantio_precisao = models.CharField(
        max_length=10,
        choices=PrecisaoData.choices,
        blank=True,
        help_text="Dia, mês, ano ou estimada; vazia quando não há data de plantio.",
    )
    data_plantio_fonte = models.CharField(
        max_length=200,
        blank=True,
        help_text='De onde veio a data: "inventário", "importação: <fonte>", '
        '"informada em campo" ou "estimada pela detecção".',
    )

    # Últimos valores validados vindos de inspeções (aplicados pelo revisor).
    condicao_aparente = models.CharField(max_length=20, blank=True)
    condicao_aparente_em = models.DateTimeField(null=True, blank=True)
    ultima_inspecao_em = models.DateTimeField(
        null=True, blank=True, help_text="Data da inspeção validada mais recente."
    )

    origem_registro = models.CharField(max_length=20, choices=OrigemRegistro.choices)
    lote = models.ForeignKey(
        "LoteImportacao", null=True, blank=True, on_delete=models.PROTECT, related_name="arvores"
    )
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    observacoes = models.TextField(blank=True)

    # Confirmação (decisão de 21/11/2026): a árvore detectada automaticamente entra no
    # inventário com ``confirmada=False`` e confiança; uma inspeção validada ou a revisão humana
    # a confirma. Todo o resto (cadastro manual, importação, app) nasce confirmado.
    confirmada = models.BooleanField(
        default=True,
        help_text="Falso só para árvore detectada automaticamente e ainda sem revisão humana.",
    )
    confianca = models.FloatField(
        null=True, blank=True, help_text="Confiança da detecção (0 a 1); vazia fora das detectadas."
    )
    confirmada_em = models.DateTimeField(null=True, blank=True)
    confirmada_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    ultima_vez_vista_em = models.DateTimeField(
        null=True,
        blank=True,
        help_text="Data da captura mais recente em que uma detecção automática viu a árvore.",
    )

    class Meta:
        ordering = ["-numero"]
        indexes = [
            models.Index(fields=["situacao"]),
            models.Index(fields=["confirmada"], name="arvore_confirmada_idx"),
            models.Index(fields=["especie_estado"]),
            # Linha do tempo do mapa: árvores cadastradas até uma data.
            models.Index(fields=["criado_em"], name="arvore_criado_em_idx"),
            # Linha do tempo e "Mudanças": árvores plantadas até uma data ou num período.
            models.Index(fields=["data_plantio"], name="arvore_data_plantio_idx"),
        ]

    def __str__(self) -> str:
        return self.codigo

    @property
    def codigo(self) -> str:
        return f"ARV-{self.numero:06d}" if self.numero else "ARV-?"

    @property
    def deteccao(self) -> str:
        """Sensor da detecção que originou o registro: "satelite", "video_rua" ou ""."""
        return {
            OrigemRegistro.DETECCAO_SATELITE: "satelite",
            OrigemRegistro.DETECCAO_VIDEO: "video_rua",
        }.get(self.origem_registro, "")

    @property
    def valida(self) -> bool:
        """Registro válido (RN-INV-001, provisório até DP-14)."""
        return (
            self.situacao == SituacaoArvore.ATIVA
            and self.geom is not None
            and bool(self.localizacao_origem)
        )

    def save(self, *args, **kwargs):
        campos = kwargs.get("update_fields")
        if not self.numero:
            self.numero = proximo_numero("inventario_arvore_numero_seq")
        # `_bairro_pronto`: a importação em lote resolve o bairro de vários pontos de uma vez.
        if (campos is None or "geom" in campos) and not getattr(self, "_bairro_pronto", False):
            # Bairro sempre derivado da geometria, nunca informado à mão.
            self.bairro = bairro_do_ponto(self.geom)
            if campos is not None:
                kwargs["update_fields"] = {*campos, "bairro"}
        super().save(*args, **kwargs)


@pghistory.track(*eventos())
class IdentificadorExterno(ModeloBase):
    arvore = models.ForeignKey(Arvore, on_delete=models.CASCADE, related_name="identificadores")
    fonte = models.CharField(max_length=100)
    valor = models.CharField(max_length=100)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["fonte", "valor"], name="identificador_externo_unico")
        ]


class TipoMedida(models.TextChoices):
    ALTURA = "altura", "Altura total"
    DAP = "dap", "DAP (diâmetro à altura do peito)"
    CAP = "cap", "CAP (circunferência à altura do peito)"
    DIAMETRO_COPA = "diametro_copa", "Diâmetro da copa"
    ALTURA_PRIMEIRA_BIFURCACAO = "altura_bifurcacao", "Altura da 1ª bifurcação"


class MetodoMedida(models.TextChoices):
    FITA_DIAMETRICA = "fita_diametrica", "Fita diamétrica"
    FITA_METRICA = "fita_metrica", "Fita métrica"
    TRENA = "trena", "Trena"
    HIPSOMETRO = "hipsometro", "Hipsômetro"
    CLINOMETRO = "clinometro", "Clinômetro"
    VISUAL = "visual", "Estimativa visual"
    IMAGEM = "imagem", "Estimativa por imagem"
    DESCONHECIDO = "desconhecido", "Não informado pela fonte"


UNIDADES_POR_TIPO = {
    TipoMedida.ALTURA: "m",
    TipoMedida.DAP: "cm",
    TipoMedida.CAP: "cm",
    TipoMedida.DIAMETRO_COPA: "m",
    TipoMedida.ALTURA_PRIMEIRA_BIFURCACAO: "m",
}


@pghistory.track(*eventos())
class Medida(ModeloBase):
    """Medida com método, unidade, data, responsável e origem (RN-INV-002)."""

    arvore = models.ForeignKey(Arvore, on_delete=models.CASCADE, related_name="medidas")
    tipo = models.CharField(max_length=30, choices=TipoMedida.choices)
    valor = models.DecimalField(max_digits=8, decimal_places=2)
    unidade = models.CharField(max_length=10)
    metodo = models.CharField(max_length=30, choices=MetodoMedida.choices)
    origem = models.CharField(max_length=20, choices=OrigemValor.choices)
    data_medicao = models.DateField(null=True, blank=True)
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+"
    )
    inspecao = models.ForeignKey(
        "inspecoes.Inspecao",
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="medidas",
    )
    aplicada = models.BooleanField(
        default=True,
        help_text="Medidas de inspeção só entram no cadastro quando o revisor as aplica.",
    )
    responsavel_texto = models.CharField(
        max_length=200, blank=True, help_text="Responsável como informado pela fonte importada."
    )
    observacao = models.TextField(blank=True)

    class Meta:
        ordering = ["-data_medicao", "-criado_em"]


class EstadoLote(models.TextChoices):
    PRE_VISUALIZADO = "pre_visualizado", "Pré-visualizado"
    EM_PROCESSAMENTO = "em_processamento", "Em processamento"
    INTERROMPIDO = "interrompido", "Interrompido"
    CONFIRMADO = "confirmado", "Confirmado"
    DESFEITO = "desfeito", "Desfeito"
    DESCARTADO = "descartado", "Descartado"


class ModoImportacao(models.TextChoices):
    CRIAR = "criar", "Criar só as novas"
    ATUALIZAR = "atualizar", "Criar as novas e atualizar as existentes"


@pghistory.track(*eventos(), exclude=["linhas", "falhas"])
class LoteImportacao(ModeloBase):
    """Importação em lote de inventário (RF-INV-010 a 012)."""

    numero = models.BigIntegerField(unique=True, editable=False)
    arquivo_nome = models.CharField(max_length=255)
    formato = models.CharField(max_length=10)
    fonte = models.CharField(max_length=200)
    fonte_url = models.URLField(max_length=500, blank=True)
    data_referencia = models.DateField(null=True, blank=True)
    mapeamento = models.JSONField(default=dict)
    estado = models.CharField(
        max_length=20, choices=EstadoLote.choices, default=EstadoLote.PRE_VISUALIZADO
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )
    total_linhas = models.PositiveIntegerField(default=0)
    linhas_validas = models.PositiveIntegerField(default=0)
    linhas = models.JSONField(default=list, help_text="Linhas interpretadas na pré-visualização.")
    confirmado_em = models.DateTimeField(null=True, blank=True)
    desfeito_em = models.DateTimeField(null=True, blank=True)
    confirmado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="+",
        help_text="Quem mandou confirmar: a confirmação em segundo plano age em nome dessa pessoa.",
    )
    linhas_processadas = models.PositiveIntegerField(
        default=0,
        help_text="Quantas das `linhas` já foram vistas na confirmação. É o ponto de retomada: "
        "avança na mesma transação que cria as árvores do bloco.",
    )
    linhas_com_falha = models.PositiveIntegerField(
        default=0, help_text="Linhas válidas que não viraram árvore por erro inesperado."
    )
    falhas = models.JSONField(
        default=list,
        blank=True,
        help_text="[{indice, motivo}] das linhas com falha, até `LIMITE_FALHAS_GUARDADAS`.",
    )
    erro = models.TextField(blank=True, help_text="Por que a confirmação foi interrompida.")
    modo = models.CharField(
        max_length=10,
        choices=ModoImportacao.choices,
        default=ModoImportacao.CRIAR,
        help_text="Escolhido na confirmação: só criar ou também atualizar pelo identificador.",
    )
    ignorar_duplicatas = models.BooleanField(
        default=False, help_text="Na confirmação, pula as linhas apontadas como duplicata."
    )
    resumo = models.JSONField(
        default=dict,
        blank=True,
        help_text="Contagens da pré-visualização: a criar, a atualizar, sem mudança, duplicatas.",
    )
    linhas_atualizadas = models.PositiveIntegerField(
        default=0, help_text="Árvores existentes atualizadas pela confirmação."
    )
    linhas_ignoradas = models.PositiveIntegerField(
        default=0,
        help_text="Linhas válidas puladas por escolha: existentes, duplicatas, sem mudança.",
    )
    usar_ponto_interior = models.BooleanField(
        default=False, help_text="Polígonos entram pelo ponto interior em vez de serem recusados."
    )

    class Meta:
        ordering = ["-numero"]

    def save(self, *args, **kwargs):
        if not self.numero:
            self.numero = proximo_numero("inventario_lote_numero_seq")
        super().save(*args, **kwargs)


@pghistory.track(*eventos())
class ModeloImportacao(ModeloBase):
    """Mapeamento de colunas salvo para reaproveitar na próxima importação da mesma fonte."""

    nome = models.CharField(max_length=100)
    fonte = models.CharField(max_length=200)
    mapeamento = models.JSONField(
        default=dict, help_text="{campo da plataforma: nome da coluna no arquivo}."
    )
    srid = models.PositiveIntegerField(default=4326)
    usar_ponto_interior = models.BooleanField(default=False)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        ordering = ["fonte", "nome"]
        constraints = [
            models.UniqueConstraint(fields=["fonte", "nome"], name="modelo_importacao_unico")
        ]

    def __str__(self) -> str:
        return f"{self.nome} ({self.fonte})"


@pghistory.track(*eventos())
class ParNaoDuplicado(ModeloBase):
    """Par de árvores revisado e declarado **não** duplicado (RF-INV-014)."""

    arvore_a = models.ForeignKey(Arvore, on_delete=models.CASCADE, related_name="+")
    arvore_b = models.ForeignKey(Arvore, on_delete=models.CASCADE, related_name="+")
    revisado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["arvore_a", "arvore_b"], name="par_nao_duplicado_unico"
            ),
            models.CheckConstraint(
                condition=models.Q(arvore_a__lt=models.F("arvore_b")), name="par_ordenado"
            ),
        ]
