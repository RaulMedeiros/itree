import { RAMPA_CALOR, ZOOM_INDIVIDUAL_ARVORES } from "./calor";

/** Legenda do mapa de calor das árvores: rampa de menos a mais árvores por área. */
const paradas = RAMPA_CALOR.ruas.filter(([p]) => p > 0);
export const GRADIENTE_CALOR = `linear-gradient(to right, ${paradas
  .map(([p, cor]) => `${cor} ${Math.round(p * 100)}%`)
  .join(", ")})`;

/** Amostra pequena da rampa, para legendas compactas. */
export function AmostraCalor() {
  return (
    <span
      aria-hidden
      className="inline-block h-2.5 w-8 shrink-0 rounded-sm ring-1 ring-black/10"
      style={{ background: GRADIENTE_CALOR }}
    />
  );
}

export function LegendaCalor({ className = "mt-1.5" }: { className?: string }) {
  return (
    <div className={className} data-testid="legenda-calor">
      <p className="mb-1">Densidade de árvores (zoom afastado)</p>
      <div
        aria-hidden
        className="h-2.5 w-full rounded-sm ring-1 ring-black/10"
        style={{ background: GRADIENTE_CALOR }}
      />
      <div className="mt-0.5 flex justify-between text-texto-suave">
        <span>Menos</span>
        <span>Mais árvores por área</span>
      </div>
      <p className="mt-1 text-texto-suave">
        Aproxime até o nível de rua (zoom {ZOOM_INDIVIDUAL_ARVORES}) para ver cada árvore com a cor
        da condição.
      </p>
    </div>
  );
}
