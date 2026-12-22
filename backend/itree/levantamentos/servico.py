"""Consultas sobre os levantamentos importados, usadas pelo mapa, pelo resumo e pela ficha.

Só a última importação de cada edição tem pontos (a reimportação troca os da mesma edição). Os
pontos não são árvores do inventário: nada aqui entra em contagem, mudança ou indicador.
"""

from django.db.models import Count

from .importacao import fonte
from .models import Edicao, LevantamentoArvores, PontoLevantado

NAO_IMPORTADO = "Esta edição ainda não foi importada."
NOTA_COMPARACAO = (
    "Os levantamentos usaram áreas e possivelmente critérios diferentes. "
    "A diferença entre eles não mede perda nem ganho."
)


def ultimas_importacoes() -> dict[str, LevantamentoArvores]:
    """A importação mais recente de cada edição já importada."""
    consulta = LevantamentoArvores.objects.order_by("edicao", "-ingerido_em").distinct("edicao")
    return {lote.edicao: lote for lote in consulta}


def resumo_das_edicoes() -> list[dict]:
    """Uma entrada por edição (2016 e 2023). Sem importação, ``sem_dado`` e total nulo."""
    lotes = ultimas_importacoes()
    saida = []
    for edicao in Edicao.values:
        lote = lotes.get(edicao)
        saida.append(
            {
                "edicao": edicao,
                "sem_dado": lote is None,
                "nota": NAO_IMPORTADO if lote is None else "",
                "total": lote.importadas if lote else None,
                "descartes": {
                    "sem_geometria": lote.sem_geometria,
                    "coordenada_invalida": lote.coordenada_invalida,
                    "fora_do_municipio": lote.fora_do_municipio,
                }
                if lote
                else None,
                "fonte": lote.fonte if lote else fonte(edicao),
                "fonte_url": lote.fonte_url if lote else "",
                "licenca": lote.licenca if lote else "",
                "data_referencia": lote.data_referencia if lote else None,
                "datas_dos_voos": lote.metadados.get("datas_dos_voos", "") if lote else "",
                "ingerido_em": lote.ingerido_em if lote else None,
            }
        )
    return saida


def pontos_do_bairro(bairro_id) -> dict[str, int]:
    """Edição -> número de pontos no bairro, numa consulta só."""
    linhas = (
        PontoLevantado.objects.filter(bairro_id=bairro_id)
        .values("levantamento__edicao")
        .annotate(n=Count("pk"))
        .order_by()
    )
    return {linha["levantamento__edicao"]: linha["n"] for linha in linhas}
