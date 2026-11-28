"""Recorte territorial do pacote de dados para pesquisa: cidade, bairros ou área desenhada.

O recorte é sempre a interseção do que a pessoa pediu com o **escopo territorial** dela
(RF-ACL-002/003): nenhuma camada sai com dado de fora do escopo, mesmo que o pedido alcance mais.
O pedido fica gravado no pacote (``dados``) e é resolvido de novo na geração em segundo plano,
com o escopo da pessoa naquele momento.
"""

from dataclasses import dataclass, field

from django.contrib.gis.db.models import Union
from django.contrib.gis.geos import GEOSGeometry, MultiPolygon
from django.db.models import QuerySet
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied, ValidationError

from itree.contas.acesso import area_do_escopo, filtrar_por_escopo
from itree.contas.models import Usuario
from itree.indicadores.externos import bairros_do_escopo
from itree.mapa.selecao import validar_poligono
from itree.territorio.models import Territorio, TipoTerritorio

CIDADE = "cidade"
BAIRROS = "bairros"
AREA = "area"
TIPOS = (CIDADE, BAIRROS, AREA)
MAXIMO_BAIRROS = 200


class RecorteSerializer(serializers.Serializer):
    tipo = serializers.ChoiceField(
        choices=TIPOS,
        help_text="`cidade` (todo o seu escopo), `bairros` (lista de ids) ou `area` (polígono).",
    )
    bairros = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        default=list,
        max_length=MAXIMO_BAIRROS,
        help_text="Ids dos bairros; só vale com `tipo = bairros`.",
    )
    geometria = serializers.JSONField(
        required=False,
        allow_null=True,
        default=None,
        help_text="Polígono GeoJSON (EPSG:4326); só vale com `tipo = area`.",
    )

    def validate(self, dados):
        tipo = dados["tipo"]
        if tipo == BAIRROS and not dados["bairros"]:
            raise serializers.ValidationError({"bairros": ["Escolha ao menos um bairro."]})
        if tipo == AREA:
            if not dados["geometria"]:
                raise serializers.ValidationError({"geometria": ["Desenhe uma área no mapa."]})
            try:
                dados["_poligono"], dados["_area_km2"] = validar_poligono(dados["geometria"])
            except serializers.ValidationError as exc:
                raise serializers.ValidationError({"geometria": exc.detail}) from exc
        return dados


@dataclass
class Recorte:
    """Recorte já resolvido: a geometria efetiva (dentro do escopo) e os bairros pedidos."""

    tipo: str
    usuario: Usuario
    geom: MultiPolygon
    bairros: list[Territorio] = field(default_factory=list)
    poligono: GEOSGeometry | None = None
    area_km2: float | None = None

    @property
    def ids_bairros(self) -> list:
        return [b.pk for b in self.bairros]

    def filtrar(
        self, qs: QuerySet, campo_geom: str = "geom", campo_bairro: str | None = None
    ) -> QuerySet:
        """Restringe ``qs`` ao recorte. Com bairros escolhidos e ``campo_bairro``, o bairro
        gravado no registro também precisa bater, para que as camadas fechem com a camada de
        bairros; a geometria dentro do escopo vale sempre."""
        if self.tipo == CIDADE:
            return filtrar_por_escopo(qs, self.usuario, campo_geom)
        if self.tipo == BAIRROS and campo_bairro:
            qs = qs.filter(**{f"{campo_bairro}__in": self.ids_bairros})
        return qs.filter(**{f"{campo_geom}__intersects": self.geom})

    def bairros_da_camada(self) -> QuerySet:
        """Bairros que entram na camada ``bairros``: os escolhidos, ou os do escopo que a cidade
        ou a área alcançam (bairro que só encosta na área não entra)."""
        if self.tipo == BAIRROS:
            return Territorio.objects.filter(pk__in=self.ids_bairros)
        bairros = bairros_do_escopo(self.usuario)
        if self.tipo == AREA:
            bairros = bairros.filter(geom__intersects=self.geom).exclude(geom__touches=self.geom)
        return bairros

    def descricao(self) -> str:
        if self.tipo == CIDADE:
            return "Todo o escopo territorial da pessoa (cidade)"
        if self.tipo == BAIRROS:
            nomes = ", ".join(sorted(b.nome for b in self.bairros))
            return f"Bairros: {nomes}"
        return f"Área desenhada ({self.area_km2:.2f} km²)"

    def como_dict(self) -> dict:
        saida: dict = {"tipo": self.tipo, "descricao": self.descricao()}
        if self.tipo == BAIRROS:
            saida["bairros"] = [
                {"id": str(b.pk), "codigo": b.codigo, "nome": b.nome}
                for b in sorted(self.bairros, key=lambda b: b.nome)
            ]
        if self.tipo == AREA:
            saida["area_km2"] = round(self.area_km2 or 0, 3)
            saida["geometria"] = {"type": "Polygon", "coordinates": self.poligono.coords}
        return saida


def _multi(geom: GEOSGeometry | None) -> MultiPolygon | None:
    """Mantém só a parte poligonal e devolve sempre um MultiPolygon (ou ``None`` se vazio)."""
    if geom is None or geom.empty:
        return None
    if geom.geom_type == "Polygon":
        return MultiPolygon(geom, srid=4326)
    if geom.geom_type == "MultiPolygon":
        return geom
    poligonos = [g for g in geom if g.geom_type in ("Polygon", "MultiPolygon")]
    partes = []
    for p in poligonos:
        partes.extend(list(p) if p.geom_type == "MultiPolygon" else [p])
    return MultiPolygon(*partes, srid=4326) if partes else None


def resolver(usuario: Usuario, dados: dict) -> Recorte:
    """Resolve o pedido (``tipo``, ``bairros``, ``geometria``) para o escopo da pessoa.

    Levanta ``PermissionDenied`` se o bairro está fora do escopo e ``ValidationError`` se o
    recorte não alcança nada dentro do escopo."""
    escopo = area_do_escopo(usuario)
    if escopo is None:
        raise PermissionDenied("Você não tem escopo territorial para exportar.")
    tipo = dados["tipo"]
    if tipo == CIDADE:
        return Recorte(tipo, usuario, escopo)
    if tipo == BAIRROS:
        ids = {str(i) for i in dados.get("bairros") or []}
        permitidos = bairros_do_escopo(usuario).filter(pk__in=ids)
        escolhidos = list(permitidos)
        if len(escolhidos) != len(ids):
            existentes = Territorio.objects.filter(tipo=TipoTerritorio.BAIRRO, pk__in=ids).count()
            if existentes != len(ids):
                raise ValidationError({"bairros": ["Há bairro que não existe."]})
            raise PermissionDenied("Há bairro fora do seu escopo territorial.")
        bruta = Territorio.objects.filter(pk__in=ids).aggregate(g=Union("geom"))["g"]
        geom = _multi(_multi(bruta).intersection(escopo)) if bruta is not None else None
        if geom is None:
            raise ValidationError({"bairros": ["Os bairros não alcançam o seu escopo."]})
        return Recorte(tipo, usuario, geom, bairros=escolhidos)
    # área desenhada
    poligono = dados.get("_poligono")
    area_km2 = dados.get("_area_km2")
    if poligono is None:
        poligono, area_km2 = validar_poligono(dados.get("geometria"))
    geom = _multi(poligono.intersection(escopo))
    if geom is None:
        raise ValidationError({"geometria": ["A área desenhada não alcança o seu escopo."]})
    return Recorte(tipo, usuario, geom, poligono=poligono, area_km2=area_km2)
