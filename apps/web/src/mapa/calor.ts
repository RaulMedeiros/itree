import type { ExpressionSpecification, Map as MapaMapLibre } from "maplibre-gl";

import type { TipoBase } from "./estilo";

/**
 * Mapa de calor das árvores (substitui os grupos com contagem e o agrupamento por bairro).
 *
 * Abaixo de `ZOOM_INDIVIDUAL_ARVORES`, o servidor entrega células finas (8 px de tela) com a
 * contagem (`quantidade`), que é o peso do calor: a cor mostra quantas árvores há por área na tela,
 * não a condição delas. A partir desse zoom, cada árvore aparece com a cor da condição, e o calor
 * some aos poucos. O mesmo valor está em `ZOOM_INDIVIDUAL_ARVORES`, em
 * `backend/itree/mapa/views.py`.
 */
export const ZOOM_INDIVIDUAL_ARVORES = 15;

/** Zoom em que o calor começa a sumir e em que já sumiu (os pontos aparecem no meio). */
export const ZOOM_CALOR_SOME = [14, 16] as const;

/** Uma célula com muitas árvores não satura o calor sozinha: o peso para de crescer aqui. */
const PESO_MAXIMO = 8;

/**
 * Rampa sequencial de um só tom (verde da marca, do claro ao escuro), transparente onde não há
 * árvore. Sobre o satélite, escuro, a rampa se inverte: densidade alta fica clara.
 */
export const RAMPA_CALOR: Record<TipoBase, readonly [number, string][]> = {
  ruas: [
    [0, "rgba(143, 211, 168, 0)"],
    [0.12, "rgba(143, 211, 168, 0.55)"],
    [0.35, "#56b07c"],
    [0.65, "#1f6b45"],
    [1, "#0b3d2a"],
  ],
  satelite: [
    [0, "rgba(31, 107, 69, 0)"],
    [0.12, "rgba(86, 176, 124, 0.6)"],
    [0.35, "#56b07c"],
    [0.65, "#8fd3a8"],
    [1, "#e3f1e8"],
  ],
};

export const corDoCalor = (base: TipoBase): ExpressionSpecification =>
  [
    "interpolate",
    ["linear"],
    ["heatmap-density"],
    ...RAMPA_CALOR[base].flat(),
  ] as unknown as ExpressionSpecification;

/** Pintura da camada `heatmap` das árvores. */
export const pinturaCalor = (base: TipoBase = "ruas") => ({
  "heatmap-weight": [
    "interpolate",
    ["linear"],
    ["coalesce", ["get", "quantidade"], 1],
    0,
    0,
    PESO_MAXIMO,
    1,
  ],
  // Em zoom afastado as células somam mais árvores por pixel: a intensidade cresce com o zoom
  // para o centro de um bairro arborizado não saturar a cidade inteira.
  "heatmap-intensity": ["interpolate", ["linear"], ["zoom"], 9, 0.15, 11, 0.35, 13, 1.5, 15, 4],
  "heatmap-radius": ["interpolate", ["linear"], ["zoom"], 9, 8, 11, 12, 13, 18, 15, 26, 16, 32],
  "heatmap-color": corDoCalor(base),
  "heatmap-opacity": [
    "interpolate",
    ["linear"],
    ["zoom"],
    ZOOM_CALOR_SOME[0],
    0.85,
    ZOOM_CALOR_SOME[1],
    0,
  ],
});

/** Acrescenta a camada de calor das árvores (fonte e camada `arvores`), antes de `antesDe`. */
export function adicionarCalorArvores(
  m: MapaMapLibre,
  base: TipoBase = "ruas",
  antesDe?: string,
  id = "arvores-calor",
) {
  m.addLayer(
    {
      id,
      type: "heatmap",
      source: "arvores",
      "source-layer": "arvores",
      maxzoom: ZOOM_CALOR_SOME[1],
      paint: pinturaCalor(base) as never,
    },
    antesDe,
  );
}

/**
 * Árvores individuais: só a partir do zoom em que o servidor as entrega uma a uma (abaixo dele,
 * uma célula com uma só árvore viraria um ponto solto no meio do calor).
 */
export const ZOOM_MINIMO_PONTOS = ZOOM_INDIVIDUAL_ARVORES;
