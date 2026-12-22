from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView
from rest_framework.routers import DefaultRouter

from itree.alertas.views import AlertaViewSet
from itree.areas_verdes.views import AreaVerdeViewSet
from itree.auditoria.views import AuditoriaListView
from itree.conectores import views as conectores
from itree.contas.views import EquipeViewSet, UsuarioAdminViewSet, eu
from itree.core.views import OperacaoEmLoteViewSet, saude
from itree.deteccao import views as deteccao
from itree.evidencias.views import EvidenciaViewSet
from itree.iluminacao import views as iluminacao
from itree.imoveis.views import zona as macrozoneamento_zona
from itree.indicadores.implantacao import primeiros_passos
from itree.indicadores.mudancas import mudancas
from itree.indicadores.views import (
    arborizacao_entorno_geojson,
    painel,
    planejamento_criterios,
    populacao_geojson,
)
from itree.inspecoes.views import InspecaoViewSet
from itree.inventario.views import (
    ArvoreViewSet,
    EspecieViewSet,
    ImportacaoViewSet,
    ModeloImportacaoViewSet,
)
from itree.levantamentos import views as levantamentos
from itree.mapa import selecao as mapa_selecao
from itree.mapa import views as mapa
from itree.notificacoes.views import NotificacaoViewSet
from itree.ocorrencias.views import OcorrenciaViewSet, TipoOcorrenciaViewSet
from itree.qualidade.views import InferenciaViewSet, pendencias
from itree.relatorios import views as relatorios
from itree.relatorios.pacote import views as pacote
from itree.tarefas.views import TarefaViewSet
from itree.territorio.views import BairroViewSet, TerritorioViewSet

roteador = DefaultRouter(trailing_slash=False)
roteador.include_root_view = False
roteador.register("territorios", TerritorioViewSet, basename="territorio")
roteador.register("bairros", BairroViewSet, basename="bairro")
roteador.register("areas-verdes", AreaVerdeViewSet, basename="area-verde")
roteador.register("equipes", EquipeViewSet, basename="equipe")
roteador.register("admin/usuarios", UsuarioAdminViewSet, basename="usuario-admin")
roteador.register("especies", EspecieViewSet, basename="especie")
roteador.register("arvores", ArvoreViewSet, basename="arvore")
roteador.register("importacoes", ImportacaoViewSet, basename="importacao")
roteador.register("modelos-importacao", ModeloImportacaoViewSet, basename="modelo-importacao")
roteador.register("tipos-ocorrencia", TipoOcorrenciaViewSet, basename="tipo-ocorrencia")
roteador.register("ocorrencias", OcorrenciaViewSet, basename="ocorrencia")
roteador.register("evidencias", EvidenciaViewSet, basename="evidencia")
roteador.register("inspecoes", InspecaoViewSet, basename="inspecao")
roteador.register("tarefas", TarefaViewSet, basename="tarefa")
roteador.register("alertas", AlertaViewSet, basename="alerta")
roteador.register("notificacoes", NotificacaoViewSet, basename="notificacao")
roteador.register("operacoes-em-lote", OperacaoEmLoteViewSet, basename="operacao-em-lote")
roteador.register("conectores", conectores.ConectorViewSet, basename="conector")
roteador.register("inferencias", InferenciaViewSet, basename="inferencia")
roteador.register("deteccoes/lotes", deteccao.LoteDeteccaoViewSet, basename="lote-deteccao")
roteador.register("deteccoes/remocoes", deteccao.SinalRemocaoViewSet, basename="sinal-remocao")
roteador.register(
    "admin/integracoes/tokens", deteccao.TokenIntegracaoViewSet, basename="token-integracao"
)

api_v1 = [
    path("saude", saude, name="saude"),
    path("deteccoes/pontos-plantio", deteccao.pontos_plantio, name="deteccoes-pontos-plantio"),
    path("eu", eu, name="eu"),
    path("admin/auditoria", AuditoriaListView.as_view(), name="auditoria"),
    path("mapa/tiles/<str:camada>/<int:z>/<int:x>/<int:y>", mapa.tile, name="mapa-tile"),
    path("mapa/busca", mapa.busca, name="mapa-busca"),
    path("mapa/selecao", mapa_selecao.selecao, name="mapa-selecao"),
    path("mapa/selecao/exportar", mapa_selecao.selecao_exportar, name="mapa-selecao-exportar"),
    path("indicadores/painel", painel, name="indicadores-painel"),
    path("mudancas", mudancas, name="mudancas"),
    path("implantacao/primeiros-passos", primeiros_passos, name="implantacao-primeiros-passos"),
    path(
        "indicadores/externos/arborizacao-entorno",
        arborizacao_entorno_geojson,
        name="indicadores-arborizacao-entorno",
    ),
    path(
        "indicadores/externos/populacao",
        populacao_geojson,
        name="indicadores-populacao",
    ),
    path("planejamento/criterios", planejamento_criterios, name="planejamento-criterios"),
    path("macrozoneamento/zona", macrozoneamento_zona, name="macrozoneamento-zona"),
    path(
        "iluminacao/arvores-proximas",
        iluminacao.ArvoresProximasView.as_view(),
        name="iluminacao-arvores-proximas",
    ),
    path("iluminacao/resumo", iluminacao.resumo, name="iluminacao-resumo"),
    path("mapa/alertas", mapa.alertas, name="mapa-alertas"),
    path("mapa/supressao-anual", mapa.supressao_anual, name="mapa-supressao-anual"),
    path("relatorios/catalogo", relatorios.catalogo, name="relatorios-catalogo"),
    path("relatorios/analise", relatorios.analise, name="relatorios-analise"),
    path("relatorios/exportar", relatorios.exportar, name="relatorios-exportar"),
    path(
        "relatorios/exportar-arvores",
        relatorios.exportar_arvores,
        name="relatorios-exportar-arvores",
    ),
    path("relatorios/painel.pdf", relatorios.painel_pdf, name="relatorios-painel-pdf"),
    path("exportacoes/pacote", pacote.pacote_criar, name="exportacoes-pacote"),
    path(
        "exportacoes/pacote/estimativa",
        pacote.pacote_estimativa,
        name="exportacoes-pacote-estimativa",
    ),
    path("exportacoes/pacotes", pacote.pacotes_listar, name="exportacoes-pacotes"),
    path("exportacoes/pacotes/<uuid:pk>", pacote.pacote_obter, name="exportacoes-pacote-obter"),
    path("qualidade/pendencias", pendencias, name="qualidade-pendencias"),
    path("levantamentos/resumo", levantamentos.resumo, name="levantamentos-resumo"),
    path("mapa/camadas", mapa.camadas, name="mapa-camadas"),
    path("mapa/serie-temporal", mapa.serie_temporal, name="mapa-serie-temporal"),
    path("mapa/situacao-na-data", mapa.situacao_na_data, name="mapa-situacao-na-data"),
    path(
        "mapa/camadas-referencia",
        conectores.camadas_referencia,
        name="mapa-camadas-referencia",
    ),
    path(
        "mapa/camadas-referencia/<uuid:pk>",
        conectores.camada_referencia,
        name="mapa-camada-referencia",
    ),
    path("", include(roteador.urls)),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
    path("django-admin/", admin.site.urls),
]

if settings.DEBUG:
    # Em produção o contrato é gerado no build (manage.py spectacular).
    urlpatterns.append(path("api/schema", SpectacularAPIView.as_view(), name="schema"))
