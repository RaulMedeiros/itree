"""Fontes do pacote: proveniência de cada dado, tabela ``fontes.csv`` e referências do
``CITATION.cff``. Usa só o que o iTree já guarda sobre cada fonte (órgão, endereço, licença ou
termos, data de referência, data de ingestão e versão). Licença não declarada na fonte aparece
como "Não declarada", nunca presumida."""

from dataclasses import dataclass
from datetime import date, datetime

from django.db.models import Max, QuerySet

SEM_LICENCA = "Não declarada"


@dataclass(frozen=True)
class Fonte:
    """Uma fonte de dados com a proveniência que o iTree guarda sobre ela."""

    fonte: str
    url: str = ""
    licenca: str = ""
    data_referencia: date | None = None
    ingerido_em: datetime | None = None
    versao: str = ""

    def chave(self) -> tuple:
        return (self.fonte, self.url, self.licenca, self.data_referencia, self.versao)

    @property
    def licenca_texto(self) -> str:
        return self.licenca or SEM_LICENCA

    def como_citar(self) -> str:
        """Citação no estilo ABNT simplificado: autor/órgão, ano de referência, endereço e data
        de ingestão. Sem inventar o que a fonte não informou."""
        partes = [self.fonte.rstrip(".")]
        if self.data_referencia:
            partes.append(f"Data de referência: {self.data_referencia:%d/%m/%Y}")
        if self.versao:
            partes.append(f"Versão: {self.versao}")
        if self.url:
            partes.append(f"Disponível em: {self.url}")
        if self.ingerido_em:
            partes.append(f"Dados ingeridos no iTree em {self.ingerido_em:%d/%m/%Y}")
        return ". ".join(partes) + "."


FONTE_PLATAFORMA = Fonte(
    fonte="iTree: registros da plataforma (cadastro de árvores, ocorrências e detecções)",
    licenca="Não declarada; consulte a prefeitura antes de republicar",
)


def de_proveniencia(
    qs: QuerySet,
    *,
    fonte: str = "fonte",
    url: str = "fonte_url",
    licenca: str = "licenca",
    data: str = "data_referencia",
    ingerido: str | None = "ingerido_em",
    versao: str | None = None,
) -> list[Fonte]:
    """Fontes distintas de um queryset com os campos de proveniência (RN-PROV-003)."""
    campos = [fonte, url, licenca, data] + ([versao] if versao else [])
    anotado = qs.values(*campos).order_by(*campos)
    if ingerido:
        anotado = anotado.annotate(_ingerido=Max(ingerido))
    saida = []
    for linha in anotado:
        saida.append(
            Fonte(
                fonte=linha[fonte] or "",
                url=linha[url] or "",
                licenca=linha[licenca] or "",
                data_referencia=linha[data],
                ingerido_em=linha.get("_ingerido"),
                versao=(linha[versao] or "") if versao else "",
            )
        )
    return saida


def reunir(por_camada: dict[str, list[Fonte]]) -> list[dict]:
    """Junta as fontes de todas as camadas sem repetir: ``[{id, camadas, fonte...}]``."""
    reunidas: dict[tuple, dict] = {}
    for camada, fontes in por_camada.items():
        for f in fontes:
            item = reunidas.setdefault(f.chave(), {"fonte": f, "camadas": []})
            if camada not in item["camadas"]:
                item["camadas"].append(camada)
            if f.ingerido_em and (
                item["fonte"].ingerido_em is None or f.ingerido_em > item["fonte"].ingerido_em
            ):
                item["fonte"] = f
    itens = sorted(reunidas.values(), key=lambda i: (i["camadas"][0], i["fonte"].fonte))
    return [{"id": f"F{n:02d}", **i} for n, i in enumerate(itens, start=1)]
