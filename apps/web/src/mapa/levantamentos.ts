/**
 * Árvores mapeadas pela SEFIN (aerolevantamentos de 2016 e 2023): camadas de pontos do mapa. Ponto
 * de levantamento não é árvore do inventário, por isso o símbolo é neutro (nunca as cores da
 * condição) e as duas edições se distinguem pela forma, não só pela cor: 2016 é um anel vazado,
 * 2023 um ponto cheio pequeno com contorno. O servidor só entrega os pontos a partir do zoom 15
 * (o mesmo valor está em `ZOOM_LEVANTAMENTO`, em `backend/itree/mapa/views.py`).
 */
import type { Map as MapaMapLibre } from "maplibre-gl";

import type { TipoBase } from "./estilo";
import { urlApi } from "./url";

export const EDICOES = ["2016", "2023"] as const;
export type Edicao = (typeof EDICOES)[number];

export const ZOOM_LEVANTAMENTO = 15;

export const FRASE_PONTO =
  "Ponto de levantamento aéreo. Não foi conferido em campo e não informa a espécie.";

export const rotuloDaCamada = (e: Edicao) => `Árvores mapeadas pela prefeitura, ${e}`;

/** Id da fonte e da camada do MapLibre. */
export const camadaDoLevantamento = (e: Edicao) => `levantamento-${e}`;
export const CAMADAS_LEVANTAMENTO = EDICOES.map(camadaDoLevantamento);

/** Cores neutras (cinza-azulado); sobre o satélite, o anel fica branco. */
export const COR_LEVANTAMENTO = "#374151";

export const pinturaLevantamento = (e: Edicao, base: TipoBase = "ruas") =>
  e === "2016"
    ? {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 15, 4, 18, 8],
        "circle-color": "rgba(0, 0, 0, 0)",
        "circle-stroke-color": base === "satelite" ? "#ffffff" : COR_LEVANTAMENTO,
        "circle-stroke-width": 1.5,
      }
    : {
        "circle-radius": ["interpolate", ["linear"], ["zoom"], 15, 2.2, 18, 4],
        "circle-color": COR_LEVANTAMENTO,
        "circle-stroke-color": "#ffffff",
        "circle-stroke-width": 1,
      };

/** Fontes e camadas das duas edições, desligadas. 2023 por cima: o ponto cabe dentro do anel. */
export function adicionarLevantamentos(m: MapaMapLibre, antesDe?: string) {
  for (const e of EDICOES) {
    const id = camadaDoLevantamento(e);
    m.addSource(id, {
      type: "vector",
      tiles: [urlApi(`/api/v1/mapa/tiles/levantamento_${e}/{z}/{x}/{y}`)],
      minzoom: ZOOM_LEVANTAMENTO,
      maxzoom: 22,
    });
    m.addLayer(
      {
        id,
        type: "circle",
        source: id,
        "source-layer": `levantamento_${e}`,
        minzoom: ZOOM_LEVANTAMENTO,
        layout: { visibility: "none" },
        paint: pinturaLevantamento(e) as never,
      },
      antesDe,
    );
  }
}

/** Propriedades do ponto no tile. */
export interface PontoLevantamentoTile {
  id: string;
  ano: string;
  bairro?: string;
  fonte: string;
  data: string;
}

/** Item de `mapa/camadas` → `levantamentos` (o mesmo de `/levantamentos/resumo`). */
export interface EdicaoImportada {
  edicao: Edicao;
  sem_dado: boolean;
  datas_dos_voos?: string;
}

/** Se a edição foi importada; `undefined` enquanto a resposta não chegou (não se afirma nada). */
export function edicaoImportada(levantamentos: unknown, edicao: Edicao): boolean | undefined {
  const item = (levantamentos as EdicaoImportada[] | undefined)?.find((l) => l.edicao === edicao);
  return item && !item.sem_dado;
}

export const datasDosVoos = (levantamentos: unknown, edicao: string): string =>
  (levantamentos as EdicaoImportada[] | undefined)?.find((l) => l.edicao === edicao)
    ?.datas_dos_voos ?? "";
