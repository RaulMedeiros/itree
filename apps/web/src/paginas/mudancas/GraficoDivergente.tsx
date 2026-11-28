import { Link } from "@tanstack/react-router";

import { CORES_SERIES } from "../visao-geral/cores";
import { textoSaldo } from "./linhas";

export interface ItemDivergente {
  id: string | null;
  rotulo: string;
  ganhos: number;
  perdas: number;
}

/** Largura máxima da barra na sua metade: o resto fica para o número ao lado. */
const ESCALA = 78;
const inteiro = (n: number) => n.toLocaleString("pt-BR");

/**
 * Barras divergentes por bairro: as perdas saem para a esquerda e os ganhos para a direita de uma
 * linha central, na mesma escala (cores do gráfico mensal: azul para ganhos, laranja para perdas,
 * que se distinguem também por daltonismo). Cada linha é um link para a ficha do bairro e traz os
 * números em texto; a tabela logo abaixo na tela repete tudo.
 */
export function GraficoDivergente({ itens }: { itens: ItemDivergente[] }) {
  const maximo = Math.max(1, ...itens.flatMap((i) => [i.ganhos, i.perdas]));
  return (
    <div>
      <ul
        className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-texto-suave"
        aria-label="Legenda"
      >
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-4 rounded-sm"
            style={{ background: CORES_SERIES[1] }}
          />
          Perdas (à esquerda)
        </li>
        <li className="flex items-center gap-1.5">
          <span
            aria-hidden
            className="inline-block h-2.5 w-4 rounded-sm"
            style={{ background: CORES_SERIES[0] }}
          />
          Ganhos (à direita)
        </li>
      </ul>
      <ul
        aria-label="Ganhos e perdas por bairro"
        className="flex flex-col gap-1"
        data-testid="grafico-divergente"
      >
        {itens.map((i) => {
          const descricao = `${i.rotulo}: ${inteiro(i.ganhos)} ganhos, ${inteiro(i.perdas)} perdas, saldo ${textoSaldo(i.ganhos - i.perdas)}`;
          const linha = (
            <>
              <span className="truncate text-sm" title={i.rotulo}>
                {i.rotulo}
              </span>
              <span className="grid grid-cols-2 items-center" aria-hidden>
                <span className="flex items-center justify-end gap-1 border-r border-texto-suave/50 pr-1">
                  {i.perdas > 0 && (
                    <span className="text-xs text-texto-suave tabular-nums">
                      {inteiro(i.perdas)}
                    </span>
                  )}
                  <span
                    className="h-4 rounded-l-sm"
                    style={{
                      width: `${(i.perdas / maximo) * ESCALA}%`,
                      background: CORES_SERIES[1],
                    }}
                  />
                </span>
                <span className="flex items-center gap-1 pl-0">
                  <span
                    className="h-4 rounded-r-sm"
                    style={{
                      width: `${(i.ganhos / maximo) * ESCALA}%`,
                      background: CORES_SERIES[0],
                    }}
                  />
                  {i.ganhos > 0 && (
                    <span className="text-xs text-texto-suave tabular-nums">
                      {inteiro(i.ganhos)}
                    </span>
                  )}
                </span>
              </span>
            </>
          );
          const classe =
            "grid grid-cols-[minmax(0,8rem)_1fr] items-center gap-2 rounded px-1 py-0.5 sm:grid-cols-[minmax(0,11rem)_1fr]";
          return (
            <li key={i.id ?? i.rotulo}>
              {i.id ? (
                <Link
                  to="/bairros/$id"
                  params={{ id: i.id }}
                  aria-label={descricao}
                  className={`${classe} hover:bg-fundo focus-visible:outline-2`}
                >
                  {linha}
                </Link>
              ) : (
                <div className={classe} role="group" aria-label={descricao}>
                  {linha}
                </div>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
