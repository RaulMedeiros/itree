import type { Pacote, PacoteEntradaRequest } from "@itree/api-client";
import type { Contagem } from "@itree/domain";

import type { PoligonoGeoJson } from "../../mapa/desenho";

/** Camadas que o pacote traz quando a pessoa não escolhe (as mesmas da API). */
export const CAMADAS_PADRAO = ["arvores", "bairros", "areas_verdes"] as const;

/** De quanto em quanto tempo o histórico é consultado de novo enquanto há pacote sendo gerado. */
export const INTERVALO_ANDAMENTO_MS = 2000;

export const ROTULO_CAMADA: Record<string, string> = {
  arvores: "Árvores",
  bairros: "Bairros e indicadores",
  areas_verdes: "Áreas verdes",
  ocorrencias: "Ocorrências",
  deteccoes: "Detecções (observações)",
  edificacoes: "Edificações",
  iluminacao: "Iluminação pública",
};

export type RecorteEscolhido =
  | { tipo: "cidade" }
  | { tipo: "bairros"; bairros: string[] }
  | { tipo: "area"; geometria: PoligonoGeoJson };

export function corpoDoPedido(
  recorte: RecorteEscolhido,
  contagem: Contagem,
  camadas?: string[],
): PacoteEntradaRequest {
  return {
    recorte: recorte as PacoteEntradaRequest["recorte"],
    contagem,
    ...(camadas ? { camadas: camadas as PacoteEntradaRequest["camadas"] } : {}),
  };
}

/** O recorte tem o que a API exige (bairro escolhido, área desenhada). */
export function recorteValido(recorte: RecorteEscolhido): boolean {
  if (recorte.tipo === "bairros") return recorte.bairros.length > 0;
  return true;
}

/** "850 KB", "12,3 MB": tamanho aproximado para a pessoa decidir antes de gerar. */
export function formatarTamanho(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  const unidades = ["KB", "MB", "GB"];
  let valor = bytes / 1024;
  let i = 0;
  while (valor >= 1024 && i < unidades.length - 1) {
    valor /= 1024;
    i++;
  }
  const casas = valor >= 100 || i === 0 ? 0 : 1;
  return `${valor.toLocaleString("pt-BR", { maximumFractionDigits: casas })} ${unidades[i]}`;
}

export function pacoteEmAndamento(pacote: Pick<Pacote, "estado">): boolean {
  return pacote.estado === "pendente" || pacote.estado === "em_andamento";
}

export const ESTADO_PACOTE: Record<
  string,
  { rotulo: string; tom: "neutro" | "info" | "sucesso" | "perigo" }
> = {
  pendente: { rotulo: "Na fila", tom: "neutro" },
  em_andamento: { rotulo: "Gerando", tom: "info" },
  concluido: { rotulo: "Pronto", tom: "sucesso" },
  falhou: { rotulo: "Falhou", tom: "perigo" },
  expirado: { rotulo: "Expirado", tom: "neutro" },
};

/** Texto de andamento: a etapa e quantas camadas já foram gravadas. */
export function descreverAndamento(
  pacote: Pick<Pacote, "estado" | "etapa" | "camadas_prontas" | "camadas_total">,
): string {
  if (pacote.estado === "pendente") return "Na fila: começa assim que houver um processador livre.";
  const etapa = pacote.etapa || "Preparando";
  return `${etapa}: ${pacote.camadas_prontas} de ${pacote.camadas_total} camadas prontas.`;
}

/** Baixa o arquivo da URL assinada pelo navegador (sem trocar de página). */
export function baixarDaUrl(url: string, nome: string): void {
  const a = document.createElement("a");
  a.href = url;
  a.download = nome;
  a.rel = "noopener";
  a.click();
}
