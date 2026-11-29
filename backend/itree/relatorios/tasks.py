"""Tarefas em segundo plano dos relatórios: geração e expiração do pacote para pesquisa."""

import logging

from celery import shared_task
from django.utils import timezone

from itree.core import armazenamento

from .models import EstadoPacote, PacotePesquisa

logger = logging.getLogger(__name__)


@shared_task
def gerar_pacote_pesquisa(pacote_id: str) -> str:
    """Gera o ZIP do pacote para pesquisa. Reentrega de pacote já pronto ou expirado é ignorada."""
    from .pacote import montagem

    pacote = PacotePesquisa.objects.select_related("usuario").filter(pk=pacote_id).first()
    if pacote is None:
        return "inexistente"
    return montagem.executar(pacote).estado


@shared_task
def expirar_pacotes_pesquisa() -> int:
    """Apaga do armazenamento os ZIP vencidos e marca os pacotes como expirados."""
    vencidos = PacotePesquisa.objects.filter(
        estado=EstadoPacote.CONCLUIDO, expira_em__lt=timezone.now()
    )
    n = 0
    for pacote in vencidos:
        try:
            if pacote.chave and armazenamento.s3_configurado():
                armazenamento.apagar(pacote.chave)
        except Exception:
            logger.exception("Falha ao apagar o pacote de pesquisa %s", pacote.pk)
            continue
        pacote.estado = EstadoPacote.EXPIRADO
        pacote.chave = ""
        pacote.save(update_fields=["estado", "chave", "atualizado_em"])
        n += 1
    return n
