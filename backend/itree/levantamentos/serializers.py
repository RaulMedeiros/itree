from rest_framework import serializers

from .models import Edicao


class DescartesLevantamentoSerializer(serializers.Serializer):
    sem_geometria = serializers.IntegerField()
    coordenada_invalida = serializers.IntegerField()
    fora_do_municipio = serializers.IntegerField()


class EdicaoLevantamentoSerializer(serializers.Serializer):
    edicao = serializers.ChoiceField(choices=Edicao.values)
    sem_dado = serializers.BooleanField()
    nota = serializers.CharField(allow_blank=True)
    total = serializers.IntegerField(
        allow_null=True, help_text="Pontos importados; nulo sem importação (nunca zero)."
    )
    descartes = DescartesLevantamentoSerializer(allow_null=True)
    fonte = serializers.CharField()
    fonte_url = serializers.CharField(allow_blank=True)
    licenca = serializers.CharField(allow_blank=True)
    data_referencia = serializers.DateField(allow_null=True)
    datas_dos_voos = serializers.CharField(allow_blank=True)
    ingerido_em = serializers.DateTimeField(allow_null=True)


class ResumoLevantamentosSerializer(serializers.Serializer):
    edicoes = EdicaoLevantamentoSerializer(many=True)
    nota = serializers.CharField(help_text="Aviso: as edições não são comparáveis.")
