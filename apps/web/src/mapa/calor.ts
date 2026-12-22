import type { ExpressionSpecification, Map as MapaMapLibre, VectorTileSource } from "maplibre-gl";

import type { TipoBase } from "./estilo";
import type { Edicao } from "./levantamentos";
import { urlApi } from "./url";

/**
 * Mapa de calor das árvores, montado com os pontos mapeados pela SEFIN (não com as árvores do
 * inventário), de uma edição do levantamento (2023 por padrão).
 *
 * Abaixo de `ZOOM_INDIVIDUAL_ARVORES`, o servidor (`calor_levantamento`) entrega células de 8 px de
 * tela com a `densidade` (pontos por hectare no terreno), que é o peso do calor: a cor mostra
 * quantas árvores há por área, e vale o mesmo em qualquer zoom. A partir desse zoom o tile vem
 * vazio e aparecem as árvores do inventário, uma a uma, com a cor da condição. O calor é um retrato
 * fixo: não segue a data da linha do tempo nem os filtros das árvores (só o bairro).
 * O mesmo zoom está em `ZOOM_INDIVIDUAL_ARVORES`, em `backend/itree/mapa/views.py`.
 */
export const ZOOM_INDIVIDUAL_ARVORES = 15;

/** Zoom em que o calor começa a sumir e em que já sumiu, quando os pontos aparecem. */
export const ZOOM_CALOR_SOME = [14, ZOOM_INDIVIDUAL_ARVORES] as const;

/**
 * Densidade (árvores por hectare) que leva a cor ao vermelho mais forte. Fortaleza tem ~838 mil
 * pontos (2023) em ~314 km², perto de 27 por hectare em média: 90 é uma quadra muito arborizada.
 */
export const DENSIDADE_MAXIMA = 90;

export const EDICAO_CALOR_PADRAO: Edicao = "2023";
export const FONTE_CALOR = "calor";
/** Nome da camada dentro do tile: o mesmo nas duas edições, para trocar só a URL. */
export const CAMADA_TILE_CALOR = "calor_levantamento";
/** O calor some a partir do zoom 15; a fonte só pede tiles até o 14. */
const ZOOM_MAXIMO_TILES = ZOOM_INDIVIDUAL_ARVORES - 1;

export function urlTilesCalor(edicao: Edicao, bairro?: string) {
  const qs = new URLSearchParams(bairro ? { edicao, bairro } : { edicao });
  return urlApi(`/api/v1/mapa/tiles/${CAMADA_TILE_CALOR}/{z}/{x}/{y}?${qs}`);
}

/**
 * Raio do calor em px: o dobro do lado da célula na tela. A célula tem 8 px no zoom inteiro do
 * tile e cresce até 16 px antes do próximo; o raio acompanha (16 a 32 px em cada nível). Assim a
 * soma dos núcleos sobre uma área uniforme não depende do zoom: a cor representa a densidade.
 */
const RAIO_POR_ZOOM = [
  "interpolate",
  ["exponential", 2],
  ["zoom"],
  ...Array.from({ length: ZOOM_INDIVIDUAL_ARVORES }, (_, z) => [z, 16, z + 0.999, 32]).flat(),
];

/**
 * Com o raio no dobro da célula, a densidade do heatmap vale cerca de 1,1 × peso × intensidade
 * (núcleo gaussiano do MapLibre): intensidade 0,9 faz a `DENSIDADE_MAXIMA` chegar ao fim da rampa.
 */
const INTENSIDADE = 0.9;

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
  "heatmap-weight": ["/", ["coalesce", ["get", "densidade"], 0], DENSIDADE_MAXIMA],
  "heatmap-intensity": INTENSIDADE,
  "heatmap-radius": RAIO_POR_ZOOM,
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

/** Acrescenta a fonte `calor` e a camada de calor das árvores, antes de `antesDe`. */
export function adicionarCalorArvores(
  m: MapaMapLibre,
  {
    base = "ruas",
    antesDe,
    edicao = EDICAO_CALOR_PADRAO,
    bairro,
  }: { base?: TipoBase; antesDe?: string; edicao?: Edicao; bairro?: string } = {},
) {
  m.addSource(FONTE_CALOR, {
    type: "vector",
    tiles: [urlTilesCalor(edicao, bairro)],
    minzoom: 0,
    maxzoom: ZOOM_MAXIMO_TILES,
  });
  m.addLayer(
    {
      id: "arvores-calor",
      type: "heatmap",
      source: FONTE_CALOR,
      "source-layer": CAMADA_TILE_CALOR,
      maxzoom: ZOOM_CALOR_SOME[1],
      paint: pinturaCalor(base) as never,
    },
    antesDe,
  );
}

/** Troca a edição (ou o bairro) do calor já adicionado. */
export function trocarFonteCalor(m: MapaMapLibre, edicao: Edicao, bairro?: string) {
  (m.getSource(FONTE_CALOR) as VectorTileSource | undefined)?.setTiles([
    urlTilesCalor(edicao, bairro),
  ]);
}

/**
 * Árvores individuais: só a partir do zoom em que o servidor as entrega uma a uma (abaixo dele,
 * uma célula com uma só árvore viraria um ponto solto no meio do calor).
 */
export const ZOOM_MINIMO_PONTOS = ZOOM_INDIVIDUAL_ARVORES;
