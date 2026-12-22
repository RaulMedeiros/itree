import { DENSIDADE_MAXIMA, RAMPA_CALOR, ZOOM_INDIVIDUAL_ARVORES } from "./calor";
import { EDICOES, type Edicao } from "./levantamentos";

/** Legenda do mapa de calor: de onde vêm os pontos, a edição e a rampa de densidade. */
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

interface Props {
  edicao: Edicao;
  aoMudarEdicao: (edicao: Edicao) => void;
  /** `false` quando a edição não foi importada; `undefined` enquanto não se sabe. */
  importada?: boolean;
}

const titulo = (edicao: Edicao) =>
  `Densidade das árvores mapeadas pela prefeitura (SEFIN, ${edicao})`;

const indisponivel = (edicao: Edicao) =>
  `Mapa de calor indisponível: o levantamento de ${edicao} ainda não foi importado.`;

function SeletorEdicao({ edicao, aoMudarEdicao }: Props) {
  return (
    <span
      role="group"
      aria-label="Edição do mapa de calor"
      className="inline-flex overflow-hidden rounded-md border border-borda"
    >
      {EDICOES.map((e) => (
        <button
          key={e}
          type="button"
          aria-pressed={edicao === e}
          onClick={() => aoMudarEdicao(e)}
          className={
            edicao === e
              ? "bg-marca-clara px-2 py-0.5 font-semibold text-texto"
              : "px-2 py-0.5 text-texto-suave hover:bg-fundo"
          }
        >
          {e}
        </button>
      ))}
    </span>
  );
}

export function LegendaCalor({ className = "mt-1.5", ...props }: Props & { className?: string }) {
  const { edicao, importada } = props;
  return (
    <div className={className} data-testid="legenda-calor">
      <p className="mb-1">{titulo(edicao)}</p>
      <SeletorEdicao {...props} />
      {importada === false ? (
        <p role="status" className="mt-1 text-atencao">
          {indisponivel(edicao)}
        </p>
      ) : (
        <>
          <div
            aria-hidden
            className="mt-1.5 h-2.5 w-full rounded-sm ring-1 ring-black/10"
            style={{ background: GRADIENTE_CALOR }}
          />
          <div className="mt-0.5 flex justify-between gap-2 text-texto-suave">
            <span>Menos</span>
            <span>{DENSIDADE_MAXIMA} ou mais árvores por hectare</span>
          </div>
        </>
      )}
      <p className="mt-1 text-texto-suave">
        Zoom afastado. Não segue os filtros das árvores nem a linha do tempo. A partir do zoom{" "}
        {ZOOM_INDIVIDUAL_ARVORES} aparecem as árvores do inventário, com a cor da condição.
      </p>
    </div>
  );
}

/** Versão de uma linha, para as legendas no pé dos mapas menores. */
export function LegendaCalorCompacta(props: Props) {
  return (
    <div className="flex flex-wrap items-center gap-1.5" data-testid="legenda-calor">
      {props.importada === false ? (
        <span role="status">{indisponivel(props.edicao)}</span>
      ) : (
        <>
          <AmostraCalor />
          <span>{titulo(props.edicao)}</span>
        </>
      )}
      <SeletorEdicao {...props} />
    </div>
  );
}
