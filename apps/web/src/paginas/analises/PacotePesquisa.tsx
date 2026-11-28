import {
  ErroApi,
  getExportacoesPacotesListarQueryKey,
  useExportacoesPacoteCriar,
  useExportacoesPacoteEstimativa,
  useExportacoesPacotesListar,
  useTerritoriosListar,
  type CamadaEstimativa,
  type Pacote,
} from "@itree/api-client";
import { ROTULOS_CONTAGEM, type Contagem } from "@itree/domain";
import { useQueryClient } from "@tanstack/react-query";
import { Package } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";

import { useUsuario } from "../../acesso/ContextoUsuario";
import { SeletorContagem } from "../../componentes/contagem";
import type { PoligonoGeoJson } from "../../mapa/desenho";
import { Botao } from "../../ui/botao";
import { Entrada } from "../../ui/campos";
import { Carregando } from "../../ui/estados";
import { Selo } from "../../ui/selo";
import { formatarDataHora } from "../../util/formatos";
import { filtrarBairros } from "../bairros/busca";
import {
  CAMADAS_PADRAO,
  ESTADO_PACOTE,
  INTERVALO_ANDAMENTO_MS,
  ROTULO_CAMADA,
  corpoDoPedido,
  descreverAndamento,
  formatarTamanho,
  pacoteEmAndamento,
  recorteValido,
  type RecorteEscolhido,
} from "./pacotePesquisa";

type TipoRecorte = RecorteEscolhido["tipo"];

function Camadas({
  camadas,
  escolhidas,
  aoAlternar,
}: {
  camadas: CamadaEstimativa[];
  escolhidas: Set<string>;
  aoAlternar: (id: string) => void;
}) {
  return (
    <ul className="flex flex-col gap-1.5">
      {camadas.map((c) => (
        <li key={c.id} className="rounded-md border border-borda px-3 py-2">
          <label className="flex items-start gap-2 text-sm max-md:min-h-11">
            <input
              type="checkbox"
              className="mt-1"
              checked={escolhidas.has(c.id) && c.permitida}
              disabled={!c.permitida}
              onChange={() => aoAlternar(c.id)}
            />
            <span className="flex-1">
              <span className="font-medium">{c.titulo}</span>
              <span className="ml-2 text-texto-suave tabular-nums">
                {c.linhas.toLocaleString("pt-BR")} linhas · cerca de{" "}
                {formatarTamanho(c.bytes_estimados)}
              </span>
              <span className="block text-xs text-texto-suave">{c.descricao}</span>
              {!c.permitida && (
                <span className="block text-xs text-atencao">
                  Você não tem permissão para esta camada.
                </span>
              )}
              {c.id === "edificacoes" && c.linhas > 0 && (
                <span role="note" className="block text-xs text-atencao">
                  Camada pesada: {c.linhas.toLocaleString("pt-BR")} contornos (cerca de{" "}
                  {formatarTamanho(c.bytes_estimados)}). O pacote vai para a fila e pode levar
                  alguns minutos. Só entram as edificações do recorte.
                </span>
              )}
            </span>
          </label>
        </li>
      ))}
    </ul>
  );
}

function LinhaDoHistorico({ pacote }: { pacote: Pacote }) {
  const estado = ESTADO_PACOTE[pacote.estado] ?? ESTADO_PACOTE.pendente!;
  const camadas = (pacote.camadas as string[]).map((c) => ROTULO_CAMADA[c] ?? c).join(", ");
  return (
    <li className="rounded-md border border-borda px-3 py-2 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium">{pacote.recorte_descricao}</span>
        <Selo tom={estado.tom}>{estado.rotulo}</Selo>
        {pacote.sintetico && <Selo tom="atencao">Dados sintéticos</Selo>}
      </div>
      <p className="text-xs text-texto-suave">
        Pedido em {formatarDataHora(pacote.criado_em)} ·{" "}
        {ROTULOS_CONTAGEM[pacote.contagem as Contagem] ?? pacote.contagem} · {camadas}
      </p>
      {pacoteEmAndamento(pacote) && (
        <div role="status" className="mt-1.5 flex flex-col gap-1">
          <span>{descreverAndamento(pacote)}</span>
          <progress
            className="h-2 w-full max-w-64"
            aria-label="Andamento do pacote"
            value={pacote.camadas_prontas}
            max={pacote.camadas_total || 1}
          />
        </div>
      )}
      {pacote.estado === "falhou" && (
        <p role="alert" className="mt-1 text-perigo">
          {pacote.erro || "Não foi possível gerar o pacote."}
        </p>
      )}
      {pacote.estado === "expirado" && (
        <p className="mt-1 text-xs text-texto-suave">
          O arquivo expirou e foi apagado. Gere o pacote de novo.
        </p>
      )}
      {pacote.url_download && (
        <div className="mt-1.5 flex flex-wrap items-center gap-2">
          <Botao asChild tamanho="pequeno" variante="secundario">
            <a href={pacote.url_download} download={pacote.nome_arquivo}>
              Baixar {pacote.nome_arquivo}
              {pacote.tamanho_bytes ? ` (${formatarTamanho(pacote.tamanho_bytes)})` : ""}
            </a>
          </Botao>
          {pacote.expira_em && (
            <span className="text-xs text-texto-suave">
              Disponível até {formatarDataHora(pacote.expira_em)}
            </span>
          )}
        </div>
      )}
    </li>
  );
}

/**
 * "Pacote para pesquisa": dados reprodutíveis e citáveis (GeoPackage, CSV, dicionário, fontes e
 * metadados) para analisar em R, Python ou QGIS. O recorte e a contagem escolhidos valem para o
 * pacote inteiro; a API aplica o escopo territorial e a permissão de exportação.
 */
export function PacotePesquisa({
  area,
  contagemInicial,
}: {
  /** Área desenhada no mapa e levada à URL; sem ela, a opção não aparece. */
  area: PoligonoGeoJson | null;
  contagemInicial: Contagem;
}) {
  const eu = useUsuario();
  const cliente = useQueryClient();
  const idBusca = useId();
  const [tipo, setTipo] = useState<TipoRecorte>(area ? "area" : "cidade");
  const [busca, setBusca] = useState("");
  const [bairrosEscolhidos, setBairrosEscolhidos] = useState<string[]>([]);
  const [contagem, setContagem] = useState<Contagem>(contagemInicial);
  const [camadas, setCamadas] = useState<Set<string>>(new Set(CAMADAS_PADRAO));
  const bairros = useTerritoriosListar({ tipo: "bairro", tamanho: 500 });
  const listaDeBairros = useMemo(
    () => (bairros.data?.data.results ?? []).map((b) => ({ id: b.id, nome: b.nome })),
    [bairros.data],
  );
  const visiveis = filtrarBairros(listaDeBairros, busca);

  const recorte: RecorteEscolhido =
    tipo === "area" && area
      ? { tipo: "area", geometria: area }
      : tipo === "bairros"
        ? { tipo: "bairros", bairros: bairrosEscolhidos }
        : { tipo: "cidade" };
  const valido = recorteValido(recorte);

  const estimativa = useExportacoesPacoteEstimativa<ErroApi>();
  const { mutate: estimar } = estimativa;
  const chave = JSON.stringify({ recorte, contagem });
  useEffect(() => {
    if (valido) estimar({ data: corpoDoPedido(recorte, contagem) });
    // `chave` resume o recorte e a contagem.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chave, valido, estimar]);

  const criar = useExportacoesPacoteCriar<ErroApi>({
    mutation: {
      onSuccess: () =>
        cliente.invalidateQueries({ queryKey: getExportacoesPacotesListarQueryKey() }),
    },
  });
  const historico = useExportacoesPacotesListar({
    query: {
      refetchInterval: (consulta) => {
        const lista = consulta.state.data?.data as Pacote[] | undefined;
        return lista?.some(pacoteEmAndamento) ? INTERVALO_ANDAMENTO_MS : false;
      },
    },
  });

  const dadosEstimativa = valido ? estimativa.data?.data : undefined;
  const camadasDaEstimativa = dadosEstimativa?.camadas ?? [];
  const usadas = camadasDaEstimativa.filter((c) => camadas.has(c.id) && c.permitida);
  const linhas = usadas.reduce((s, c) => s + c.linhas, 0);
  const bytes = usadas.reduce((s, c) => s + c.bytes_estimados, 0);
  const alternarCamada = (id: string) =>
    setCamadas((atual) => {
      const novo = new Set(atual);
      if (!novo.delete(id)) novo.add(id);
      return novo;
    });
  const alternarBairro = (id: string) =>
    setBairrosEscolhidos((atual) =>
      atual.includes(id) ? atual.filter((x) => x !== id) : [...atual, id],
    );

  const gerar = () =>
    criar.mutate({
      data: corpoDoPedido(
        recorte,
        contagem,
        usadas.map((c) => c.id),
      ),
    });
  const pacotes = (historico.data?.data ?? []) as Pacote[];
  const aviso202 =
    criar.data?.status === 202
      ? "Pacote grande: está sendo gerado em segundo plano. Acompanhe o andamento abaixo."
      : null;

  return (
    <section
      id="pacote-pesquisa"
      aria-labelledby="titulo-pacote-pesquisa"
      className="mb-6 rounded-lg border border-borda bg-superficie p-4"
    >
      <h2 id="titulo-pacote-pesquisa" className="mb-1 flex items-center gap-2 font-semibold">
        <Package className="size-4" aria-hidden /> Pacote para pesquisa
      </h2>
      <p className="mb-3 text-sm text-texto-suave">
        Dados reprodutíveis e citáveis para R, Python ou QGIS: GeoPackage, um CSV por camada,
        dicionário de dados, fontes (com licença e como citar) e metadados com o hash de cada
        arquivo. Sem dados pessoais nem fotos, e só dentro do seu escopo territorial. Toda geração
        fica registrada na auditoria.
      </p>
      {eu.ambiente === "demonstracao" && (
        <p
          role="note"
          className="mb-3 rounded-md border border-atencao/40 bg-atencao-clara px-3 py-2 text-sm"
        >
          Ambiente de demonstração: árvores, ocorrências e detecções são sintéticas e o pacote avisa
          isso no LEIAME e nos metadados.
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <div className="flex flex-col gap-3">
          <fieldset className="flex flex-col gap-1.5">
            <legend className="mb-1 text-sm font-medium">Recorte</legend>
            {(
              [
                ["cidade", "Cidade (todo o seu escopo)"],
                ["bairros", "Bairros"],
                ...(area ? [["area", "Usar a área selecionada no mapa"]] : []),
              ] as [TipoRecorte, string][]
            ).map(([valor, rotulo]) => (
              <label key={valor} className="flex items-center gap-2 text-sm max-md:min-h-11">
                <input
                  type="radio"
                  name="recorte-pacote"
                  checked={tipo === valor}
                  onChange={() => setTipo(valor)}
                />
                {rotulo}
              </label>
            ))}
          </fieldset>

          {tipo === "bairros" && (
            <div className="flex flex-col gap-1.5">
              <label htmlFor={idBusca} className="text-sm font-medium">
                Buscar bairro
              </label>
              <Entrada
                id={idBusca}
                value={busca}
                onChange={(e) => setBusca(e.target.value)}
                placeholder="Nome do bairro"
              />
              <ul
                aria-label="Bairros"
                className="max-h-48 overflow-y-auto rounded-md border border-borda px-2 py-1"
              >
                {visiveis.map((b) => (
                  <li key={b.id}>
                    <label className="flex items-center gap-2 py-0.5 text-sm max-md:min-h-11">
                      <input
                        type="checkbox"
                        checked={bairrosEscolhidos.includes(b.id)}
                        onChange={() => alternarBairro(b.id)}
                      />
                      {b.nome}
                    </label>
                  </li>
                ))}
                {visiveis.length === 0 && (
                  <li className="py-1 text-sm text-texto-suave">Nenhum bairro encontrado.</li>
                )}
              </ul>
              <p role="status" className="text-xs text-texto-suave">
                {bairrosEscolhidos.length === 0
                  ? "Escolha ao menos um bairro."
                  : `${bairrosEscolhidos.length} ${bairrosEscolhidos.length === 1 ? "bairro escolhido" : "bairros escolhidos"}.`}
              </p>
            </div>
          )}

          <SeletorContagem valor={contagem} aoMudar={setContagem} />
        </div>

        <fieldset className="flex flex-col gap-1.5">
          <legend className="mb-1 text-sm font-medium">Camadas</legend>
          {!valido ? (
            <p className="text-sm text-texto-suave">
              Escolha o recorte para ver o tamanho de cada camada.
            </p>
          ) : estimativa.isError ? (
            <p role="alert" className="text-sm text-perigo">
              {estimativa.error.errosDeCampo.recorte?.[0] ??
                estimativa.error.errosDeCampo.geometria?.[0] ??
                estimativa.error.message}
            </p>
          ) : !dadosEstimativa ? (
            <Carregando linhas={3} rotulo="Estimando o tamanho das camadas…" />
          ) : (
            <>
              <Camadas
                camadas={camadasDaEstimativa}
                escolhidas={camadas}
                aoAlternar={alternarCamada}
              />
              <p role="status" className="text-sm">
                Total estimado: <strong>{linhas.toLocaleString("pt-BR")}</strong> linhas, cerca de{" "}
                <strong>{formatarTamanho(bytes)}</strong>.{" "}
                <span className="text-texto-suave">
                  A estimativa é aproximada; o tamanho real aparece no histórico.
                </span>
              </p>
            </>
          )}
        </fieldset>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <Botao
          onClick={gerar}
          disabled={!valido || !dadosEstimativa || usadas.length === 0 || criar.isPending}
        >
          {criar.isPending ? "Enviando…" : "Gerar pacote"}
        </Botao>
        {aviso202 && (
          <p role="status" className="text-sm text-texto-suave">
            {aviso202}
          </p>
        )}
        {criar.data?.status === 201 && (
          <p role="status" className="text-sm text-texto-suave">
            Pacote pronto: baixe abaixo.
          </p>
        )}
        {criar.isError && (
          <p role="alert" className="text-sm text-perigo">
            {criar.error.message}
          </p>
        )}
      </div>

      <h3 className="mt-5 mb-2 text-sm font-semibold">Seus pacotes</h3>
      {historico.isPending ? (
        <Carregando linhas={2} rotulo="Carregando seus pacotes…" />
      ) : pacotes.length === 0 ? (
        <p className="text-sm text-texto-suave">Você ainda não gerou nenhum pacote.</p>
      ) : (
        <ul aria-label="Seus pacotes" className="flex flex-col gap-2">
          {pacotes.map((p) => (
            <LinhaDoHistorico key={p.id} pacote={p} />
          ))}
        </ul>
      )}
      <p className="mt-3 text-xs text-texto-suave">
        Como abrir o pacote em Python e em R: <code>docs/pesquisa.md</code>. Os arquivos expiram em
        alguns dias.
      </p>
    </section>
  );
}
