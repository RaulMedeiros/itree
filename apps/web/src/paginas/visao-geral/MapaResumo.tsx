import { territoriosGeojson, useMapaCamadas } from "@itree/api-client";
import { ROTULOS_CONDICAO } from "@itree/domain";
import { Link } from "@tanstack/react-router";
import type { GeoJSONSource, Map as MapaMapLibre } from "maplibre-gl";
import { Maximize2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { Mapa } from "../../mapa/Mapa";
import { limitesDosPontos } from "../../mapa/enquadramento";
import {
  CORES_CONDICAO,
  aoFaltarImagem,
  pinturaArvores,
  registrarIcones,
} from "../../mapa/simbologia";
import {
  EDICAO_CALOR_PADRAO,
  ZOOM_MINIMO_PONTOS,
  adicionarCalorArvores,
  trocarFonteCalor,
} from "../../mapa/calor";
import { LegendaCalorCompacta } from "../../mapa/LegendaCalor";
import { edicaoImportada, type Edicao } from "../../mapa/levantamentos";
import { urlApi } from "../../mapa/url";

/** Mapa do território na visão geral: árvores pela condição aparente. */
export function MapaResumo() {
  const camadas = useMapaCamadas();
  const mapa = useRef<MapaMapLibre | null>(null);
  const [pronto, setPronto] = useState(false);
  const limites = camadas.data?.data.limites_escopo;
  const [edicao, setEdicao] = useState<Edicao>(EDICAO_CALOR_PADRAO);
  const importada = edicaoImportada(camadas.data?.data.levantamentos, edicao);
  // Só a abertura decide o enquadramento: trocar a edição não move a câmera.
  const calorNaAbertura = useRef<boolean | undefined>(undefined);
  calorNaAbertura.current ??= importada;

  const aoCarregar = (m: MapaMapLibre) => {
    mapa.current = m;
    registrarIcones(m);
    m.on("styleimagemissing", (e) => aoFaltarImagem(m, e.id));
    m.addSource("bairros", { type: "geojson", data: { type: "FeatureCollection", features: [] } });
    m.addLayer({
      id: "bairros",
      type: "line",
      source: "bairros",
      paint: { "line-color": "#2b5f45", "line-width": 1.2, "line-opacity": 0.7 },
    });
    m.addSource("arvores", {
      type: "vector",
      tiles: [urlApi("/api/v1/mapa/tiles/arvores/{z}/{x}/{y}")],
    });
    m.addLayer({
      id: "arvores",
      type: "circle",
      source: "arvores",
      "source-layer": "arvores",
      minzoom: ZOOM_MINIMO_PONTOS,
      filter: ["==", ["get", "quantidade"], 1],
      paint: pinturaArvores("condicao") as never,
    });
    // Invisível e sem zoom mínimo: faz os tiles do inventário serem pedidos também no zoom
    // afastado, para o enquadramento pelos dados.
    m.addLayer({
      id: "arvores-enquadramento",
      type: "circle",
      source: "arvores",
      "source-layer": "arvores",
      paint: { "circle-radius": 0, "circle-opacity": 0 },
    });
    adicionarCalorArvores(m, { antesDe: "arvores" });
    setPronto(true);
  };

  useEffect(() => {
    if (!pronto) return;
    void territoriosGeojson({ tipo: "bairro", precisao: 5 }).then(({ data }) =>
      (mapa.current?.getSource("bairros") as GeoJSONSource | undefined)?.setData(
        data as Parameters<GeoJSONSource["setData"]>[0],
      ),
    );
  }, [pronto]);

  useEffect(() => {
    if (!pronto || !limites) return;
    const m = mapa.current;
    if (!m) return;
    m.fitBounds(limites as [number, number, number, number], { padding: 24, duration: 0 });
    // Sem o calor (levantamento não importado), o município inteiro quase não mostra árvores:
    // depois de carregar os tiles, reenquadra pela extensão do inventário (R3-16). Com o calor, o
    // território todo tem dado e fica enquadrado.
    if (calorNaAbertura.current) return;
    m.once("idle", () => {
      const pontos = m
        .querySourceFeatures("arvores", { sourceLayer: "arvores" })
        .flatMap((f) =>
          f.geometry.type === "Point" ? [f.geometry.coordinates as [number, number]] : [],
        );
      const caixa = limitesDosPontos(pontos);
      if (caixa) m.fitBounds(caixa, { padding: 40, maxZoom: 15, duration: 0 });
    });
  }, [pronto, limites]);

  useEffect(() => {
    if (pronto && mapa.current) trocarFonteCalor(mapa.current, edicao);
  }, [pronto, edicao]);

  return (
    <section className="flex flex-col overflow-hidden rounded-xl border border-borda bg-superficie">
      <div className="flex items-center justify-between px-4 pt-4 pb-2">
        <div>
          <h2 className="font-semibold">Árvores no território</h2>
          <p className="text-xs text-texto-suave">
            Densidade das árvores mapeadas; ao aproximar, inventário pela condição aparente validada
          </p>
        </div>
        <Link
          to="/mapa"
          className="inline-flex items-center gap-1 text-sm text-marca-escura hover:underline"
        >
          <Maximize2 className="size-3.5" aria-hidden /> Abrir mapa
        </Link>
      </div>
      <Mapa
        base="ruas"
        rotulo="Mapa resumido das árvores do seu escopo"
        // Altura própria: o contêiner interno do mapa usa `h-full`, que vira 0 quando o
        // pai só tem `min-height` (o mapa aparecia em branco).
        className="h-80 shrink-0"
        aoCarregar={aoCarregar}
      />
      <ul className="flex flex-wrap gap-x-4 gap-y-1 px-4 py-2.5 text-xs text-texto-suave">
        {(Object.keys(CORES_CONDICAO) as (keyof typeof CORES_CONDICAO)[]).map((c) => (
          <li key={c} className="flex items-center gap-1.5">
            <span
              className="inline-block size-2.5 rounded-full ring-1 ring-black/10"
              style={{ background: CORES_CONDICAO[c] }}
            />
            {ROTULOS_CONDICAO[c]}
          </li>
        ))}
        <li className="w-full">
          <LegendaCalorCompacta edicao={edicao} aoMudarEdicao={setEdicao} importada={importada} />
        </li>
      </ul>
    </section>
  );
}
