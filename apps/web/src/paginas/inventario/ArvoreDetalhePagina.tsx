import {
  ErroApi,
  MetodoMedidaEnum,
  OrigemValorEnum,
  TipoMedidaEnum,
  getArvoresHistoricoQueryKey,
  getArvoresObterQueryKey,
  useArvoresAtualizar,
  useArvoresConfirmar,
  useArvoresExcluir,
  useArvoresHistorico,
  useArvoresMedidasCriar,
  useArvoresObter,
  useEspeciesListar,
  useInferenciasDecidir,
  useInferenciasListar,
  useInspecoesListar,
  useOcorrenciasListar,
  type Arvore,
  type Medida,
} from "@itree/api-client";
import {
  ROTULOS_CONDICAO,
  ROTULOS_DECISAO_IA,
  ROTULOS_ESTADO_ESPECIE,
  ROTULOS_METODO_MEDIDA,
  ROTULOS_ORIGEM_REGISTRO,
  ROTULOS_ORIGEM_VALOR,
  ROTULOS_SITUACAO_ARVORE,
  ROTULOS_TIPO_AREA_VERDE,
  ROTULOS_TIPO_MEDIDA,
  UNIDADES_MEDIDA,
} from "@itree/domain";
import { useQueryClient } from "@tanstack/react-query";
import { Link, useParams } from "@tanstack/react-router";
import {
  ArrowLeft,
  CircleCheck,
  ClipboardList,
  Map as IconeMapa,
  Pencil,
  Ruler,
  Trash2,
  TriangleAlert,
} from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";

import { usePermissao } from "../../acesso/ContextoUsuario";
import { Evidencias } from "../../componentes/Evidencias";
import { SecaoDeteccao } from "../../componentes/ObservacoesDeteccao";
import { SelosDeteccao } from "../../componentes/selosDeteccao";
import { GaleriaArvore } from "../../componentes/GaleriaArvore";
import { LinhaDoTempoVisual } from "../../componentes/LinhaDoTempoVisual";
import { CartaoEspecie } from "../../componentes/especies";
import { FotoPrincipalArvore } from "../../componentes/FotoPrincipalArvore";
import type { IdTermo } from "../../ajuda/glossario";
import { AjudaTermo } from "../../componentes/AjudaTermo";
import { DetalhesTecnicos } from "../../componentes/DetalhesTecnicos";
import { LinhaDoTempo } from "../../componentes/Historico";
import { MiniMapaArvore } from "../../componentes/MiniMapaArvore";
import { SeletorLocalizacao, type Ponto } from "../../componentes/SeletorLocalizacao";
import {
  SeloEspecie,
  SeloEstadoInspecao,
  SeloEstadoOcorrencia,
  SeloLocalizacao,
  SeloOrigemValor,
  SeloPrioridade,
  nomeEspecie,
} from "../../componentes/selos";
import { Codigo, Medida as ValorMedido, classeCodigo } from "../../ui/codigo";
import { Botao } from "../../ui/botao";
import { AreaTexto, Campo, Entrada, EntradaData, Selecao } from "../../ui/campos";
import { Dialogo } from "../../ui/dialogo";
import { Carregando, Erro, Vazio } from "../../ui/estados";
import { CabecalhoPagina } from "../../ui/pagina";
import { Selo } from "../../ui/selo";
import { Linha, Tabela, Td, Th } from "../../ui/tabela";
import {
  formatarData,
  formatarDataHora,
  formatarPontoGeografico,
  plural,
} from "../../util/formatos";
import { NovaOcorrenciaDialogo } from "../ocorrencias/NovaOcorrenciaDialogo";
import { CriarTarefasDialogo } from "../tarefas/CriarTarefasDialogo";
import { PosteMaisProximo } from "../../componentes/PosteMaisProximo";
import { CadeiasDaArvore } from "./CadeiasDaArvore";
import { invalidarCaminhos } from "../../util/cache";
import { fraseDataPlantio, interpretarDataPlantio, textoDataPlantio } from "../../util/dataPlantio";

type Aba =
  | "resumo"
  | "galeria"
  | "medidas"
  | "inspecoes"
  | "ocorrencias"
  | "evidencias"
  | "ia"
  | "historico";

export function ArvoreDetalhePagina() {
  const { id } = useParams({ from: "/autenticado/inventario/arvores/$id" });
  const consulta = useArvoresObter(id);
  return (
    <>
      {/* Com os dados carregados, as migalhas do cabeçalho já levam de volta; o link só fica no erro. */}
      {consulta.isError && (
        <Link
          to="/inventario/arvores"
          className="mb-3 inline-flex items-center gap-1 text-sm text-texto-suave hover:text-texto"
        >
          <ArrowLeft className="size-4" aria-hidden /> Árvores
        </Link>
      )}
      {consulta.isPending ? (
        <Carregando linhas={8} />
      ) : consulta.isError ? (
        <Erro erro={consulta.error} aoTentarNovamente={() => void consulta.refetch()} />
      ) : (
        <Detalhe arvore={consulta.data.data} />
      )}
    </>
  );
}

function Detalhe({ arvore }: { arvore: Arvore }) {
  const [aba, setAba] = useState<Aba>("resumo");
  const [editando, setEditando] = useState(false);
  const [medindo, setMedindo] = useState(false);
  const [excluindo, setExcluindo] = useState(false);
  const [ocorrencia, setOcorrencia] = useState(false);
  const podeEditar = usePermissao("inventario.editar") && arvore.situacao === "ativa";
  const podeExcluir = usePermissao("inventario.fundir_excluir") && arvore.situacao === "ativa";
  const podeOcorrencia =
    usePermissao("ocorrencias.editar") && arvore.situacao === "ativa" && !!arvore.localizacao;
  const podeTarefa =
    usePermissao("tarefas.editar") && arvore.situacao === "ativa" && !!arvore.localizacao;
  const [criandoTarefa, setCriandoTarefa] = useState(false);
  const podeConfirmar =
    usePermissao("deteccao.revisar") && arvore.situacao === "ativa" && !arvore.confirmada;
  const [confirmando, setConfirmando] = useState(false);

  const abas: { id: Aba; rotulo: string }[] = [
    { id: "resumo", rotulo: "Resumo" },
    { id: "galeria", rotulo: "Galeria" },
    { id: "medidas", rotulo: "Medidas" },
    { id: "inspecoes", rotulo: "Inspeções" },
    {
      id: "ocorrencias",
      rotulo: `Ocorrências${arvore.ocorrencias_abertas ? ` (${arvore.ocorrencias_abertas} abertas)` : ""}`,
    },
    { id: "evidencias", rotulo: "Evidências" },
    { id: "ia", rotulo: "Sugestões de IA" },
    { id: "historico", rotulo: "Histórico" },
  ];

  return (
    <>
      <CabecalhoPagina
        titulo={arvore.codigo}
        migalhas={[
          { rotulo: "Inventário", para: "/inventario" },
          { rotulo: "Árvores", para: "/inventario/arvores" },
          { rotulo: arvore.codigo },
        ]}
        descricao={
          <span className="flex flex-wrap items-center gap-2">
            <span className={arvore.especie ? "italic" : ""}>{nomeEspecie(arvore)}</span>
            <SeloEspecie estado={arvore.especie_estado ?? "nao_identificada"} />
            <SelosDeteccao arvore={arvore} />
            {arvore.situacao !== "ativa" && (
              <Selo tom="perigo">{ROTULOS_SITUACAO_ARVORE[arvore.situacao]}</Selo>
            )}
          </span>
        }
        acoes={
          <>
            {arvore.localizacao && (
              <Botao variante="secundario" asChild>
                <Link
                  to="/mapa"
                  search={{
                    lon: arvore.localizacao.longitude,
                    lat: arvore.localizacao.latitude,
                    zoom: 18,
                    selecao: `arvore:${arvore.id}`,
                  }}
                >
                  <IconeMapa /> No mapa
                </Link>
              </Botao>
            )}
            {podeConfirmar && (
              <Botao onClick={() => setConfirmando(true)}>
                <CircleCheck /> Confirmar árvore
              </Botao>
            )}
            {podeOcorrencia && (
              <Botao variante="secundario" onClick={() => setOcorrencia(true)}>
                <TriangleAlert /> Registrar ocorrência
              </Botao>
            )}
            {podeTarefa && (
              <Botao variante="secundario" onClick={() => setCriandoTarefa(true)}>
                <ClipboardList /> Pedir inspeção
              </Botao>
            )}
            {podeEditar && (
              <Botao variante="secundario" onClick={() => setEditando(true)}>
                <Pencil /> Editar
              </Botao>
            )}
            {podeExcluir && (
              <>
                <span aria-hidden className="mx-1 w-px self-stretch bg-borda" />
                <Botao
                  variante="fantasma"
                  className="text-perigo hover:bg-perigo-clara"
                  onClick={() => setExcluindo(true)}
                >
                  <Trash2 /> Excluir
                </Botao>
              </>
            )}
          </>
        }
      />

      {arvore.situacao === "fundida" && arvore.fundida_em && (
        <p className="mb-4 rounded-md bg-info-clara px-3 py-2 text-sm text-info">
          Este registro foi fundido em{" "}
          <Link
            to="/inventario/arvores/$id"
            params={{ id: arvore.fundida_em }}
            className="font-medium underline"
          >
            outro registro
          </Link>
          . Histórico, medidas e evidências foram transferidos para ele.
        </p>
      )}
      {arvore.situacao === "excluida" && (
        <p className="mb-4 rounded-md bg-perigo-clara px-3 py-2 text-sm text-perigo">
          Registro excluído. Justificativa: {arvore.motivo_situacao}
        </p>
      )}

      <div
        role="tablist"
        aria-label="Seções da árvore"
        className="mb-4 flex gap-1 overflow-x-auto border-b border-borda"
      >
        {abas.map((a) => (
          <button
            key={a.id}
            role="tab"
            aria-selected={aba === a.id}
            onClick={() => setAba(a.id)}
            className={`-mb-px shrink-0 border-b-2 px-3 py-2 text-sm whitespace-nowrap max-md:min-h-11 ${aba === a.id ? "border-marca font-medium" : "border-transparent text-texto-suave hover:text-texto"}`}
          >
            {a.rotulo}
          </button>
        ))}
      </div>

      <div role="tabpanel">
        {aba === "resumo" && (
          <Resumo arvore={arvore} aoAdicionarFoto={() => setAba("evidencias")} />
        )}
        {aba === "galeria" && (
          <div className="flex flex-col gap-6">
            <LinhaDoTempoVisual arvoreId={arvore.id} aoIrParaAba={setAba} />
            <GaleriaArvore
              arvore={arvore}
              podeEditar={podeEditar}
              aoAdicionarFoto={() => setAba("evidencias")}
            />
          </div>
        )}
        {aba === "medidas" && (
          <Medidas arvore={arvore} podeMedir={podeEditar} aoMedir={() => setMedindo(true)} />
        )}
        {aba === "inspecoes" && <InspecoesDaArvore arvoreId={arvore.id} />}
        {aba === "ocorrencias" && <OcorrenciasDaArvore arvoreId={arvore.id} />}
        {aba === "evidencias" && (
          <Evidencias alvo={{ arvore: arvore.id }} podeEnviar={podeEditar} />
        )}
        {aba === "ia" && <SugestoesIA arvore={arvore} />}
        {aba === "historico" && <Historico arvoreId={arvore.id} />}
      </div>

      {editando && <EditarDialogo arvore={arvore} aoFechar={() => setEditando(false)} />}
      {medindo && <MedidaDialogo arvore={arvore} aoFechar={() => setMedindo(false)} />}
      {excluindo && <ExcluirDialogo arvore={arvore} aoFechar={() => setExcluindo(false)} />}
      {confirmando && <ConfirmarDialogo arvore={arvore} aoFechar={() => setConfirmando(false)} />}
      {criandoTarefa && (
        <CriarTarefasDialogo
          alvo={{ tipo: "arvore", id: arvore.id, codigo: arvore.codigo }}
          aoFechar={() => setCriandoTarefa(false)}
        />
      )}
      {ocorrencia && (
        <NovaOcorrenciaDialogo
          arvore={{ id: arvore.id, codigo: arvore.codigo }}
          aoFechar={() => setOcorrencia(false)}
        />
      )}
    </>
  );
}

function ConfirmarDialogo({ arvore, aoFechar }: { arvore: Arvore; aoFechar: () => void }) {
  const cliente = useQueryClient();
  const [motivo, setMotivo] = useState("");
  const confirmar = useArvoresConfirmar<ErroApi>();
  return (
    <Dialogo
      aberto
      aoMudar={(v) => !v && aoFechar()}
      titulo={`Confirmar ${arvore.codigo}`}
      descricao="Registra que uma pessoa conferiu esta árvore detectada automaticamente. A origem da detecção continua visível; a árvore passa a contar como confirmada nos indicadores."
      rodape={
        <>
          <Botao variante="secundario" onClick={aoFechar}>
            Cancelar
          </Botao>
          <Botao
            disabled={confirmar.isPending}
            onClick={() =>
              confirmar.mutate(
                { id: arvore.id, data: { motivo: motivo.trim() } },
                {
                  onSuccess: () => {
                    void invalidarCaminhos(
                      cliente,
                      "/api/v1/arvores",
                      "/api/v1/indicadores",
                      "/api/v1/deteccoes",
                    );
                    aoFechar();
                  },
                },
              )
            }
          >
            Confirmar árvore
          </Botao>
        </>
      }
    >
      <Campo rotulo="Observação (opcional)">
        {(p) => (
          <AreaTexto {...p} rows={3} value={motivo} onChange={(e) => setMotivo(e.target.value)} />
        )}
      </Campo>
      {confirmar.isError && (
        <p role="alert" className="mt-2 text-sm text-perigo">
          {confirmar.error.message}
        </p>
      )}
    </Dialogo>
  );
}

function Item({
  rotulo,
  ajuda,
  children,
}: {
  rotulo: string;
  ajuda?: IdTermo;
  children: ReactNode;
}) {
  return (
    <div>
      <dt className="text-xs font-medium tracking-wide text-texto-suave uppercase">
        {rotulo}
        {ajuda && <AjudaTermo id={ajuda} className="ml-1 normal-case" />}
      </dt>
      <dd className="mt-0.5 text-sm">{children}</dd>
    </div>
  );
}

function Resumo({ arvore, aoAdicionarFoto }: { arvore: Arvore; aoAdicionarFoto: () => void }) {
  const podeEditar = usePermissao("inventario.editar") && arvore.situacao === "ativa";
  return (
    <div className="grid gap-4 lg:grid-cols-3">
      <section className="self-start rounded-lg border border-borda bg-superficie p-4 lg:col-span-2">
        <h2 className="mb-3 font-semibold">Identificação e localização</h2>
        <dl className="grid grid-cols-2 gap-4">
          <Item rotulo="Espécie">
            <span className={arvore.especie ? "italic" : ""}>{nomeEspecie(arvore)}</span>
            {arvore.especie?.nomes_comuns?.length ? (
              <span className="text-texto-suave"> · {arvore.especie.nomes_comuns.join(", ")}</span>
            ) : null}
            <div className="mt-1">
              <SeloEspecie estado={arvore.especie_estado ?? "nao_identificada"} />
            </div>
          </Item>
          <Item rotulo="Localização" ajuda="origem_localizacao">
            {arvore.localizacao ? (
              <ValorMedido className="text-xs">
                {formatarPontoGeografico(arvore.localizacao.latitude, arvore.localizacao.longitude)}
              </ValorMedido>
            ) : (
              "Sem localização"
            )}
            <div className="mt-1">
              <SeloLocalizacao
                origem={arvore.localizacao_origem ?? ""}
                precisao={arvore.precisao_m}
              />
            </div>
            {arvore.localizacao && (
              <p className="mt-1 text-xs text-texto-suave">
                Graus decimais (WGS 84).
                {!arvore.precisao_m && " Precisão não informada pela origem."}
              </p>
            )}
          </Item>
          <Item rotulo="Endereço">{arvore.endereco || "—"}</Item>
          <Item rotulo="Bairro">{arvore.bairro?.nome ?? "Fora dos bairros cadastrados"}</Item>
          <Item rotulo="Plantio">
            {arvore.data_plantio ? (
              <>
                <span data-testid="data-plantio">
                  {fraseDataPlantio(arvore.data_plantio, arvore.data_plantio_precisao)}
                </span>
                {arvore.data_plantio_precisao === "estimada" && (
                  <span className="ml-1.5 align-middle">
                    <Selo tom="atencao">Estimada</Selo>
                  </span>
                )}
                {arvore.data_plantio_fonte && (
                  <p className="mt-0.5 text-xs text-texto-suave">
                    Fonte: {arvore.data_plantio_fonte}
                  </p>
                )}
              </>
            ) : (
              <span className="text-texto-suave">
                Sem data de plantio; a linha do tempo do mapa usa a data do cadastro.
              </span>
            )}
          </Item>
          {arvore.em_area_verde && (
            <Item rotulo="Em área verde">
              {arvore.em_area_verde.nome}{" "}
              <span className="text-texto-suave">
                ({ROTULOS_TIPO_AREA_VERDE[arvore.em_area_verde.tipo]})
              </span>
            </Item>
          )}
          {arvore.poste_mais_proximo && (
            <Item rotulo="Poste mais próximo">
              <PosteMaisProximo poste={arvore.poste_mais_proximo} />
            </Item>
          )}
          <Item rotulo="Identificadores externos">
            {arvore.identificadores.length
              ? arvore.identificadores.map((i) => (
                  <div key={`${i.fonte}-${i.valor}`}>
                    <Codigo>{i.valor}</Codigo> <span className="text-texto-suave">({i.fonte})</span>
                  </div>
                ))
              : "—"}
          </Item>
          <Item rotulo="Observações">{arvore.observacoes || "—"}</Item>
        </dl>
        <div className="mt-4 grid gap-3 border-t border-borda pt-4 md:grid-cols-2">
          <MiniMapaArvore arvore={arvore} />
          <FotoPrincipalArvore
            arvoreId={arvore.id}
            podeEditar={podeEditar}
            aoAdicionar={aoAdicionarFoto}
          />
        </div>
      </section>
      <div className="flex flex-col gap-4">
        <SecaoDeteccao arvore={arvore} />
        {arvore.especie_cartao && <CartaoEspecie especie={arvore.especie_cartao} />}
        <section className="rounded-lg border border-borda bg-superficie p-4">
          <h2 className="mb-3 font-semibold">Proveniência do cadastro</h2>
          <dl className="flex flex-col gap-3">
            <Item rotulo="Origem do registro">
              {ROTULOS_ORIGEM_REGISTRO[arvore.origem_registro]}
            </Item>
            {arvore.lote && (
              <Item rotulo="Lote de importação">
                <Link to="/inventario/importacoes" className="text-marca-escura hover:underline">
                  Lote nº {String(arvore.lote.numero)}
                </Link>{" "}
                — {String(arvore.lote.fonte)}
              </Item>
            )}
            <Item rotulo="Cadastrado por">{arvore.criado_por_nome || "—"}</Item>
            <Item rotulo="Cadastrado em">{formatarDataHora(arvore.criado_em)}</Item>
            <Item rotulo="Última alteração">{formatarDataHora(arvore.atualizado_em)}</Item>
            <Item rotulo="Condição aparente" ajuda="condicao_aparente">
              {arvore.condicao_aparente ? (
                <>
                  {ROTULOS_CONDICAO[arvore.condicao_aparente as keyof typeof ROTULOS_CONDICAO]}
                  <span className="text-texto-suave">
                    {" "}
                    · validada da inspeção de {formatarData(arvore.condicao_aparente_em)}
                  </span>
                </>
              ) : (
                <span className="text-texto-suave">Sem avaliação registrada.</span>
              )}
            </Item>
            <Item rotulo="Última inspeção validada">
              {formatarData(arvore.ultima_inspecao_em) ?? (
                <span className="text-texto-suave">Nenhuma</span>
              )}
            </Item>
          </dl>
        </section>
      </div>
    </div>
  );
}

/** "DAP 38 cm" (com "≈" quando estimado). */
function descreverMedida(m: Medida): string {
  return `${ROTULOS_TIPO_MEDIDA[m.tipo]} ${m.origem === "estimado" ? "≈ " : ""}${Number(m.valor).toLocaleString("pt-BR")} ${m.unidade}`;
}

interface MedidaPendente {
  medida: Medida;
  inspecao: { id: string; codigo: string };
}

/** Medidas propostas por inspeções em revisão: ainda não valem no cadastro. */
function useMedidasPendentes(arvoreId: string): MedidaPendente[] {
  const podeVer = usePermissao("inspecoes.ler");
  const consulta = useInspecoesListar(
    { arvore: arvoreId, estado: "em_revisao", tamanho: 20 },
    { query: { enabled: podeVer } },
  );
  if (!podeVer) return [];
  return (consulta.data?.data.results ?? []).flatMap((i) =>
    i.medidas_propostas.map((medida) => ({ medida, inspecao: { id: i.id, codigo: i.codigo } })),
  );
}

function LinkDaRevisao({ inspecao }: { inspecao: { id: string; codigo: string } }) {
  return (
    <Link
      to="/inspecoes/$id"
      params={{ id: inspecao.id }}
      className="font-medium text-marca-escura underline"
    >
      {inspecao.codigo}
    </Link>
  );
}

/** Avisa que a tabela mostra só o que já foi validado, com cada valor pendente e o link da revisão. */
function AvisoMedidasPendentes({ pendentes }: { pendentes: MedidaPendente[] }) {
  if (pendentes.length === 0) return null;
  return (
    <p role="status" className="rounded-md bg-info-clara px-3 py-2 text-sm text-info">
      Há {plural(pendentes.length, "medida pendente", "medidas pendentes")} de revisão, ainda não
      aplicadas ao cadastro:{" "}
      {pendentes.map((p, n) => (
        <span key={p.medida.id}>
          {n > 0 && "; "}
          {descreverMedida(p.medida)} pendente (<LinkDaRevisao inspecao={p.inspecao} />)
        </span>
      ))}
      .
    </p>
  );
}

function Medidas({
  arvore,
  podeMedir,
  aoMedir,
}: {
  arvore: Arvore;
  podeMedir: boolean;
  aoMedir: () => void;
}) {
  const pendentes = useMedidasPendentes(arvore.id);
  const tiposComValor = new Set(arvore.medidas_atuais.map((m) => m.tipo));
  // Tipos que só existem como proposta ainda não têm linha no cadastro.
  const soPendentes = [...new Set(pendentes.map((p) => p.medida.tipo))].filter(
    (t) => !tiposComValor.has(t),
  );
  const pendentesDe = (tipo: string) => pendentes.filter((p) => p.medida.tipo === tipo);
  const celulaPendente = (tipo: string) => {
    const lista = pendentesDe(tipo);
    return lista.length === 0 ? (
      "—"
    ) : (
      <ul className="flex flex-col gap-0.5">
        {lista.map((p) => (
          <li key={p.medida.id} className="whitespace-nowrap">
            <ValorMedido>
              {p.medida.origem === "estimado" ? "≈ " : ""}
              {Number(p.medida.valor).toLocaleString("pt-BR")} {p.medida.unidade}
            </ValorMedido>{" "}
            pendente · <LinkDaRevisao inspecao={p.inspecao} />
          </li>
        ))}
      </ul>
    );
  };
  return (
    <div className="flex flex-col gap-3">
      <AvisoMedidasPendentes pendentes={pendentes} />
      {podeMedir && (
        <div>
          <Botao variante="secundario" onClick={aoMedir}>
            <Ruler /> Registrar medida
          </Botao>
        </div>
      )}
      {arvore.medidas_atuais.length === 0 && soPendentes.length === 0 ? (
        <Vazio titulo="Nenhuma medida registrada" />
      ) : (
        <Tabela>
          <thead>
            <tr>
              <Th>Medida (mais recente)</Th>
              <Th>Valor</Th>
              <Th>Pendente de revisão</Th>
              <Th>Origem</Th>
              <Th>Método</Th>
              <Th>Data</Th>
              <Th>Fonte / responsável</Th>
            </tr>
          </thead>
          <tbody>
            {arvore.medidas_atuais.map((m) => (
              <Linha key={m.id}>
                <Td className="font-medium">{ROTULOS_TIPO_MEDIDA[m.tipo]}</Td>
                <Td className="tabular-nums">
                  {m.origem === "estimado" ? "≈ " : ""}
                  {Number(m.valor).toLocaleString("pt-BR")} {m.unidade}
                </Td>
                <Td>{celulaPendente(m.tipo)}</Td>
                <Td>
                  <SeloOrigemValor origem={m.origem} />
                </Td>
                <Td>{ROTULOS_METODO_MEDIDA[m.metodo]}</Td>
                <Td>{formatarData(m.data_medicao) ?? "Não informada"}</Td>
                <Td>{m.responsavel_nome || "—"}</Td>
              </Linha>
            ))}
            {soPendentes.map((tipo) => (
              <Linha key={tipo}>
                <Td className="font-medium">{ROTULOS_TIPO_MEDIDA[tipo]}</Td>
                <Td className="text-texto-suave">Sem valor no cadastro</Td>
                <Td>{celulaPendente(tipo)}</Td>
                <Td>—</Td>
                <Td>—</Td>
                <Td>—</Td>
                <Td>—</Td>
              </Linha>
            ))}
          </tbody>
        </Tabela>
      )}
      <p className="text-xs text-texto-suave">
        Medidas anteriores ficam no histórico. Valores estimados aparecem com “≈” e não substituem
        medições. Medidas pendentes só entram no cadastro quando a revisão da inspeção as aplica.
      </p>
    </div>
  );
}

function OcorrenciasDaArvore({ arvoreId }: { arvoreId: string }) {
  const podeVer = usePermissao("ocorrencias.ler");
  const consulta = useOcorrenciasListar(
    { arvore: arvoreId, tamanho: 100 },
    { query: { enabled: podeVer } },
  );
  if (!podeVer) return <Vazio titulo="Você não tem acesso às ocorrências" />;
  if (consulta.isPending) return <Carregando linhas={3} />;
  if (consulta.isError) return <Erro erro={consulta.error} />;
  if (consulta.data.data.count === 0) return <Vazio titulo="Nenhuma ocorrência para esta árvore" />;
  return (
    <Tabela>
      <thead>
        <tr>
          <Th>Código</Th>
          <Th>Tipo</Th>
          <Th>Estado</Th>
          <Th>Prioridade</Th>
          <Th>Registrada em</Th>
        </tr>
      </thead>
      <tbody>
        {consulta.data.data.results.map((o) => (
          <Linha key={o.id}>
            <Td>
              <Link
                to="/ocorrencias/$id"
                params={{ id: o.id }}
                className={`${classeCodigo} hover:underline`}
              >
                {o.codigo}
              </Link>
            </Td>
            <Td>{o.tipo.nome}</Td>
            <Td>
              <SeloEstadoOcorrencia estado={o.estado} />
            </Td>
            <Td>
              <SeloPrioridade prioridade={o.prioridade} />
            </Td>
            <Td>{formatarDataHora(o.criado_em)}</Td>
          </Linha>
        ))}
      </tbody>
    </Tabela>
  );
}

function InspecoesDaArvore({ arvoreId }: { arvoreId: string }) {
  const podeVer = usePermissao("inspecoes.ler");
  const consulta = useInspecoesListar(
    { arvore: arvoreId, estado: "rascunho,em_revisao,devolvida,validada", tamanho: 100 },
    { query: { enabled: podeVer } },
  );
  if (!podeVer) return <Vazio titulo="Você não tem acesso às inspeções" />;
  if (consulta.isPending) return <Carregando linhas={3} />;
  if (consulta.isError) return <Erro erro={consulta.error} />;
  if (consulta.data.data.count === 0)
    return (
      <Vazio titulo="Nenhuma inspeção registrada">
        Inspeções são feitas no aplicativo de campo.
      </Vazio>
    );
  return (
    <Tabela>
      <thead>
        <tr>
          <Th>Inspeção</Th>
          <Th>Realizada em</Th>
          <Th>Técnico</Th>
          <Th>Condição aparente</Th>
          <Th>Situação</Th>
        </tr>
      </thead>
      <tbody>
        {consulta.data.data.results.map((i) => (
          <Linha key={i.id}>
            <Td>
              <Link
                to="/inspecoes/$id"
                params={{ id: i.id }}
                className={`${classeCodigo} hover:underline`}
              >
                {i.codigo}
              </Link>
            </Td>
            <Td>{formatarDataHora(i.realizada_em)}</Td>
            <Td>{i.tecnico.nome || i.tecnico.email}</Td>
            <Td>{ROTULOS_CONDICAO[i.condicao_aparente ?? "nao_avaliada"]}</Td>
            <Td>
              <SeloEstadoInspecao estado={i.estado ?? "rascunho"} />
            </Td>
          </Linha>
        ))}
      </tbody>
    </Tabela>
  );
}

function SugestoesIA({ arvore }: { arvore: Arvore }) {
  const consulta = useInferenciasListar({ arvore: arvore.id });
  const podeDecidir = usePermissao("inspecoes.validar");
  const decidir = useInferenciasDecidir<ErroApi>();
  const cliente = useQueryClient();
  const [escolhas, setEscolhas] = useState<Record<string, string>>({});
  if (consulta.isPending) return <Carregando linhas={2} />;
  if (consulta.isError) return <Erro erro={consulta.error} />;
  const itens = consulta.data.data;
  return (
    <div className="flex flex-col gap-3">
      <div className="rounded-md bg-info-clara px-3 py-2 text-sm text-info">
        <p>
          Sugestões são inferências de um modelo e não alteram o cadastro sem a decisão de um
          revisor. Não exibimos percentuais de confiança enquanto a calibração dos modelos não for
          validada.
        </p>
        <DetalhesTecnicos>Decisão pendente DP-13 (calibração dos modelos de IA).</DetalhesTecnicos>
      </div>
      {itens.length === 0 ? (
        <Vazio titulo="Nenhuma sugestão registrada">
          O serviço de identificação por imagem ainda não está configurado neste ambiente.
        </Vazio>
      ) : (
        itens.map((s) => {
          const alternativas = (s.alternativas ?? []) as { especie_id: string; nome: string }[];
          // IA sugere, revisor decide: nada vem pré-selecionado.
          const escolhida = escolhas[s.id] ?? "";
          return (
            <section
              key={s.id}
              className="rounded-lg border border-borda bg-superficie p-4 text-sm"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-medium">Sugestão de espécie</span>
                <Selo tom="info">Sugestão de IA</Selo>
                <AjudaTermo id="sugestao_ia" />
                <Selo
                  tom={
                    s.decisao === "aceita"
                      ? "sucesso"
                      : s.decisao === "rejeitada"
                        ? "neutro"
                        : "atencao"
                  }
                >
                  {ROTULOS_DECISAO_IA[s.decisao ?? "pendente"]}
                </Selo>
                <span className="text-texto-suave">
                  {s.modelo} {s.versao_modelo} · {formatarDataHora(s.criado_em)}
                </span>
              </div>
              {s.qualidade_insuficiente && (
                <p className="mt-2 text-atencao">
                  O modelo indicou imagem insuficiente para concluir.
                </p>
              )}
              {s.orientacao && <p className="mt-1 text-texto-suave">Orientação: {s.orientacao}</p>}
              <p className="mt-1 text-texto-suave">
                {s.inspecao ? (
                  <>
                    Base da inferência: fotos da{" "}
                    <Link
                      to="/inspecoes/$id"
                      params={{ id: s.inspecao }}
                      className="text-marca-escura underline"
                    >
                      inspeção analisada
                    </Link>
                    .
                  </>
                ) : (
                  "Base da inferência: nenhuma inspeção vinculada a esta sugestão."
                )}
              </p>
              <p className="mt-2">
                Alternativas (em ordem):{" "}
                {alternativas.length ? alternativas.map((a) => a.nome).join(", ") : "nenhuma"}
              </p>
              {s.decisao === "aceita" && (
                <p className="mt-1">
                  Confirmada: <i>{s.especie_escolhida_nome}</i> por {s.decidida_por_nome}.
                </p>
              )}
              {s.decisao === "rejeitada" && (
                <p className="mt-1">Rejeitada por {s.decidida_por_nome}.</p>
              )}
              {podeDecidir && s.decisao === "pendente" && (
                <div className="mt-3 flex flex-wrap items-center gap-2">
                  <Selecao
                    aria-label="Espécie a confirmar"
                    value={escolhida}
                    onChange={(e) => setEscolhas({ ...escolhas, [s.id]: e.target.value })}
                    className="max-w-72"
                  >
                    <option value="">Escolher espécie…</option>
                    {alternativas.map((a) => (
                      <option key={a.especie_id} value={a.especie_id}>
                        {a.nome}
                      </option>
                    ))}
                  </Selecao>
                  <Botao
                    tamanho="pequeno"
                    disabled={!escolhida || decidir.isPending}
                    onClick={() =>
                      decidir.mutate(
                        { id: s.id, data: { decisao: "aceita", especie: escolhida } },
                        {
                          onSuccess: () =>
                            void invalidarCaminhos(
                              cliente,
                              "/api/v1/inferencias",
                              "/api/v1/arvores",
                            ),
                        },
                      )
                    }
                  >
                    Confirmar espécie
                  </Botao>
                  <Botao
                    tamanho="pequeno"
                    variante="secundario"
                    disabled={decidir.isPending}
                    onClick={() =>
                      decidir.mutate(
                        { id: s.id, data: { decisao: "rejeitada" } },
                        { onSuccess: () => void invalidarCaminhos(cliente, "/api/v1/inferencias") },
                      )
                    }
                  >
                    Rejeitar
                  </Botao>
                </div>
              )}
            </section>
          );
        })
      )}
    </div>
  );
}

type VisaoHistorico = "eventos" | "cadeias";

function Historico({ arvoreId }: { arvoreId: string }) {
  const consulta = useArvoresHistorico(arvoreId);
  const [visao, setVisao] = useState<VisaoHistorico>("eventos");
  const opcoes: { id: VisaoHistorico; rotulo: string }[] = [
    { id: "eventos", rotulo: "Eventos" },
    { id: "cadeias", rotulo: "Cadeias" },
  ];
  return (
    <div className="flex flex-col gap-4">
      <div role="group" aria-label="Visão do histórico" className="flex gap-1">
        {opcoes.map((o) => (
          <button
            key={o.id}
            type="button"
            aria-pressed={visao === o.id}
            onClick={() => setVisao(o.id)}
            className={`rounded-md border px-3 py-1 text-sm ${visao === o.id ? "border-marca bg-marca-clara font-medium" : "border-borda text-texto-suave hover:text-texto"}`}
          >
            {o.rotulo}
          </button>
        ))}
      </div>
      {visao === "cadeias" ? (
        <CadeiasDaArvore arvoreId={arvoreId} />
      ) : (
        <LinhaDoTempo
          eventos={consulta.data?.data}
          carregando={consulta.isPending}
          erro={consulta.error}
        />
      )}
    </div>
  );
}

function useAtualizarArvore(id: string) {
  const cliente = useQueryClient();
  return () =>
    Promise.all([
      cliente.invalidateQueries({ queryKey: getArvoresObterQueryKey(id) }),
      cliente.invalidateQueries({ queryKey: getArvoresHistoricoQueryKey(id) }),
      invalidarCaminhos(cliente, "/api/v1/arvores"),
    ]);
}

function EditarDialogo({ arvore, aoFechar }: { arvore: Arvore; aoFechar: () => void }) {
  const especies = useEspeciesListar({ tamanho: 500, ativa: true });
  const podeConfirmar = usePermissao("inspecoes.validar");
  const [especie, setEspecie] = useState(arvore.especie?.id ?? "");
  const [estado, setEstado] = useState(arvore.especie_estado ?? "nao_identificada");
  const [endereco, setEndereco] = useState(arvore.endereco ?? "");
  const [observacoes, setObservacoes] = useState(arvore.observacoes ?? "");
  const [plantio, setPlantio] = useState(
    textoDataPlantio(arvore.data_plantio, arvore.data_plantio_precisao).replace("c. ", ""),
  );
  const [plantioEstimado, setPlantioEstimado] = useState(
    arvore.data_plantio_precisao === "estimada",
  );
  const [ponto, setPonto] = useState<Ponto | null>(arvore.localizacao ?? null);
  const [motivo, setMotivo] = useState("");
  const atualizar = useArvoresAtualizar<ErroApi>();
  const recarregar = useAtualizarArvore(arvore.id);
  const erros = atualizar.error?.errosDeCampo ?? {};
  const localMudou =
    ponto?.latitude !== arvore.localizacao?.latitude ||
    ponto?.longitude !== arvore.localizacao?.longitude;
  // Texto vazio apaga a data; texto fora dos formatos aceitos trava o botão e explica.
  const plantioLido = plantio.trim() ? interpretarDataPlantio(plantio) : null;
  const plantioInvalido = plantio.trim() !== "" && plantioLido === null;
  const plantioAtual = textoDataPlantio(arvore.data_plantio, arvore.data_plantio_precisao).replace(
    "c. ",
    "",
  );
  const plantioMudou =
    plantio.trim() !== plantioAtual ||
    plantioEstimado !== (arvore.data_plantio_precisao === "estimada");
  const exigeMotivo =
    (arvore.especie_estado === "confirmada" &&
      (especie !== (arvore.especie?.id ?? "") || estado !== "confirmada")) ||
    (arvore.localizacao_origem === "gps_campo" && localMudou);

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    atualizar.mutate(
      {
        id: arvore.id,
        data: {
          especie_id: especie || null,
          especie_estado: estado === "sugerida_ia" ? undefined : estado,
          endereco,
          observacoes,
          ...(localMudou && ponto ? { localizacao: ponto } : {}),
          ...(plantioMudou
            ? plantioLido
              ? {
                  data_plantio: plantioLido.data,
                  data_plantio_precisao: plantioEstimado ? "estimada" : plantioLido.precisao,
                }
              : { data_plantio: null }
            : {}),
          motivo: motivo.trim() || undefined,
        },
      },
      { onSuccess: async () => (await recarregar(), aoFechar()) },
    );
  };

  return (
    <Dialogo
      aberto
      aoMudar={(v) => !v && aoFechar()}
      titulo={`Editar ${arvore.codigo}`}
      largura="max-w-2xl"
      rodape={
        <>
          <Botao variante="secundario" onClick={aoFechar}>
            Cancelar
          </Botao>
          <Botao
            type="submit"
            form="form-editar-arvore"
            disabled={atualizar.isPending || plantioInvalido || (exigeMotivo && !motivo.trim())}
          >
            Salvar
          </Botao>
        </>
      }
    >
      <form id="form-editar-arvore" onSubmit={enviar} className="flex flex-col gap-4">
        {atualizar.error && (
          <p role="alert" className="rounded-md bg-perigo-clara px-3 py-2 text-sm text-perigo">
            {Object.values(erros).flat()[0] ?? atualizar.error.message}
          </p>
        )}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <Campo rotulo="Espécie">
            {(p) => (
              <Selecao {...p} value={especie} onChange={(e) => setEspecie(e.target.value)}>
                <option value="">Não identificada</option>
                {especies.data?.data.results.map((e) => (
                  <option key={e.id} value={e.id}>
                    {e.nome_cientifico}
                  </option>
                ))}
              </Selecao>
            )}
          </Campo>
          <Campo
            rotulo="Situação da identificação"
            ajuda={podeConfirmar ? undefined : "Só revisores podem confirmar a espécie."}
          >
            {(p) => (
              <Selecao
                {...p}
                value={estado}
                onChange={(e) => setEstado(e.target.value as typeof estado)}
              >
                {(["nao_identificada", "informada", "confirmada"] as const).map((v) => (
                  <option key={v} value={v} disabled={v === "confirmada" && !podeConfirmar}>
                    {ROTULOS_ESTADO_ESPECIE[v]}
                  </option>
                ))}
                {estado === "sugerida_ia" && (
                  <option value="sugerida_ia">{ROTULOS_ESTADO_ESPECIE.sugerida_ia}</option>
                )}
              </Selecao>
            )}
          </Campo>
        </div>
        <Campo rotulo="Endereço">
          {(p) => <Entrada {...p} value={endereco} onChange={(e) => setEndereco(e.target.value)} />}
        </Campo>
        <Campo rotulo="Observações">
          {(p) => (
            <AreaTexto
              {...p}
              value={observacoes}
              onChange={(e) => setObservacoes(e.target.value)}
            />
          )}
        </Campo>
        <Campo
          rotulo="Data de plantio"
          ajuda={
            plantioInvalido
              ? undefined
              : "Opcional. Use dd/mm/aaaa, mm/aaaa ou aaaa: o formato define a precisão."
          }
          erros={
            plantioInvalido
              ? ["Use dd/mm/aaaa, mm/aaaa ou aaaa, sem data no futuro."]
              : (erros.data_plantio ?? erros.data_plantio_precisao)
          }
        >
          {(p) => (
            <div className="flex flex-wrap items-center gap-3">
              <Entrada
                {...p}
                className="w-44"
                placeholder="ex.: 2019 ou 03/2019"
                value={plantio}
                onChange={(e) => setPlantio(e.target.value)}
              />
              <label className="flex items-center gap-1.5 text-sm">
                <input
                  type="checkbox"
                  checked={plantioEstimado}
                  onChange={(e) => setPlantioEstimado(e.target.checked)}
                />
                Data estimada
              </label>
            </div>
          )}
        </Campo>
        <SeletorLocalizacao valor={ponto} aoMudar={setPonto} erros={erros.localizacao} />
        <Campo
          rotulo="Justificativa"
          obrigatorio={exigeMotivo}
          ajuda={
            exigeMotivo
              ? "Obrigatória: você está alterando um dado validado."
              : "Opcional; fica registrada na auditoria."
          }
          erros={erros.motivo}
        >
          {(p) => <AreaTexto {...p} value={motivo} onChange={(e) => setMotivo(e.target.value)} />}
        </Campo>
      </form>
    </Dialogo>
  );
}

function MedidaDialogo({ arvore, aoFechar }: { arvore: Arvore; aoFechar: () => void }) {
  const [tipo, setTipo] = useState<TipoMedidaEnum>("altura");
  const [valor, setValor] = useState("");
  const [metodo, setMetodo] = useState<MetodoMedidaEnum>("trena");
  const [origem, setOrigem] = useState<OrigemValorEnum>("medido");
  const [data, setData] = useState(new Date().toISOString().slice(0, 10));
  const [observacao, setObservacao] = useState("");
  const criar = useArvoresMedidasCriar<ErroApi>();
  const recarregar = useAtualizarArvore(arvore.id);
  const erros = criar.error?.errosDeCampo ?? {};
  const estimativo = metodo === "visual" || metodo === "imagem";

  const enviar = (e: FormEvent) => {
    e.preventDefault();
    criar.mutate(
      {
        id: arvore.id,
        data: {
          tipo,
          valor: valor.replace(",", "."),
          metodo,
          origem: estimativo ? "estimado" : origem,
          data_medicao: data,
          observacao,
        },
      },
      { onSuccess: async () => (await recarregar(), aoFechar()) },
    );
  };

  return (
    <Dialogo
      aberto
      aoMudar={(v) => !v && aoFechar()}
      titulo="Registrar medida"
      descricao="Toda medida guarda método, unidade, data, responsável e origem."
      rodape={
        <>
          <Botao variante="secundario" onClick={aoFechar}>
            Cancelar
          </Botao>
          <Botao type="submit" form="form-medida" disabled={!valor || criar.isPending}>
            Registrar
          </Botao>
        </>
      }
    >
      <form id="form-medida" onSubmit={enviar} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
        <Campo rotulo="Medida" erros={erros.tipo}>
          {(p) => (
            <Selecao
              {...p}
              value={tipo}
              onChange={(e) => setTipo(e.target.value as TipoMedidaEnum)}
            >
              {Object.values(TipoMedidaEnum).map((t) => (
                <option key={t} value={t}>
                  {ROTULOS_TIPO_MEDIDA[t]}
                </option>
              ))}
            </Selecao>
          )}
        </Campo>
        <Campo rotulo={`Valor (${UNIDADES_MEDIDA[tipo]})`} obrigatorio erros={erros.valor}>
          {(p) => (
            <Entrada
              {...p}
              inputMode="decimal"
              value={valor}
              onChange={(e) => setValor(e.target.value)}
            />
          )}
        </Campo>
        <Campo rotulo="Método" erros={erros.metodo}>
          {(p) => (
            <Selecao
              {...p}
              value={metodo}
              onChange={(e) => setMetodo(e.target.value as MetodoMedidaEnum)}
            >
              {Object.values(MetodoMedidaEnum)
                .filter((m) => m !== "desconhecido")
                .map((m) => (
                  <option key={m} value={m}>
                    {ROTULOS_METODO_MEDIDA[m]}
                  </option>
                ))}
            </Selecao>
          )}
        </Campo>
        <Campo
          rotulo="Origem do valor"
          erros={erros.origem}
          ajuda={
            estimativo
              ? "Estimativas visuais ou por imagem são sempre registradas como estimadas."
              : undefined
          }
        >
          {(p) => (
            <Selecao
              {...p}
              value={estimativo ? "estimado" : origem}
              disabled={estimativo}
              onChange={(e) => setOrigem(e.target.value as OrigemValorEnum)}
            >
              {(["medido", "estimado"] as const).map((o) => (
                <option key={o} value={o}>
                  {ROTULOS_ORIGEM_VALOR[o]}
                </option>
              ))}
            </Selecao>
          )}
        </Campo>
        <Campo rotulo="Data da medição" data erros={erros.data_medicao}>
          {(p) => <EntradaData {...p} value={data} onChange={(v) => setData(v)} />}
        </Campo>
        <div className="col-span-2">
          <Campo rotulo="Observação">
            {(p) => (
              <AreaTexto
                {...p}
                value={observacao}
                onChange={(e) => setObservacao(e.target.value)}
              />
            )}
          </Campo>
        </div>
      </form>
    </Dialogo>
  );
}

function ExcluirDialogo({ arvore, aoFechar }: { arvore: Arvore; aoFechar: () => void }) {
  const [motivo, setMotivo] = useState("");
  const excluir = useArvoresExcluir<ErroApi>();
  const recarregar = useAtualizarArvore(arvore.id);
  return (
    <Dialogo
      aberto
      aoMudar={(v) => !v && aoFechar()}
      titulo={`Excluir ${arvore.codigo}`}
      descricao="A exclusão é lógica: o registro e todo o histórico são preservados e a ação fica na auditoria."
      rodape={
        <>
          <Botao variante="secundario" onClick={aoFechar}>
            Cancelar
          </Botao>
          <Botao
            variante="perigo"
            disabled={!motivo.trim() || excluir.isPending}
            onClick={() =>
              excluir.mutate(
                { id: arvore.id, data: { motivo: motivo.trim() } },
                { onSuccess: async () => (await recarregar(), aoFechar()) },
              )
            }
          >
            Excluir
          </Botao>
        </>
      }
    >
      {excluir.error && <p className="mb-3 text-sm text-perigo">{excluir.error.message}</p>}
      <Campo
        rotulo="Justificativa"
        obrigatorio
        ajuda="Ex.: supressão autorizada pelo processo nº …"
      >
        {(p) => <AreaTexto {...p} value={motivo} onChange={(e) => setMotivo(e.target.value)} />}
      </Campo>
    </Dialogo>
  );
}
