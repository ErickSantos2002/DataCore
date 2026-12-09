import type { SemanaDoCaixa, SemanaPeloBanco } from "../../services/caixa";
import { diaEMes } from "../../lib/datas";

/** Frase do aviso da primeira semana abaixo do mínimo; sem semana, sem aviso. */
export function textoDoMinimo(
  semana: number | null,
  semanas: SemanaDoCaixa[],
): string | null {
  if (semana === null) return null;
  if (semana === 0) {
    return "Esta semana já fica abaixo do mínimo no cenário pessimista";
  }
  const alvo = semanas.find((s) => s.semana === semana);
  const dia = alvo ? diaEMes(alvo.inicio_semana) : "—";
  return `A semana de ${dia} fica abaixo do mínimo no cenário pessimista`;
}

const diaDeBrasilia = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Sao_Paulo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Banco nunca lido, ou lido num dia (em Brasília) anterior ao de hoje. */
export function naoLidoHoje(atualizadoEm: string | null, agora: Date): boolean {
  if (!atualizadoEm) return true;
  return (
    diaDeBrasilia.format(new Date(atualizadoEm)) !== diaDeBrasilia.format(agora)
  );
}

export interface PontoDoCaixa {
  rotulo: string;
  provavel: number | null;
  pessimista: number | null;
}

/** Com saldo, o gráfico traça o saldo projetado; sem saldo, só o fluxo somado. */
export function pontosDoGrafico(
  semanas: SemanaDoCaixa[],
  comSaldo: boolean,
): PontoDoCaixa[] {
  return semanas.map((s) => ({
    rotulo: diaEMes(s.inicio_semana),
    provavel: comSaldo ? s.saldo_projetado : s.fluxo_acumulado,
    pessimista: comSaldo
      ? s.saldo_projetado_conservador
      : s.fluxo_acumulado_conservador,
  }));
}

export type CampoDaSemana =
  | "entradas_clientes"
  | "saidas_operacionais"
  | "impostos"
  | "amortizacao_de_divida"
  | "importacao"
  | "dividendos"
  | "variacao_extrato";

export const CAMPOS_DA_SEMANA: CampoDaSemana[] = [
  "entradas_clientes",
  "saidas_operacionais",
  "impostos",
  "amortizacao_de_divida",
  "importacao",
  "dividendos",
  "variacao_extrato",
];

export interface ComparacaoDaSemana {
  ultima: SemanaPeloBanco | null;
  media: Record<CampoDaSemana, number> | null;
  corrente: SemanaPeloBanco | null;
}

/**
 * A última semana completa contra a média das até 4 completas anteriores.
 * A semana incompleta (a corrente) fica de fora da média. Sem anteriores, sem média.
 */
export function comparacaoDaSemana(
  semanas: SemanaPeloBanco[],
): ComparacaoDaSemana {
  const maisNovaPrimeiro = [...semanas].sort((a, b) =>
    b.semana.localeCompare(a.semana),
  );
  const completas = maisNovaPrimeiro.filter((s) => s.semana_completa === true);
  const corrente = maisNovaPrimeiro.find((s) => s.semana_completa !== true);
  const ultima = completas[0] ?? null;
  const anteriores = completas.slice(1, 5);
  if (!ultima || anteriores.length === 0) {
    return { ultima, media: null, corrente: corrente ?? null };
  }
  const media = {} as Record<CampoDaSemana, number>;
  for (const campo of CAMPOS_DA_SEMANA) {
    const soma = anteriores.reduce((t, s) => t + (s[campo] ?? 0), 0);
    media[campo] = soma / anteriores.length;
  }
  return { ultima, media, corrente: corrente ?? null };
}

/** Quanto a semana ficou acima (ou abaixo) da média, em %; média zero não compara. */
export function variacaoPercentual(
  atual: number,
  media: number,
): number | null {
  if (media === 0) return null;
  return ((atual - media) / Math.abs(media)) * 100;
}

/** "+10%" / "-5%": sinal sempre, inteiro; sem comparação, "—". */
export function textoDaVariacao(v: number | null): string {
  if (v === null) return "—";
  const inteiro = Math.round(v);
  return `${inteiro > 0 ? "+" : ""}${inteiro}%`;
}
