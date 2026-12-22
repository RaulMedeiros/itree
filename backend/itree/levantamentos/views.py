"""API dos levantamentos de árvores da SEFIN. Os pontos em si são servidos como MVT pelo app
``mapa``; aqui só o resumo por edição (volume, descartes, fonte, licença e datas)."""

from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.request import Request
from rest_framework.response import Response

from itree.contas.permissoes import Permissao

from . import servico
from .serializers import ResumoLevantamentosSerializer


@extend_schema(operation_id="levantamentos_resumo", responses=ResumoLevantamentosSerializer)
@api_view(["GET"])
def resumo(request: Request):
    """Total, descartes, fonte, licença e datas de cada edição; ``sem_dado`` se não importada."""
    if not request.user.tem_permissao(Permissao.MAPA_LER):
        raise PermissionDenied()
    dados = {"edicoes": servico.resumo_das_edicoes(), "nota": servico.NOTA_COMPARACAO}
    return Response(ResumoLevantamentosSerializer(dados).data)
