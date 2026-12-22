"""Importa as árvores mapeadas pela SEFIN (pontos de aerolevantamento) de uma edição.

    manage.py importar_arvores_sefin --edicao 2023
    manage.py importar_arvores_sefin --edicao 2023 --salvar-em arvores-2023.jsonl.gz
    manage.py importar_arvores_sefin --edicao 2023 --arquivo arvores-2023.jsonl.gz  # sem rede

O download é gravado num arquivo local compactado antes de tocar o banco. A importação troca só os
pontos da edição, numa transação. Nenhuma árvore do inventário é criada ou alterada.
"""

import tempfile
import time
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from itree.levantamentos import importacao


class Command(BaseCommand):
    help = "Importa os pontos de árvores do aerolevantamento da SEFIN (2016 ou 2023)."

    def add_arguments(self, parser):
        parser.add_argument("--edicao", required=True, choices=sorted(importacao.EDICOES))
        origem = parser.add_mutually_exclusive_group()
        origem.add_argument(
            "--arquivo", default=None, help="Arquivo gravado antes com --salvar-em (sem rede)."
        )
        origem.add_argument(
            "--salvar-em", default=None, help="Mantém o arquivo baixado neste caminho."
        )

    def handle(self, *args, **opts):
        inicio = time.monotonic()
        edicao = opts["edicao"]
        try:
            with tempfile.TemporaryDirectory(prefix="itree-levantamento-") as pasta:
                if opts["arquivo"]:
                    caminho = Path(opts["arquivo"])
                    if not caminho.is_file():
                        raise CommandError(f"Arquivo não encontrado: {caminho}")
                else:
                    destino = opts["salvar_em"] or Path(pasta) / f"arvores-{edicao}.jsonl.gz"
                    caminho = importacao.baixar(edicao, Path(destino))
                    if opts["salvar_em"]:
                        self.stdout.write(f"Arquivo gravado em {caminho}.")
                lev = importacao.importar(caminho, edicao, inicio=inicio)
        except importacao.ErroLevantamento as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(
            self.style.SUCCESS(
                f"Árvores mapeadas pela SEFIN {edicao}: {lev.lidas} ponto(s) lido(s), "
                f"{lev.importadas} importado(s) em {lev.duracao_s:.1f} s."
            )
        )
        for quantidade, motivo in [
            (lev.sem_geometria, "sem geometria"),
            (lev.coordenada_invalida, "com coordenada inválida"),
            (lev.fora_do_municipio, "fora do município"),
        ]:
            if quantidade:
                self.stdout.write(
                    self.style.WARNING(f"{quantidade} ponto(s) descartado(s) {motivo}.")
                )
