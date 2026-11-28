import type { LinhaMudanca } from "@itree/api-client";

/** Quantos bairros entram no gráfico de barras divergentes. */
export const BAIRROS_NO_GRAFICO = 20;

/** Os bairros de maior movimento (ganhos + perdas), na ordem em que a API os entrega. */
export function maiorMovimento(bairros: LinhaMudanca[], n = BAIRROS_NO_GRAFICO): LinhaMudanca[] {
  return [...bairros]
    .sort((a, b) => b.movimento - a.movimento || a.nome.localeCompare(b.nome, "pt-BR"))
    .slice(0, n);
}

/** Saldo com sinal explícito: "+12", "−3" (menos tipográfico) ou "0". */
export function textoSaldo(saldo: number): string {
  const n = Math.abs(saldo).toLocaleString("pt-BR");
  if (saldo > 0) return `+${n}`;
  if (saldo < 0) return `−${n}`;
  return "0";
}

/** Colunas da tabela e do CSV, na mesma ordem. */
export const COLUNAS_MUDANCAS: { chave: keyof LinhaMudanca; rotulo: string }[] = [
  { chave: "nome", rotulo: "Bairro" },
  { chave: "plantadas", rotulo: "Plantadas (data de plantio)" },
  { chave: "novas_cadastro", rotulo: "Novas no cadastro e importação" },
  { chave: "novas_deteccao", rotulo: "Novas por detecção automática" },
  { chave: "ganhos", rotulo: "Ganhos" },
  { chave: "removidas", rotulo: "Removidas (confirmadas)" },
  { chave: "mortas", rotulo: "Aparentemente mortas (confirmadas)" },
  { chave: "perdas", rotulo: "Perdas" },
  { chave: "saldo", rotulo: "Saldo" },
  { chave: "possiveis_remocoes", rotulo: "Possíveis remoções da detecção (a revisar)" },
  { chave: "pontos_berco_vazio", rotulo: "Pontos de plantio: berço vazio" },
  { chave: "pontos_toco", rotulo: "Pontos de plantio: toco" },
  { chave: "mudas_urbfor", rotulo: "Mudas plantadas (URBFOR)" },
];
