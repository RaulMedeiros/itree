import type { ResumoMudancas } from "@itree/api-client";
import { Link } from "@tanstack/react-router";

import { usePermissao } from "../../acesso/ContextoUsuario";
import type { Contagem } from "@itree/domain";
import { formatarData } from "../../util/formatos";
import { textoSaldo } from "../mudancas/linhas";

const inteiro = (n: number) => n.toLocaleString("pt-BR");

/**
 * "Mudanças nos últimos 12 meses": ganhos, perdas e saldo de árvores do bairro, com a ressalva
 * do saldo, ligando para a tela Mudanças (para quem pode vê-la).
 */
export function CartaoMudancas({
  resumo,
  contagem,
}: {
  resumo: ResumoMudancas;
  contagem: Contagem;
}) {
  const podeVerTela = usePermissao("relatorios.ler");
  return (
    <section
      aria-label="Mudanças nos últimos 12 meses"
      className="evitar-quebra rounded-xl border border-borda bg-superficie p-4"
    >
      <h2 className="font-semibold">Mudanças nos últimos 12 meses</h2>
      <p className="text-xs text-texto-suave">
        {formatarData(resumo.periodo.inicio)} a {formatarData(resumo.periodo.fim)}
      </p>
      <dl className="mt-3 grid grid-cols-3 gap-3">
        <div>
          <dt className="text-xs font-medium text-texto-suave">Ganhos</dt>
          <dd className="text-2xl font-semibold text-info tabular-nums">
            {inteiro(resumo.ganhos)}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-texto-suave">Perdas</dt>
          <dd className="text-2xl font-semibold text-atencao tabular-nums">
            {inteiro(resumo.perdas)}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-texto-suave">Saldo</dt>
          <dd className="text-2xl font-semibold tabular-nums">{textoSaldo(resumo.saldo)}</dd>
        </div>
      </dl>
      <p className="mt-2 text-sm text-texto-suave">
        {inteiro(resumo.plantadas)} plantadas · {inteiro(resumo.novas_cadastro)} novas no cadastro ·{" "}
        {inteiro(resumo.novas_deteccao)} por detecção · {inteiro(resumo.removidas)} removidas ·{" "}
        {inteiro(resumo.mortas)} mortas
        {resumo.possiveis_remocoes > 0 &&
          ` · ${inteiro(resumo.possiveis_remocoes)} possível(is) remoção(ões) a revisar (fora do saldo)`}
      </p>
      <ul className="mt-2 list-disc pl-5 text-xs text-texto-suave">
        {resumo.ressalvas.map((r) => (
          <li key={r}>{r}</li>
        ))}
      </ul>
      {podeVerTela && (
        <Link
          to="/mudancas"
          search={{
            inicio: resumo.periodo.inicio,
            fim: resumo.periodo.fim,
            contagem: contagem === "confirmadas" ? "confirmadas" : undefined,
          }}
          className="mt-3 inline-block text-sm text-marca-escura hover:underline print:hidden"
        >
          Ver as mudanças de todos os bairros
        </Link>
      )}
    </section>
  );
}
