from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from itree.areas_verdes.serializers import AreaVerdeResumoSerializer
from itree.areas_verdes.servico import area_verde_do_ponto
from itree.core import armazenamento
from itree.core.geo import ponto
from itree.iluminacao.serializers import PosteProximoSerializer
from itree.iluminacao.servico import poste_mais_proximo
from itree.territorio.serializers import TerritorioResumoSerializer

from .models import (
    FONTE_PLANTIO_CAMPO,
    FONTE_PLANTIO_INVENTARIO,
    UNIDADES_POR_TIPO,
    Arvore,
    Especie,
    EstadoEspecie,
    EstadoLote,
    IdentificadorExterno,
    LoteImportacao,
    Medida,
    MetodoMedida,
    ModeloImportacao,
    ModoImportacao,
    OrigemLocalizacao,
    OrigemValor,
    PrecisaoData,
)

# Fontes que a edição pela API aceita; "importação: ..." e "estimada pela detecção" vêm dos fluxos.
FONTES_EDITAVEIS_DATA_PLANTIO = (FONTE_PLANTIO_INVENTARIO, FONTE_PLANTIO_CAMPO)


class LocalizacaoSerializer(serializers.Serializer):
    longitude = serializers.FloatField(min_value=-180, max_value=180)
    latitude = serializers.FloatField(min_value=-90, max_value=90)


class CampoLocalizacao(serializers.Field):
    """Ponto WGS 84 como {longitude, latitude}."""

    def to_representation(self, valor):
        return {"longitude": valor.x, "latitude": valor.y} if valor else None

    def to_internal_value(self, dados):
        s = LocalizacaoSerializer(data=dados)
        s.is_valid(raise_exception=True)
        return ponto(s.validated_data["longitude"], s.validated_data["latitude"])


extend_schema_field(LocalizacaoSerializer(allow_null=True))(CampoLocalizacao)


class ImagemEspecieMixin(serializers.Serializer):
    imagem_url = serializers.SerializerMethodField(
        help_text="Cópia local (URL temporária) quando houver; senão, a miniatura da origem."
    )

    def get_imagem_url(self, obj) -> str:
        if obj.imagem_chave and armazenamento.s3_configurado():
            return armazenamento.url_download(obj.imagem_chave, expira=3600)
        return obj.imagem_url


class EspecieSerializer(ImagemEspecieMixin, serializers.ModelSerializer):
    sucessora = serializers.PrimaryKeyRelatedField(
        queryset=Especie.objects.all(), allow_null=True, required=False
    )
    arvores_no_escopo = serializers.IntegerField(
        read_only=True, default=None, help_text="Árvores ativas desta espécie no seu escopo."
    )
    gbif_url = serializers.CharField(read_only=True)
    wikidata_url = serializers.CharField(read_only=True)
    flora_brasil_url = serializers.CharField(read_only=True)

    class Meta:
        model = Especie
        fields = [
            "id",
            "nome_cientifico",
            "familia",
            "nomes_comuns",
            "nativa_brasil",
            "ativa",
            "sucessora",
            "fonte_taxonomica",
            "arvores_no_escopo",
            "referencias_situacao",
            "referencias_mensagem",
            "referencias_consultadas_em",
            "wikidata_id",
            "wikidata_url",
            "wikipedia_idioma",
            "wikipedia_titulo",
            "wikipedia_url",
            "wikipedia_descricao",
            "wikipedia_resumo",
            "gbif_id",
            "gbif_url",
            "flora_brasil_id",
            "flora_brasil_url",
            "imagem_url",
            "imagem_pagina_url",
            "imagem_autor",
            "imagem_licenca",
            "imagem_licenca_url",
            "imagem_fonte",
        ]
        read_only_fields = [
            "referencias_situacao",
            "referencias_mensagem",
            "referencias_consultadas_em",
            "wikidata_id",
            "wikipedia_idioma",
            "wikipedia_titulo",
            "wikipedia_url",
            "wikipedia_descricao",
            "wikipedia_resumo",
            "gbif_id",
            "flora_brasil_id",
            "imagem_pagina_url",
            "imagem_autor",
            "imagem_licenca",
            "imagem_licenca_url",
            "imagem_fonte",
        ]


class EspecieCartaoSerializer(ImagemEspecieMixin, serializers.ModelSerializer):
    """Resumo da espécie com imagem e links, para a ficha da árvore."""

    flora_brasil_url = serializers.CharField(read_only=True)

    class Meta:
        model = Especie
        fields = [
            "id",
            "nome_cientifico",
            "nomes_comuns",
            "familia",
            "nativa_brasil",
            "wikipedia_url",
            "flora_brasil_url",
            "wikipedia_descricao",
            "imagem_url",
            "imagem_autor",
            "imagem_licenca",
            "imagem_licenca_url",
            "imagem_pagina_url",
            "imagem_fonte",
        ]


class EspecieResumoSerializer(serializers.ModelSerializer):
    class Meta:
        model = Especie
        fields = ["id", "nome_cientifico", "nomes_comuns"]


def medidas_atuais_da_arvore(arvore) -> list:
    """Medida aplicada mais recente de cada tipo (as de inspeção só valem depois de aplicadas)."""
    atuais = {}
    for medida in arvore.medidas.filter(aplicada=True).select_related("responsavel"):
        atuais.setdefault(medida.tipo, medida)
    return list(atuais.values())


class MedidaSerializer(serializers.ModelSerializer):
    responsavel_nome = serializers.SerializerMethodField()

    class Meta:
        model = Medida
        fields = [
            "id",
            "tipo",
            "valor",
            "unidade",
            "metodo",
            "origem",
            "data_medicao",
            "responsavel_nome",
            "observacao",
            "criado_em",
        ]
        read_only_fields = ["unidade", "criado_em"]

    def get_responsavel_nome(self, obj) -> str:
        if obj.responsavel:
            return obj.responsavel.nome or obj.responsavel.email
        return obj.responsavel_texto

    def validate(self, attrs):
        metodo, origem = attrs.get("metodo"), attrs.get("origem")
        estimativos = {MetodoMedida.VISUAL, MetodoMedida.IMAGEM}
        if origem == OrigemValor.MEDIDO and metodo in estimativos:
            raise serializers.ValidationError(
                {
                    "origem": "Estimativas visuais ou por imagem não podem ser registradas "
                    "como medidas."
                }
            )
        if origem == OrigemValor.IMPORTADO:
            raise serializers.ValidationError(
                {"origem": "Valores importados só entram por importação em lote."}
            )
        if attrs.get("valor") is not None and attrs["valor"] <= 0:
            raise serializers.ValidationError({"valor": "O valor deve ser positivo."})
        return attrs

    def create(self, validated_data):
        validated_data["unidade"] = UNIDADES_POR_TIPO[validated_data["tipo"]]
        return super().create(validated_data)


class IdentificadorExternoSerializer(serializers.ModelSerializer):
    class Meta:
        model = IdentificadorExterno
        fields = ["fonte", "valor"]


class ArvoreResumoSerializer(serializers.ModelSerializer):
    codigo = serializers.CharField(read_only=True)
    especie = EspecieResumoSerializer(read_only=True, allow_null=True)
    localizacao = CampoLocalizacao(source="geom", read_only=True)
    bairro = TerritorioResumoSerializer(read_only=True)
    valida = serializers.BooleanField(read_only=True)
    ocorrencias_abertas = serializers.IntegerField(read_only=True, default=0)
    deteccao = serializers.CharField(
        read_only=True,
        help_text='Sensor da detecção que originou o registro: "satelite", "video_rua" ou vazio.',
    )
    faixa_confianca = serializers.SerializerMethodField(
        help_text='Selo de confiança da detecção: "baixa", "media" ou "alta" (vazio se não '
        "houver confiança)."
    )

    class Meta:
        model = Arvore
        fields = [
            "id",
            "codigo",
            "especie",
            "especie_estado",
            "especie_texto_original",
            "localizacao",
            "localizacao_origem",
            "precisao_m",
            "endereco",
            "bairro",
            "situacao",
            "valida",
            "origem_registro",
            "deteccao",
            "confirmada",
            "confianca",
            "faixa_confianca",
            "ultima_vez_vista_em",
            "ocorrencias_abertas",
            "condicao_aparente",
            "condicao_aparente_em",
            "ultima_inspecao_em",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = [
            "condicao_aparente",
            "condicao_aparente_em",
            "ultima_inspecao_em",
            "confirmada",
            "confianca",
            "ultima_vez_vista_em",
        ]

    def get_faixa_confianca(self, obj) -> str:
        from itree.deteccao.confianca import faixa_de_confianca

        return faixa_de_confianca(obj.confianca)


class ArvoreSerializer(ArvoreResumoSerializer):
    """Detalhe e edição. Campos validados exigem justificativa (RF-INV-009)."""

    especie_id = serializers.PrimaryKeyRelatedField(
        source="especie",
        queryset=Especie.objects.filter(ativa=True),
        allow_null=True,
        required=False,
        write_only=True,
    )
    localizacao = CampoLocalizacao(source="geom", required=False, allow_null=True)
    identificadores = IdentificadorExternoSerializer(many=True, read_only=True)
    medidas_atuais = serializers.SerializerMethodField()
    fundida_em = serializers.SerializerMethodField()
    lote = serializers.SerializerMethodField()
    criado_por_nome = serializers.SerializerMethodField()
    motivo = serializers.CharField(
        write_only=True, required=False, allow_blank=True, max_length=500
    )

    especie_cartao = EspecieCartaoSerializer(source="especie", read_only=True, allow_null=True)
    em_area_verde = serializers.SerializerMethodField()
    poste_mais_proximo = serializers.SerializerMethodField()

    class Meta(ArvoreResumoSerializer.Meta):
        fields = [
            *ArvoreResumoSerializer.Meta.fields,
            "especie_cartao",
            "em_area_verde",
            "poste_mais_proximo",
            "especie_id",
            "identificadores",
            "medidas_atuais",
            "fundida_em",
            "motivo_situacao",
            "lote",
            "criado_por_nome",
            "observacoes",
            "confirmada_em",
            "data_plantio",
            "data_plantio_precisao",
            "data_plantio_fonte",
            "motivo",
        ]
        extra_kwargs = {
            "data_plantio_precisao": {"required": False},
            "data_plantio_fonte": {"required": False},
        }
        read_only_fields = [
            "situacao",
            "origem_registro",
            "motivo_situacao",
            "condicao_aparente",
            "condicao_aparente_em",
            "ultima_inspecao_em",
            "confirmada",
            "confianca",
            "ultima_vez_vista_em",
        ]

    @extend_schema_field(MedidaSerializer(many=True))
    def get_medidas_atuais(self, obj):
        """Medida mais recente de cada tipo."""
        return MedidaSerializer(medidas_atuais_da_arvore(obj), many=True).data

    @extend_schema_field(AreaVerdeResumoSerializer(allow_null=True))
    def get_em_area_verde(self, obj):
        """Praça, parque ou unidade de conservação que contém a árvore, se houver."""
        area = area_verde_do_ponto(obj.geom)
        return AreaVerdeResumoSerializer(area).data if area else None

    @extend_schema_field(PosteProximoSerializer(allow_null=True))
    def get_poste_mais_proximo(self, obj):
        """Ponto de iluminação pública mais próximo, se houver um a até 15 m (SEINF)."""
        return poste_mais_proximo(obj.geom)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_fundida_em(self, obj):
        return str(obj.fundida_em_id) if obj.fundida_em_id else None

    @extend_schema_field(serializers.DictField(allow_null=True))
    def get_lote(self, obj):
        if not obj.lote_id:
            return None
        return {"id": str(obj.lote_id), "numero": obj.lote.numero, "fonte": obj.lote.fonte}

    def get_criado_por_nome(self, obj) -> str:
        return (obj.criado_por.nome or obj.criado_por.email) if obj.criado_por else ""

    def validate_data_plantio_fonte(self, valor):
        if valor and valor not in FONTES_EDITAVEIS_DATA_PLANTIO:
            raise serializers.ValidationError(
                f"Use {' ou '.join(repr(f) for f in FONTES_EDITAVEIS_DATA_PLANTIO)}."
            )
        return valor

    def _validar_data_plantio(self, attrs):
        """Data e precisão andam juntas: a data guardada é o início do período, a fonte é do
        inventário (ou do campo) e limpar a data limpa as duas."""
        if not any(k in attrs for k in ("data_plantio", "data_plantio_precisao")):
            return
        data = attrs.get("data_plantio", self.instance.data_plantio if self.instance else None)
        precisao = attrs.get(
            "data_plantio_precisao",
            self.instance.data_plantio_precisao if self.instance else "",
        )
        if data is None:
            attrs["data_plantio"] = None
            attrs["data_plantio_precisao"] = ""
            attrs["data_plantio_fonte"] = ""
            return
        if data > timezone.localdate():
            raise serializers.ValidationError({"data_plantio": "A data está no futuro."})
        precisao = precisao or PrecisaoData.DIA
        if precisao == PrecisaoData.ANO:
            data = data.replace(month=1, day=1)
        elif precisao == PrecisaoData.MES:
            data = data.replace(day=1)
        attrs["data_plantio"], attrs["data_plantio_precisao"] = data, precisao
        if "data_plantio_fonte" not in attrs and "data_plantio" in attrs:
            attrs["data_plantio_fonte"] = FONTE_PLANTIO_INVENTARIO

    def validate(self, attrs):
        request = self.context["request"]
        instancia = self.instance
        self._validar_data_plantio(attrs)
        estado_novo = attrs.get("especie_estado")
        if estado_novo == EstadoEspecie.CONFIRMADA and not request.user.tem_permissao(
            "inspecoes.validar"
        ):
            raise serializers.ValidationError(
                {"especie_estado": "Só revisores podem confirmar a espécie."}
            )
        if estado_novo == EstadoEspecie.SUGERIDA_IA:
            raise serializers.ValidationError(
                {"especie_estado": "Sugestões de IA são registradas pelo serviço de inferência."}
            )
        if "geom" in attrs and attrs["geom"] is not None:
            attrs.setdefault("localizacao_origem", OrigemLocalizacao.ESTIMADA_WEB)
            if attrs["localizacao_origem"] == OrigemLocalizacao.GPS_CAMPO:
                raise serializers.ValidationError(
                    {"localizacao_origem": "Localização GPS de campo só vem do aplicativo."}
                )
        if instancia is not None:
            validados = []
            if instancia.especie_estado == EstadoEspecie.CONFIRMADA and (
                ("especie" in attrs and attrs["especie"] != instancia.especie)
                or (estado_novo and estado_novo != instancia.especie_estado)
            ):
                validados.append("espécie confirmada")
            if instancia.localizacao_origem == OrigemLocalizacao.GPS_CAMPO and "geom" in attrs:
                validados.append("localização de campo")
            if validados and not attrs.get("motivo", "").strip():
                raise serializers.ValidationError(
                    {"motivo": f"Informe a justificativa para alterar {', '.join(validados)}."}
                )
        return attrs

    def create(self, validated_data):
        validated_data.pop("motivo", None)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop("motivo", None)
        return super().update(instance, validated_data)


class AcaoComMotivoSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=500)


class AcaoComMotivoOpcionalSerializer(serializers.Serializer):
    motivo = serializers.CharField(max_length=500, required=False, allow_blank=True)


class ObservacaoSerializer(serializers.Serializer):
    """Passagem de detecção automática por uma árvore."""

    id = serializers.UUIDField()
    sensor = serializers.CharField()
    resultado = serializers.CharField()
    confianca = serializers.FloatField()
    faixa_confianca = serializers.SerializerMethodField()
    capturada_em = serializers.DateField()
    incerteza_m = serializers.FloatField()
    id_rastreamento = serializers.CharField()
    lote_id = serializers.UUIDField()
    lote_projeto = serializers.CharField(source="lote.projeto_origem")
    lote_versao_modelo = serializers.CharField(source="lote.versao_modelo")
    valores = serializers.DictField()

    def get_faixa_confianca(self, obj) -> str:
        from itree.deteccao.confianca import faixa_de_confianca

        return faixa_de_confianca(obj.confianca)


class FusaoSerializer(serializers.Serializer):
    descartar = serializers.PrimaryKeyRelatedField(queryset=Arvore.objects.all())
    campos_da_outra = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    motivo = serializers.CharField(max_length=500)


class ParDuplicidadeSerializer(serializers.Serializer):
    arvore_a = ArvoreResumoSerializer()
    arvore_b = ArvoreResumoSerializer()
    distancia_m = serializers.FloatField()
    criterio = serializers.CharField()


class ParRevisadoSerializer(serializers.Serializer):
    arvore_a = serializers.PrimaryKeyRelatedField(queryset=Arvore.objects.all())
    arvore_b = serializers.PrimaryKeyRelatedField(queryset=Arvore.objects.all())


class DiferencaImportacaoSerializer(serializers.Serializer):
    campo = serializers.CharField()
    rotulo = serializers.CharField()
    antigo = serializers.CharField(allow_blank=True, help_text="Valor atual; vazio se não há.")
    novo = serializers.CharField()


class ExistenteImportacaoSerializer(serializers.Serializer):
    arvore_id = serializers.UUIDField()
    codigo = serializers.CharField()
    diferencas = DiferencaImportacaoSerializer(many=True)


class DuplicataImportacaoSerializer(serializers.Serializer):
    arvore_id = serializers.UUIDField()
    codigo = serializers.CharField()
    distancia_m = serializers.FloatField()


class LinhaImportacaoSerializer(serializers.Serializer):
    indice = serializers.IntegerField()
    dados = serializers.DictField()
    erros = serializers.ListField(child=serializers.CharField())
    avisos = serializers.ListField(child=serializers.CharField())
    existente = ExistenteImportacaoSerializer(
        required=False,
        help_text="O identificador já existe na fonte: a árvore e o que mudaria no modo atualizar.",
    )
    duplicata = DuplicataImportacaoSerializer(
        required=False, help_text="Árvore ativa já cadastrada a poucos metros (linha nova)."
    )
    especie_ambigua = serializers.ListField(
        child=serializers.CharField(),
        required=False,
        help_text="Espécies do catálogo que têm o nome popular informado.",
    )


class ResumoImportacaoSerializer(serializers.Serializer):
    a_criar = serializers.IntegerField()
    a_atualizar = serializers.IntegerField()
    sem_mudanca = serializers.IntegerField()
    duplicatas = serializers.IntegerField()
    ambiguas = serializers.IntegerField()

    def to_representation(self, instance):
        # Lotes anteriores ao resumo (migração 0009) guardam ``{}``: as contagens valem zero.
        return super().to_representation({campo: 0 for campo in self.fields} | (instance or {}))


class LoteImportacaoSerializer(serializers.ModelSerializer):
    usuario_nome = serializers.SerializerMethodField()
    pode_desfazer = serializers.SerializerMethodField()
    motivo_nao_desfazer = serializers.SerializerMethodField()
    arvores_criadas = serializers.SerializerMethodField()
    resumo = ResumoImportacaoSerializer(read_only=True)

    class Meta:
        model = LoteImportacao
        fields = [
            "id",
            "numero",
            "arquivo_nome",
            "formato",
            "fonte",
            "fonte_url",
            "data_referencia",
            "mapeamento",
            "estado",
            "usuario_nome",
            "total_linhas",
            "linhas_validas",
            "arvores_criadas",
            "modo",
            "ignorar_duplicatas",
            "usar_ponto_interior",
            "resumo",
            "linhas_atualizadas",
            "linhas_ignoradas",
            "linhas_processadas",
            "linhas_com_falha",
            "erro",
            "confirmado_em",
            "desfeito_em",
            "criado_em",
            "pode_desfazer",
            "motivo_nao_desfazer",
        ]

    def get_usuario_nome(self, obj) -> str:
        return obj.usuario.nome or obj.usuario.email

    def get_arvores_criadas(self, obj) -> int:
        return obj.arvores.count()

    def _motivo(self, obj):
        from .importacao import motivo_impede_desfazer

        return motivo_impede_desfazer(obj)

    def get_pode_desfazer(self, obj) -> bool:
        return obj.estado == EstadoLote.CONFIRMADO and self._motivo(obj) is None

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_motivo_nao_desfazer(self, obj):
        return self._motivo(obj) if obj.estado == EstadoLote.CONFIRMADO else None


class FalhaImportacaoSerializer(serializers.Serializer):
    indice = serializers.IntegerField(help_text="Número da linha no arquivo.")
    motivo = serializers.CharField()


class LoteImportacaoDetalheSerializer(LoteImportacaoSerializer):
    linhas = LinhaImportacaoSerializer(many=True, read_only=True)
    falhas = FalhaImportacaoSerializer(many=True, read_only=True)

    class Meta(LoteImportacaoSerializer.Meta):
        fields = [*LoteImportacaoSerializer.Meta.fields, "falhas", "linhas"]


class NovaImportacaoSerializer(serializers.Serializer):
    arquivo = serializers.FileField()
    usar_ponto_interior = serializers.BooleanField(
        default=False,
        help_text="Shapefile, GeoPackage e KML: polígonos entram pelo ponto interior; "
        "sem isto, são recusados.",
    )
    fonte = serializers.CharField(max_length=200)
    fonte_url = serializers.URLField(required=False, allow_blank=True)
    data_referencia = serializers.DateField(required=False, allow_null=True)
    srid = serializers.IntegerField(default=4326)
    campo_latitude = serializers.CharField(required=False, allow_blank=True)
    campo_longitude = serializers.CharField(required=False, allow_blank=True)
    campo_id_externo = serializers.CharField(required=False, allow_blank=True)
    campo_especie = serializers.CharField(required=False, allow_blank=True)
    campo_endereco = serializers.CharField(required=False, allow_blank=True)
    campo_altura = serializers.CharField(required=False, allow_blank=True)
    campo_dap = serializers.CharField(required=False, allow_blank=True)
    campo_precisao = serializers.CharField(required=False, allow_blank=True)
    campo_data_plantio = serializers.CharField(
        required=False,
        allow_blank=True,
        help_text="Coluna com a data de plantio: dd/mm/aaaa, aaaa-mm-dd, mm/aaaa ou aaaa "
        "(o formato define a precisão).",
    )


class ColunasArquivoSerializer(serializers.Serializer):
    arquivo = serializers.FileField()


class ConfirmarImportacaoSerializer(serializers.Serializer):
    modo = serializers.ChoiceField(
        choices=ModoImportacao.choices,
        default=ModoImportacao.CRIAR,
        help_text="`criar` só cria as novas; `atualizar` também atualiza, pelo identificador "
        "externo da fonte, as árvores que já existem (só o que a pré-visualização mostrou).",
    )
    ignorar_duplicatas = serializers.BooleanField(
        default=False,
        help_text="Pula as linhas novas apontadas como duplicata de árvore existente.",
    )


CAMPOS_DO_MAPEAMENTO = (
    "latitude",
    "longitude",
    "id_externo",
    "especie",
    "endereco",
    "altura",
    "dap",
    "precisao",
    "data_plantio",
)


class ModeloImportacaoSerializer(serializers.ModelSerializer):
    mapeamento = serializers.DictField(
        child=serializers.CharField(max_length=200, allow_blank=True),
        help_text="{campo da plataforma: nome da coluna no arquivo}.",
    )
    criado_por_nome = serializers.SerializerMethodField()

    class Meta:
        model = ModeloImportacao
        fields = [
            "id",
            "nome",
            "fonte",
            "mapeamento",
            "srid",
            "usar_ponto_interior",
            "criado_por_nome",
            "criado_em",
            "atualizado_em",
        ]
        read_only_fields = ["criado_em", "atualizado_em"]

    def get_criado_por_nome(self, obj) -> str | None:
        return (obj.criado_por.nome or obj.criado_por.email) if obj.criado_por else None

    def validate_nome(self, valor):
        return valor.strip()

    def validate_fonte(self, valor):
        return valor.strip()

    def validate_mapeamento(self, valor):
        desconhecidos = sorted(set(valor) - set(CAMPOS_DO_MAPEAMENTO))
        if desconhecidos:
            raise serializers.ValidationError(f"Campos desconhecidos: {', '.join(desconhecidos)}.")
        return {campo: coluna for campo, coluna in valor.items() if coluna}


class ContadoresSerializer(serializers.Serializer):
    total = serializers.IntegerField()
    validos = serializers.IntegerField()
    limite_tarefas_em_lote = serializers.IntegerField(
        help_text="Máximo de árvores por lote de tarefas de inspeção."
    )
