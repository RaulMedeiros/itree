"""Imprime os identificadores usados por capturar.js (executar com manage shell)."""
import json
from itree.inventario.models import Arvore, Especie
from itree.evidencias.models import Evidencia
from itree.qualidade.models import InferenciaIA
from itree.inspecoes.models import Inspecao
from itree.ocorrencias.models import Ocorrencia
from itree.alertas.models import AlertaAmbiental as Alerta
from itree.contas.models import Usuario
from itree.territorio.models import Territorio
# Bairro com mais árvores: usado nas capturas que dependem do nome de um bairro.
bairro_demo_obj = max(
    Territorio.objects.filter(tipo="bairro"),
    key=lambda t: Arvore.objects.filter(geom__intersects=t.geom).count(),
)
bairro_demo = bairro_demo_obj.nome
ev = Evidencia.objects.filter(estado="disponivel").order_by("criado_em").first()
insp = Inspecao.objects.filter(estado="em_revisao").order_by("-recebida_em").first()
oco = Ocorrencia.objects.filter(estado="em_atendimento", risco_confirmado=True).first() or Ocorrencia.objects.filter(estado="em_atendimento").first()
arv = insp.arvore
foto = ev.arvore if ev else arv
from itree.deteccao.models import LoteDeteccao
lote_det = LoteDeteccao.objects.filter(sensor="video_rua").order_by("-criado_em").first()
det = Arvore.objects.filter(confirmada=False, situacao="ativa").order_by("-confianca").first()
# Árvore com data de plantio só do ano (a ficha diz "Plantada em AAAA"); a semeadura é SINTÉTICA.
plantada = Arvore.objects.filter(data_plantio__isnull=False, data_plantio_precisao="ano", situacao="ativa").first() or Arvore.objects.filter(data_plantio__isnull=False, situacao="ativa").first()
print(json.dumps({"arvore_plantio": str(plantada.id) if plantada else "", "lote_deteccao": str(lote_det.id) if lote_det else "", "arvore_detectada": str(det.id) if det else "", "det_lon": det.geom.x if det else 0, "det_lat": det.geom.y if det else 0,"arvore_foto": str(ev.arvore_id or "") if ev else "", "foto_lon": foto.geom.x, "foto_lat": foto.geom.y, "arvore": str(arv.id), "lon": arv.geom.x, "lat": arv.geom.y,
 "arvore_ia": str(InferenciaIA.objects.first().arvore_id), "inspecao": str(insp.id), "ocorrencia": str(oco.id),
 "alerta": str(Alerta.objects.order_by("numero").first().id), "especie": str(Especie.objects.get(nome_cientifico="Anacardium occidentale").id), "usuario": str(Usuario.objects.get(email="clara.campos@itree.local").id), "bairro_demo": bairro_demo, "bairro_demo_id": str(bairro_demo_obj.id)}))
