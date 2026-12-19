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

/** Zoom em que o calor começa a sumir e em que já sumiu, quando os pontos aparecem. */
export const ZOOM_CALOR_SOME = [14, ZOOM_INDIVIDUAL_ARVORES] as const;

/** Uma célula com muitas árvores não satura o calor sozinha: o peso para de crescer aqui. */
const PESO_MAXIMO = 8;

/**
 * Rampa do calor, do verde (poucas árvores por área) ao vermelho (muitas), passando por amarelo e
 * laranja; transparente onde não há árvore. A mesma nos dois mapas base: as cores são saturadas o
 * bastante para aparecer sobre o satélite. O calor some antes de os pontos aparecerem (zoom 15),
 * então a rampa nunca divide a tela com as cores da condição aparente.
 */
const RAMPA_VERDE_VERMELHO: readonly [number, string][] = [
  [0, "rgba(47, 158, 68, 0)"],
  [0.1, "rgba(47, 158, 68, 0.55)"],
  [0.3, "#74b816"],
  [0.5, "#fab005"],
  [0.7, "#f76707"],
  [0.85, "#e03131"],
  [1, "#a51111"],
];

export const RAMPA_CALOR: Record<TipoBase, readonly [number, string][]> = {
  ruas: RAMPA_VERDE_VERMELHO,
  satelite: RAMPA_VERDE_VERMELHO,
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
