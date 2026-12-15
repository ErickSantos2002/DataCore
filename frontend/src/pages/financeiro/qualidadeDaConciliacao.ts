import type {
  BaixasDaSemana,
  LadoDaRodada,
  QualidadeAoLongoDoTempo,
} from "../../services/conciliacao";
import { segundaDaSemana } from "../inadimplencia/pagosNoBanco";

/** A série da confiabilidade, semana a semana: a última rodada da semana e as baixas dela. */
export interface SemanaDaQualidade {
  semana: string; // segunda-feira, "AAAA-MM-DD"
  entrada: string; // % do valor que entrou casado na última rodada da semana
  saida: string;
  baixas: Omit<BaixasDaSemana, "semana"> | null;
}

/** "AAAA-MM-DD" do instante no calendário de São Paulo, qualquer que seja o fuso da máquina. */
function diaDeSaoPaulo(iso: string): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Sao_Paulo",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date(iso));
}

function percentualDoValor(lado: LadoDaRodada | null): string {
  if (!lado || !lado.valor) return "—";
  return `${Math.round((lado.valor_casado / lado.valor) * 100)}%`;
}

/** Junta rodadas e baixas por semana; a semana mais recente primeiro. */
export function semanasDaQualidade(
  dados: QualidadeAoLongoDoTempo,
): SemanaDaQualidade[] {
  const porSemana = new Map<string, SemanaDaQualidade>();
  const vazia = (semana: string): SemanaDaQualidade => ({
    semana,
    entrada: "—",
    saida: "—",
    baixas: null,
  });
  // as rodadas vêm em ordem: a última de cada semana sobrescreve as anteriores
  for (const r of dados.rodadas) {
    const semana = segundaDaSemana(diaDeSaoPaulo(r.iniciada_em));
    porSemana.set(semana, {
      ...(porSemana.get(semana) ?? vazia(semana)),
      entrada: percentualDoValor(r.receber),
      saida: percentualDoValor(r.pagar),
    });
  }
  for (const { semana, ...baixas } of dados.baixas) {
    porSemana.set(semana, {
      ...(porSemana.get(semana) ?? vazia(semana)),
      baixas,
    });
  }
  return [...porSemana.values()].sort((a, b) =>
    b.semana.localeCompare(a.semana),
  );
}
