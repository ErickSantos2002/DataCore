import type { ItemParaLancar, Prioridade } from "../../services/lancarNoTiny";
import type { ItemRecebido } from "../../services/recebidoSemConta";

/**
 * A conta pura do bloco "Lançar no Tiny": semanas do seletor e os textos das células.
 * A chamada de rede mora em `services/lancarNoTiny.ts`.
 */

/** A lista começa em out/2026 (o corte da API): semana anterior a essa não tem o que mostrar. */
const PRIMEIRA_SEMANA = "2026-09-28";

const doisDigitos = (n: number) => String(n).padStart(2, "0");

/**
 * As segundas-feiras de hoje para trás, até a semana de 01/10/2026: `{ value: "2026-12-07",
 * label: "Semana de 07/12" }`. Monta pelos campos locais do `Date` — `toISOString` daria o
 * dia em UTC, um a menos depois das 21h em Brasília.
 */
export function semanasDaLista(hoje: Date): { value: string; label: string }[] {
  const dia = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate());
  dia.setDate(dia.getDate() - ((dia.getDay() + 6) % 7));
  const semanas: { value: string; label: string }[] = [];
  for (;;) {
    const value = `${dia.getFullYear()}-${doisDigitos(dia.getMonth() + 1)}-${doisDigitos(dia.getDate())}`;
    if (value < PRIMEIRA_SEMANA) break;
    semanas.push({
      value,
      label: `Semana de ${doisDigitos(dia.getDate())}/${doisDigitos(dia.getMonth() + 1)}`,
    });
    dia.setDate(dia.getDate() - 7);
  }
  return semanas;
}

/** "08/12 13:15", no horário de Brasília qualquer que seja o fuso da máquina. */
export function diaEHora(iso: string | Date): string {
  const partes = new Intl.DateTimeFormat("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Sao_Paulo",
  }).formatToParts(new Date(iso));
  const p = (tipo: string) => partes.find((x) => x.type === tipo)?.value ?? "";
  return `${p("day")}/${p("month")} ${p("hour")}:${p("minute")}`;
}

/** "07/12" no horário de Brasília — um instante de 01h UTC ainda é o dia anterior lá. */
export function diaEMesDeBrasilia(iso: string): string {
  return diaEHora(iso).slice(0, 5);
}

const NATUREZAS: Record<string, string> = {
  fornecedor: "Fornecedor",
  imposto: "Imposto",
  folha: "Folha",
  cartao: "Cartão",
  importacao: "Importação",
  outros: "Outros",
  cliente: "Cliente",
};

/**
 * "Sugestão: 3.7 Prestador PJ (80%)" quando há categoria sugerida; senão, a natureza.
 * O código da categoria vem como "3.7 - Prestador PJ" do plano de contas; na célula o
 * traço só ocupa espaço.
 */
export function sugestaoOuNatureza(item: ItemParaLancar | ItemRecebido): string {
  if (item.categoria_sugerida) {
    const categoria = item.categoria_sugerida.replace(" - ", " ");
    const peso = item.categoria_sugerida_peso;
    return peso === null
      ? `Sugestão: ${categoria}`
      : `Sugestão: ${categoria} (${Math.round(peso)}%)`;
  }
  return rotuloDaNatureza(item.natureza);
}

/** "cartao" -> "Cartão"; natureza fora da lista volta como veio. */
export function rotuloDaNatureza(natureza: string): string {
  return NATUREZAS[natureza] ?? natureza;
}

export const ROTULO_DA_PRIORIDADE: Record<Prioridade, string> = {
  alta: "Alta",
  media: "Média",
  baixa: "Baixa",
};
