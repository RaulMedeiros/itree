/**
 * Data de plantio da árvore. A data guardada é sempre o início do período (2019 → 2019-01-01),
 * e a precisão diz como lê-la: "plantada em 2019" (e não em 1º de janeiro de 2019).
 */

export const PRECISOES_DATA_PLANTIO = [
  { id: "dia", rotulo: "Dia exato" },
  { id: "mes", rotulo: "Só o mês" },
  { id: "ano", rotulo: "Só o ano" },
  { id: "estimada", rotulo: "Estimada (ano aproximado)" },
] as const;

export type PrecisaoDataPlantio = (typeof PRECISOES_DATA_PLANTIO)[number]["id"];

/** "05/03/2019", "03/2019", "2019" ou "c. 2019" (estimada); vazio sem data. */
export function textoDataPlantio(
  data: string | null | undefined,
  precisao: string | null | undefined,
): string {
  if (!data) return "";
  const [ano, mes, dia] = data.split("-");
  if (!ano || !mes || !dia) return "";
  if (precisao === "mes") return `${mes}/${ano}`;
  if (precisao === "ano") return ano;
  if (precisao === "estimada") return `c. ${ano}`;
  return `${dia}/${mes}/${ano}`;
}

/** Frase da ficha: "Plantada em 2019", "Plantada em 03/2019", "Plantada por volta de 2019". */
export function fraseDataPlantio(
  data: string | null | undefined,
  precisao: string | null | undefined,
): string {
  const texto = textoDataPlantio(data, precisao);
  if (!texto) return "";
  if (precisao === "estimada") return `Plantada por volta de ${texto.replace("c. ", "")}`;
  return `Plantada em ${texto}`;
}

export interface DataInterpretada {
  /** AAAA-MM-DD: o início do período informado. */
  data: string;
  precisao: Exclude<PrecisaoDataPlantio, "estimada">;
}

const doisDigitos = (n: number) => String(n).padStart(2, "0");

/**
 * Lê "dd/mm/aaaa", "aaaa-mm-dd", "mm/aaaa" ou "aaaa" (o formato define a precisão), como a
 * importação. Devolve `null` para texto fora desses formatos, data impossível ou no futuro.
 */
export function interpretarDataPlantio(texto: string, hoje = new Date()): DataInterpretada | null {
  const t = texto.trim();
  let ano: number, mes: number, dia: number;
  let precisao: DataInterpretada["precisao"];
  let m: RegExpMatchArray | null;
  if ((m = t.match(/^(\d{1,2})\/(\d{1,2})\/(\d{4})$/))) {
    [dia, mes, ano, precisao] = [Number(m[1]), Number(m[2]), Number(m[3]), "dia"];
  } else if ((m = t.match(/^(\d{4})-(\d{1,2})-(\d{1,2})$/))) {
    [ano, mes, dia, precisao] = [Number(m[1]), Number(m[2]), Number(m[3]), "dia"];
  } else if ((m = t.match(/^(\d{1,2})\/(\d{4})$/))) {
    [mes, ano, dia, precisao] = [Number(m[1]), Number(m[2]), 1, "mes"];
  } else if ((m = t.match(/^(\d{4})$/))) {
    [ano, mes, dia, precisao] = [Number(m[1]), 1, 1, "ano"];
  } else {
    return null;
  }
  const d = new Date(ano, mes - 1, dia);
  if (d.getFullYear() !== ano || d.getMonth() !== mes - 1 || d.getDate() !== dia) return null;
  if (ano < 1800 || d > hoje) return null;
  return { data: `${ano}-${doisDigitos(mes)}-${doisDigitos(dia)}`, precisao };
}
