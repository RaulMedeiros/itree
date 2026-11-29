import {
  ErroApi,
  baixarArquivo,
  useRelatoriosAnalise,
  useRelatoriosCatalogo,
} from "@itree/api-client";
import { Link, useNavigate, useSearch } from "@tanstack/react-router";
import { Download, FileSpreadsheet, FileText } from "lucide-react";
import { useState } from "react";

import { usePermissao } from "../../acesso/ContextoUsuario";
import { Botao } from "../../ui/botao";
import { MenuAgrupado } from "../../ui/menu";
import { SeletorPeriodo } from "../../componentes/SeletorPeriodo";
import { SeletorContagem } from "../../componentes/contagem";
import { contagemDaUrl, paramContagem } from "../../componentes/contagemUrl";
import { rotuloContagem } from "@itree/domain";
import { Selecao } from "../../ui/campos";
import { Carregando, Erro, Vazio } from "../../ui/estados";
import { CabecalhoPagina } from "../../ui/pagina";
import { Recolhivel } from "../../ui/recolhivel";
import { Linha, Tabela, Td, Th } from "../../ui/tabela";
import { formatarData, formatarDataHora } from "../../util/formatos";
import { GraficoMensal, type Serie } from "../visao-geral/graficos";
import { mesEmAndamento } from "../visao-geral/mes";
import { Dispersao, type DadosDispersao } from "./Dispersao";
import {
  ROTULOS_ORDEM,
  ROTULO_SEM_VALOR,
  ROTULO_VALOR,
  gerarCsv,
  ordenarLinhas,
  separarZeros,
  type CriterioOrdem,
} from "./linhas";
import { Selo } from "../../ui/selo";
import { decodificarArea } from "../../mapa/areaUrl";
import { PacotePesquisa } from "./PacotePesquisa";

export interface BuscaAnalises {
  analise?: string;
  inicio?: string;
  fim?: string;
  /** Quais árvores entram na contagem: todas (padrão) ou só as confirmadas. */
  contagem?: "confirmadas";
  /** Área desenhada no mapa (codificada como na URL do mapa), para o pacote para pesquisa. */
  area?: string;
}

interface SerieMensal {
  meses: string[];
  series: Serie[];
  /** Meses (AAAA-MM) que a fonte não publicou. */
  sem_dado?: string[];
  /** Um gráfico por grupo (a paleta validada tem duas cores, no máximo duas séries por gráfico). */
  grupos?: { titulo: string; series: string[] }[];
}

interface LinhaAnalise {
  rotulo: string;
  valor: number;
  /** Só nas análises por bairro: o bairro da linha (nulo em "Sem bairro identificado"). */
  territorio_id?: string | null;
  base?: number;
  numerador?: number;
  /** Composição do valor (por exemplo, poda, supressão e recolhimento), em texto. */
  detalhe?: string;
  /** Análises que contam árvores: as duas contagens, além do `valor` da contagem escolhida. */
  total?: number;
  confirmadas?: number;
}

/** Nas análises por bairro, o nome do bairro abre a ficha dele. */
function RotuloDaLinha({ linha }: { linha: LinhaAnalise }) {
  if (!linha.territorio_id) return <>{linha.rotulo}</>;
  return (
    <Link
      to="/bairros/$id"
      params={{ id: linha.territorio_id }}
      className="text-marca-escura hover:underline"
    >
      {linha.rotulo}
    </Link>
  );
}

function TabelaDaAnalise({
  linhas,
  tituloItem,
  tituloValor,
  maximo,
  percentual,
  baseRotulo,
  total,
}: {
  linhas: LinhaAnalise[];
  tituloItem: string;
  tituloValor: string;
  maximo: number;
  percentual: boolean;
  baseRotulo: string;
  total: number | null | undefined;
}) {
  return (
    <Tabela>
      <thead>
        <tr>
          <Th>{tituloItem}</Th>
          <Th className="w-1/2">{tituloValor}</Th>
        </tr>
      </thead>
      <tbody>
        {linhas.map((l) => (
          <Linha key={l.rotulo}>
            <Td>
              <RotuloDaLinha linha={l} />
            </Td>
            <Td>
              <div className="flex items-center gap-2">
                <div className="h-2 flex-1 rounded bg-neutro-clara" aria-hidden>
                  <div
                    className="h-2 rounded bg-marca"
                    style={{ width: `${(l.valor / maximo) * 100}%` }}
                  />
                </div>
                <span className="w-20 text-right font-medium tabular-nums">
                  {l.valor.toLocaleString("pt-BR")}
                  {percentual ? "%" : ""}
                </span>
              </div>
              {l.detalhe && <p className="text-xs text-texto-suave">{l.detalhe}</p>}
              {l.total !== undefined && l.confirmadas !== undefined && (
                <p className="text-xs text-texto-suave">{rotuloContagem(l.total, l.confirmadas)}</p>
              )}
              {l.base !== undefined && (
                <p className="text-xs text-texto-suave">
                  {l.numerador !== undefined
                    ? `${l.numerador.toLocaleString("pt-BR")} de ${l.base.toLocaleString("pt-BR")} ${baseRotulo}`
                    : `base: ${l.base} ${baseRotulo}`}
                </p>
              )}
            </Td>
          </Linha>
        ))}
      </tbody>
      {total != null && (
        <tfoot>
          <tr>
            <Td className="font-semibold">Total</Td>
            <Td className="text-right font-semibold tabular-nums">
              {total.toLocaleString("pt-BR")}
            </Td>
          </tr>
        </tfoot>
      )}
    </Tabela>
  );
}

export function AnalisesPagina() {
  const filtros = useSearch({ from: "/autenticado/analises" });
  const navegar = useNavigate({ from: "/analises" });
  const catalogo = useRelatoriosCatalogo();
  const analises = (catalogo.data?.data.analises ?? []) as {
    id: string;
    titulo: string;
    definicao: string;
  }[];
  const selecionada = filtros.analise ?? analises[0]?.id;
  const consulta = useRelatoriosAnalise(
    {
      analise: selecionada ?? "",
      inicio: filtros.inicio,
      fim: filtros.fim,
      ...paramContagem(filtros.contagem),
    },
    { query: { enabled: !!selecionada } },
  );
  const podeExportar = usePermissao("relatorios.exportar");
  const [baixando, setBaixando] = useState<string | null>(null);
  const [erro, setErro] = useState<string | null>(null);
  const [ordem, setOrdem] = useState<CriterioOrdem>("maior");
  const filtrar = (parcial: Partial<BuscaAnalises>) =>
    void navegar({ search: (s: BuscaAnalises) => ({ ...s, ...parcial }) });

  const baixar = async (
    rotulo: string,
    caminho: string,
    parametros: Record<string, string | undefined>,
  ) => {
    setBaixando(rotulo);
    setErro(null);
    try {
      await baixarArquivo(caminho, parametros);
    } catch (e) {
      setErro(e instanceof ErroApi ? e.message : "Falha ao gerar o arquivo.");
    } finally {
      setBaixando(null);
    }
  };

  const dados = consulta.data?.data;
  const linhas = (dados?.linhas ?? []) as unknown as LinhaAnalise[];
  const percentual = dados?.unidade === "%";
  const baseRotulo = dados?.base_rotulo || "concluídas";
  const maximo = percentual ? 100 : Math.max(1, ...linhas.map((l) => l.valor));
  const evolucao = (dados?.serie_mensal ?? null) as SerieMensal | null;
  const ordenavel = dados?.ordenavel ?? false;
  const linhasOrdenadas = ordenavel ? ordenarLinhas(linhas, ordem) : linhas;
  const { principais, zeros } = separarZeros(
    linhasOrdenadas,
    dados?.por_bairro ?? false,
    percentual,
  );
  const colunasCsv = (dados?.colunas_csv ?? []) as unknown as { chave: string; rotulo: string }[];
  const dispersao = (dados?.dispersao ?? null) as unknown as DadosDispersao | null;
  const baixarCsv = () => {
    if (!dados) return;
    const csv = gerarCsv(colunasCsv, linhasOrdenadas as unknown as Record<string, unknown>[], {
      titulo: dados.titulo,
      fonte: dados.fonte,
      calculadoEm: formatarDataHora(dados.calculado_em) ?? "",
      ressalvas: dados.ressalvas ?? [],
    });
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const a = document.createElement("a");
    a.href = url;
    a.download = `itree-${dados.id}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="mx-auto max-w-6xl">
      <CabecalhoPagina
        titulo="Análises e relatórios"
        descricao="Indicadores calculados sobre o seu escopo, com definição e fonte, e exportações com metadados."
      />

      {podeExportar && (
        <section className="mb-6 rounded-lg border border-borda bg-superficie p-4">
          <h2 className="mb-1 font-semibold">Exportações</h2>
          <p className="mb-3 text-sm text-texto-suave">
            Cada arquivo inclui data de geração, usuário, filtros, fontes e sistema de referência.
            Toda exportação fica registrada na auditoria.
          </p>
          <div className="flex flex-wrap gap-2">
            <MenuAgrupado
              rotulo="Exportar dados"
              icone={<Download />}
              desabilitado={baixando !== null}
              grupos={(
                [
                  ["arvores", "Inventário"],
                  ["ocorrencias", "Ocorrências"],
                  ["alertas", "Alertas ambientais"],
                ] as const
              ).map(([conjunto, nome]) => ({
                titulo: nome,
                itens: (
                  [
                    ["csv", "CSV"],
                    ["xlsx", "XLSX"],
                    ["geojson", "GeoJSON"],
                  ] as const
                ).map(([formato, rotulo]) => ({
                  rotulo: `${nome} (${rotulo})`,
                  aoEscolher: () =>
                    void baixar(`${conjunto}-${formato}`, "/api/v1/relatorios/exportar", {
                      conjunto,
                      formato,
                    }),
                })),
              }))}
            />
            <Botao
              variante="secundario"
              disabled={baixando !== null}
              onClick={() =>
                void baixar("pdf", "/api/v1/relatorios/painel.pdf", {
                  inicio: filtros.inicio,
                  fim: filtros.fim,
                })
              }
            >
              <FileText /> Relatório de indicadores (PDF)
            </Botao>
          </div>
          {baixando && (
            <p role="status" className="mt-2 text-sm text-texto-suave">
              Gerando arquivo…
            </p>
          )}
          {erro && (
            <p role="alert" className="mt-2 text-sm text-perigo">
              {erro}
            </p>
          )}
        </section>
      )}

      {podeExportar && (
        <PacotePesquisa
          area={decodificarArea(filtros.area)}
          contagemInicial={contagemDaUrl(filtros.contagem)}
        />
      )}

      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Selecao
          aria-label="Análise"
          value={selecionada ?? ""}
          onChange={(e) => filtrar({ analise: e.target.value })}
          className="max-w-96"
        >
          {analises.map((a) => (
            <option key={a.id} value={a.id}>
              {a.titulo}
            </option>
          ))}
        </Selecao>
        <SeletorPeriodo
          inicio={filtros.inicio ?? String(dados?.periodo.inicio ?? "")}
          fim={filtros.fim ?? String(dados?.periodo.fim ?? "")}
          aoMudar={filtrar}
        />
        {dados?.contagem && (
          <SeletorContagem
            valor={contagemDaUrl(filtros.contagem)}
            aoMudar={(c) => filtrar({ contagem: c === "todas" ? undefined : c })}
          />
        )}
      </div>
      {consulta.isPending ? (
        <Carregando />
      ) : consulta.isError ? (
        <Erro erro={consulta.error} />
      ) : (
        <section className="rounded-lg border border-borda bg-superficie p-4">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="font-semibold">{dados!.titulo}</h2>
            {dados!.provisorio && (
              <Selo
                tom="atencao"
                title="Inventário parcial: conta só as árvores cadastradas (método: regra 3-30-300)"
              >
                Provisório
              </Selo>
            )}
          </div>
          <p className="text-sm text-texto-suave">{dados!.definicao}</p>
          {(dados!.ressalvas ?? []).length > 0 && (
            <ul
              aria-label="Ressalvas"
              className="my-2 list-disc rounded-md border border-atencao/40 bg-atencao-clara px-6 py-2 text-sm"
            >
              {dados!.ressalvas.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          )}
          <p className="mb-4 text-xs text-texto-suave">
            Período: {formatarData(String(dados!.periodo.inicio))} a{" "}
            {formatarData(String(dados!.periodo.fim))} · calculado em{" "}
            {formatarDataHora(dados!.calculado_em)} · fonte: {dados!.fonte}
          </p>
          {linhas.length === 0 ? (
            <Vazio titulo="Sem dados para o período" />
          ) : (
            <div className={evolucao ? "grid gap-6 lg:grid-cols-2" : undefined}>
              <div>
                {dispersao && <Dispersao dados={dispersao} />}
                {(ordenavel || colunasCsv.length > 0) && (
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    {ordenavel && (
                      <Selecao
                        aria-label="Ordenar a tabela"
                        value={ordem}
                        onChange={(e) => setOrdem(e.target.value as CriterioOrdem)}
                        className="max-w-64"
                      >
                        {(Object.keys(ROTULOS_ORDEM) as CriterioOrdem[]).map((c) => (
                          <option key={c} value={c}>
                            {ROTULOS_ORDEM[c]}
                          </option>
                        ))}
                      </Selecao>
                    )}
                    {colunasCsv.length > 0 && (
                      <Botao variante="secundario" onClick={baixarCsv}>
                        <FileSpreadsheet /> Baixar CSV
                      </Botao>
                    )}
                  </div>
                )}
                <TabelaDaAnalise
                  linhas={principais}
                  tituloItem={dados!.por_bairro ? "Bairro" : "Item"}
                  tituloValor={ROTULO_VALOR[dados!.id] ?? "Valor"}
                  maximo={maximo}
                  percentual={percentual}
                  baseRotulo={baseRotulo}
                  total={dados!.total}
                />
                {zeros.length > 0 && (
                  <Recolhivel
                    titulo={`${ROTULO_SEM_VALOR[dados!.id] ?? "Sem registros"} (${zeros.length})`}
                    className="text-sm"
                  >
                    <ul className="flex flex-wrap gap-x-4 gap-y-1 text-texto-suave">
                      {zeros.map((l) => (
                        <li key={l.rotulo}>
                          <RotuloDaLinha linha={l} />
                        </li>
                      ))}
                    </ul>
                  </Recolhivel>
                )}
              </div>
              {evolucao && (
                <div>
                  {(evolucao.grupos ?? [{ titulo: "Evolução mensal", series: [] }]).map((g) => (
                    <div key={g.titulo} className="mb-4">
                      <h3 className="mb-2 text-sm font-semibold">{g.titulo}</h3>
                      <GraficoMensal
                        meses={evolucao.meses}
                        series={
                          g.series.length
                            ? evolucao.series.filter((s) => g.series.includes(s.id))
                            : evolucao.series
                        }
                        semDado={evolucao.sem_dado}
                        parcial={mesEmAndamento(evolucao.meses, dados!.calculado_em)}
                      />
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
