"""Data de plantio: leitura de texto com precisão, e a regra de qual fonte vale.

A data guardada é sempre o **início** do período informado: "2019" vira 2019-01-01 com precisão
``ano``; "03/2019" vira 2019-03-01 com precisão ``mes``. A precisão diz como ler a data na tela
("plantada em 2019") e a linha do tempo do mapa usa a data guardada, isto é, o início do período.
"""

import re
from datetime import date

from .models import PrecisaoData

ANO_MINIMO = 1800

_DIA_BR = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_DIA_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$")
_MES_BR = re.compile(r"^(\d{1,2})/(\d{4})$")
_MES_ISO = re.compile(r"^(\d{4})-(\d{1,2})$")
_ANO = re.compile(r"^(\d{4})$")

FORMATOS_ACEITOS = "dd/mm/aaaa, aaaa-mm-dd, mm/aaaa ou aaaa"


def interpretar(valor, hoje: date | None = None) -> tuple[date, str] | None:
    """``(data, precisao)`` do texto, ou ``None`` se vazio. Texto fora dos formatos aceitos, data
    impossível ou no futuro levanta ``ValueError`` com a mensagem para o usuário."""
    if valor is None:
        return None
    texto = str(valor).strip()
    if texto.endswith(".0"):  # ano que a planilha leu como número
        texto = texto[:-2]
    if not texto:
        return None
    if "T" in texto or (" " in texto and _DIA_ISO.match(texto.split(" ")[0])):
        texto = re.split(r"[T ]", texto)[0]  # data e hora de planilha: só a data
    try:
        if m := _DIA_BR.match(texto):
            dia, mes, ano, precisao = int(m[1]), int(m[2]), int(m[3]), PrecisaoData.DIA
        elif m := _DIA_ISO.match(texto):
            ano, mes, dia, precisao = int(m[1]), int(m[2]), int(m[3]), PrecisaoData.DIA
        elif m := _MES_BR.match(texto):
            mes, ano, dia, precisao = int(m[1]), int(m[2]), 1, PrecisaoData.MES
        elif m := _MES_ISO.match(texto):
            ano, mes, dia, precisao = int(m[1]), int(m[2]), 1, PrecisaoData.MES
        elif m := _ANO.match(texto):
            ano, mes, dia, precisao = int(m[1]), 1, 1, PrecisaoData.ANO
        else:
            raise ValueError(f"Data de plantio '{texto}' não reconhecida; use {FORMATOS_ACEITOS}.")
        data = date(ano, mes, dia)
    except ValueError as exc:
        if "não reconhecida" in str(exc):
            raise
        raise ValueError(f"Data de plantio '{texto}' inexistente no calendário.") from exc
    if data.year < ANO_MINIMO:
        raise ValueError(f"Data de plantio '{texto}' anterior a {ANO_MINIMO}.")
    if data > (hoje or date.today()):
        raise ValueError(f"Data de plantio '{texto}' está no futuro.")
    return data, precisao


def texto_da_data(data: date | None, precisao: str) -> str:
    """Como mostrar a data conforme a precisão: "05/03/2019", "03/2019", "2019" ou "c. 2019"
    (estimada, só o ano)."""
    if data is None:
        return ""
    if precisao == PrecisaoData.DIA:
        return data.strftime("%d/%m/%Y")
    if precisao == PrecisaoData.MES:
        return data.strftime("%m/%Y")
    if precisao == PrecisaoData.ESTIMADA:
        return f"c. {data.year}"
    return str(data.year)
