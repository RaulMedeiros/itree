import { useMudancasListar, type LinhaMudanca } from "@itree/api-client";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { FileSpreadsheet } from "lucide-react";

import { SeletorPeriodo } from "../../componentes/SeletorPeriodo";
import { SeletorContagem } from "../../componentes/contagem";
import { contagemDaUrl, paramContagem } from "../../componentes/contagemUrl";
import { Botao } from "../../ui/botao";
import { Carregando, Erro, Vazio } from "../../ui/estados";
import { CabecalhoPagina } from "../../ui/pagina";
import { Recolhivel } from "../../ui/recolhivel";
import { Linha, Tabela, Td, Th } from "../../ui/tabela";
import { formatarData, formatarDataHora } from "../../util/formatos";
import { gerarCsv } from "../analises/linhas";
import { GraficoMensal } from "../visao-geral/graficos";
import { mesEmAndamento } from "../visao-geral/mes";
import { GraficoDivergente } from "./GraficoDivergente";
import { COLUNAS_MUDANCAS, maiorMovimento, textoSaldo } from "./linhas";

export interface BuscaMudancas {
  inicio?: string;
  fim?: string;
  contagem?: "confirmadas";
}

const inteiro = (n: number) => n.toLocaleString("pt-BR");

function Cartao({
  titulo,
  valor,
  detalhe,
  tom,
}: {
  titulo: string;
  valor: string;
  detalhe: string;
  tom?: "ganho" | "perda";
}) {
  return (
    <section
      aria-label={titulo}
      className="evitar-quebra rounded-xl border border-borda bg-superficie p-4"
    >
      <h2 className="text-sm font-medium text-texto-suave">{titulo}</h2>
      <p
        className={`mt-1 text-3xl font-semibold tabular-nums ${tom === "ganho" ? "text-info" : tom === "perda" ? "text-atencao" : ""}`}
      >
        {valor}
      </p>
      <p className="mt-1 text-xs text-texto-suave">{detalhe}</p>
    </section>
  );
}

function NomeDoBairro({ linha }: { linha: LinhaMudanca }) {
  if (!linha.territorio_id) return <>{linha.nome}</>;
  return (
    <Link
      to="/bairros/$id"
      params={{ id: linha.territorio_id }}
      className="text-marca-escura hover:underline"
    >
      {linha.nome}
    </Link>
  );
}

/**
 * Mudanças: ganhos e perdas de árvores por bairro e na cidade, num período. O saldo depende da
 * cobertura do inventário e das passagens da detecção, e a tela diz isso junto do número.
 */
export function MudancasPagina() {
  const filtros = useSearch({ from: "/autenticado/mudancas" });
  const navegar = useNavigate({ from: "/mudancas" });
  const contagem = contagemDaUrl(filtros.contagem);
  const consulta = useMudancasListar({
    inicio: filtros.inicio,
    fim: filtros.fim,
    ...paramContagem(filtros.contagem),
  });
  const filtrar = (parcial: Partial<BuscaMudancas>) =>
    void navegar({ search: (s: BuscaMudancas) => ({ ...s, ...parcial }) });
  const dados = consulta.data?.data;

  const baixarCsv = () => {
    if (!dados) return;
    const csv = gerarCsv(
      COLUNAS_MUDANCAS,
      [...dados.bairros, dados.cidade] as unknown as Record<string, unknown>[],
      {
        titulo: `Mudanças de ${formatarData(dados.periodo.inicio)} a ${formatarData(dados.periodo.fim)} (${contagem === "confirmadas" ? "só árvores confirmadas" : "todas as árvores"})`,
        fonte: dados.fonte,
        calculadoEm: formatarDataHora(dados.calculado_em) ?? "",
        ressalvas: dados.ressalvas,
      },
    );
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `itree-mudancas-${dados.periodo.inicio}-${dados.periodo.fim}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="mx-auto max-w-6xl">
      <CabecalhoPagina
        titulo="Mudanças"
        descricao="O que entrou e o que saiu do inventário de árvores num período, por bairro e na cidade."
      />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <SeletorPeriodo
          inicio={filtros.inicio ?? String(dados?.periodo.inicio ?? "")}
          fim={filtros.fim ?? String(dados?.periodo.fim ?? "")}
          aoMudar={filtrar}
        />
        <SeletorContagem
          valor={contagem}
          aoMudar={(c) => filtrar({ contagem: c === "todas" ? undefined : c })}
        />
      </div>

      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <Erro erro={consulta.error} aoTentarNovamente={() => void consulta.refetch()} />
      ) : (
        <>
          <p className="mb-3 text-xs text-texto-suave">
            Período: {formatarData(dados!.periodo.inicio)} a {formatarData(dados!.periodo.fim)} ·{" "}
            {contagem === "confirmadas"
              ? "só as árvores confirmadas"
              : "todas as árvores, inclusive as detectadas e ainda sem revisão"}{" "}
            · calculado em {formatarDataHora(dados!.calculado_em)}
          </p>
          <div className="mb-4 grid gap-4 sm:grid-cols-3">
            <Cartao
              titulo="Ganhos"
              tom="ganho"
              valor={inteiro(dados!.cidade.ganhos)}
              detalhe={`${inteiro(dados!.cidade.plantadas)} plantadas · ${inteiro(dados!.cidade.novas_cadastro)} novas no cadastro e importação · ${inteiro(dados!.cidade.novas_deteccao)} novas por detecção automática`}
            />
            <Cartao
              titulo="Perdas"
              tom="perda"
              valor={inteiro(dados!.cidade.perdas)}
              detalhe={`${inteiro(dados!.cidade.removidas)} removidas · ${inteiro(dados!.cidade.mortas)} aparentemente mortas · confirmadas no histórico`}
            />
            <Cartao
              titulo="Saldo"
              valor={textoSaldo(dados!.cidade.saldo)}
              detalhe="Ganhos menos perdas confirmadas. Depende da cobertura do inventário e das passagens da detecção."
            />
          </div>
          <div className="mb-4 grid gap-4 sm:grid-cols-3">
            <Cartao
              titulo="Possíveis remoções (a revisar)"
              valor={inteiro(dados!.cidade.possiveis_remocoes)}
              detalhe="Apontadas pela detecção automática e ainda sem decisão. Não entram nas perdas nem no saldo."
            />
            <Cartao
              titulo="Pontos de plantio possível"
              valor={inteiro(dados!.cidade.pontos_berco_vazio + dados!.cidade.pontos_toco)}
              detalhe={`${inteiro(dados!.cidade.pontos_berco_vazio)} berços vazios · ${inteiro(dados!.cidade.pontos_toco)} tocos, vistos no período. Não são árvores.`}
            />
            <Cartao
              titulo="Mudas plantadas (URBFOR)"
              valor={inteiro(dados!.cidade.mudas_urbfor)}
              detalhe="Só as fichas com bairro identificado. Muitas são mudas pequenas e não entram no saldo."
            />
          </div>

          <ul
            aria-label="Ressalvas"
            className="mb-4 list-disc rounded-md border border-atencao/40 bg-atencao-clara px-6 py-2 text-sm"
          >
            {dados!.ressalvas.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>

          {dados!.bairros.length === 0 ? (
            <Vazio titulo="Sem mudanças no período">
              Nenhuma árvore foi plantada, cadastrada ou perdida neste período, no seu escopo.
            </Vazio>
          ) : (
            <>
              <div className="mb-4 grid gap-4 lg:grid-cols-2">
                <section className="rounded-xl border border-borda bg-superficie p-4">
                  <h2 className="mb-3 font-semibold">Bairros com mais movimento</h2>
                  <GraficoDivergente
                    itens={maiorMovimento(dados!.bairros).map((b) => ({
                      id: b.territorio_id,
                      rotulo: b.nome,
                      ganhos: b.ganhos,
                      perdas: b.perdas,
                    }))}
                  />
                  <p className="mt-3 text-xs text-texto-suave">
                    Os 20 bairros com maior movimento (ganhos mais perdas). Clique num bairro para
                    abrir a ficha.
                  </p>
                </section>
                <section className="rounded-xl border border-borda bg-superficie p-4">
                  <h2 className="mb-3 font-semibold">Mês a mês na cidade</h2>
                  <GraficoMensal
                    meses={dados!.serie_mensal.meses}
                    series={dados!.serie_mensal.series}
                    parcial={mesEmAndamento(dados!.serie_mensal.meses, dados!.calculado_em)}
                  />
                  <p className="mt-3 text-xs text-texto-suave">
                    Perdas pela data em que o histórico registra a remoção ou a morte; ganhos pela
                    data de plantio e, nas novas no cadastro, pela data do cadastro.
                  </p>
                </section>
              </div>

              <section className="mb-4 rounded-xl border border-borda bg-superficie p-4">
                <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                  <h2 className="font-semibold">Todos os bairros com movimento</h2>
                  <Botao variante="secundario" onClick={baixarCsv}>
                    <FileSpreadsheet /> Baixar CSV
                  </Botao>
                </div>
                <div className="overflow-x-auto">
                  <Tabela>
                    <thead>
                      <tr>
                        {COLUNAS_MUDANCAS.map((c) => (
                          <Th
                            key={c.chave}
                            className={c.chave === "nome" ? undefined : "text-right"}
                          >
                            {c.rotulo}
                          </Th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {dados!.bairros.map((b) => (
                        <Linha key={b.territorio_id ?? b.nome}>
                          <Td>
                            <NomeDoBairro linha={b} />
                          </Td>
                          {COLUNAS_MUDANCAS.slice(1).map((c) => (
                            <Td key={c.chave} className="text-right tabular-nums">
                              {c.chave === "saldo"
                                ? textoSaldo(b.saldo)
                                : inteiro(Number(b[c.chave]))}
                            </Td>
                          ))}
                        </Linha>
                      ))}
                    </tbody>
                    <tfoot>
                      <tr>
                        <Td className="font-semibold">Total</Td>
                        {COLUNAS_MUDANCAS.slice(1).map((c) => (
                          <Td key={c.chave} className="text-right font-semibold tabular-nums">
                            {c.chave === "saldo"
                              ? textoSaldo(dados!.cidade.saldo)
                              : inteiro(Number(dados!.cidade[c.chave]))}
                          </Td>
                        ))}
                      </tr>
                    </tfoot>
                  </Tabela>
                </div>
              </section>
            </>
          )}

          <Recolhivel titulo="Como é calculado" className="mb-4 text-sm text-texto-suave">
            <p>{dados!.definicao}</p>
            <p className="mt-1">Fonte: {dados!.fonte}.</p>
          </Recolhivel>
        </>
      )}
    </div>
  );
}
