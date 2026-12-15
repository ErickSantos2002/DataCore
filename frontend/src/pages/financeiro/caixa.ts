import type {
  LancamentoDoMes,
  MesPeloBanco,
  SemanaDoCaixa,
  SemanaPeloBanco,
  ViesDaProjecao,
} from "../../services/caixa";
import { diaEMes, diaLocal } from "../../lib/datas";
import { MESES } from "./financeiro";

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
  /** Quantas semanas completas entraram na média (0 a 4). */
  anteriores: number;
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
    return {
      ultima,
      media: null,
      corrente: corrente ?? null,
      anteriores: anteriores.length,
    };
  }
  const media = {} as Record<CampoDaSemana, number>;
  for (const campo of CAMPOS_DA_SEMANA) {
    const soma = anteriores.reduce((t, s) => t + (s[campo] ?? 0), 0);
    media[campo] = soma / anteriores.length;
  }
  return {
    ultima,
    media,
    corrente: corrente ?? null,
    anteriores: anteriores.length,
  };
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

export interface PontoDoMes {
  rotulo: string;
  // null = mês sem resultado: o Recharts deixa a lacuna em vez de uma barra
  // em zero, que diria "fechou no zero" quando na verdade falta dado.
  banco: number | null;
  papel: number | null;
}

/** "2026-11-01" -> "Nov/26", sem passar por Date (sem deslocar de fuso). */
function rotuloDoMesCurto(mes: string): string {
  const [ano, m] = mes.split("-");
  return `${MESES[Number(m) - 1]}/${ano.slice(2)}`;
}

/** Só meses completos, os últimos 12, do mais antigo ao mais novo. */
export function pontosDoMes(meses: MesPeloBanco[]): PontoDoMes[] {
  return meses
    .filter((m) => m.mes_completo === true)
    .sort((a, b) => a.mes.localeCompare(b.mes))
    .slice(-12)
    .map((m) => ({
      rotulo: rotuloDoMesCurto(m.mes),
      banco: m.resultado_caixa ?? null,
      papel: m.resultado_papel_sem_cmv ?? null,
    }));
}

/** Percentual inteiro de uma fração (0,81 -> "81%"); sem dado, "—". */
export function percentualInteiro(fracao: number | null): string {
  return fracao === null ? "—" : `${Math.round(fracao * 100)}%`;
}

const ROTULO_DA_CONFIANCA: Record<string, string> = {
  alta: "Alta",
  media: "Média",
  baixa: "Baixa",
};

/** Confiança da semana como vem do banco (`alta|media|baixa`) em texto de tela. */
export function rotuloDaConfianca(confianca: string | null): string {
  if (confianca === null) return "—";
  return ROTULO_DA_CONFIANCA[confianca] ?? confianca;
}

export interface PontoDoLancamento {
  rotulo: string;
  pct: number | null;
  /** Dentro do corte da lista "Lançar no Tiny" (vem da API). */
  naLista: boolean;
  /** Mês corrente: ainda vai mudar. */
  parcial: boolean;
}

/**
 * O % sem conta no Tiny de cada mês, do mais antigo ao mais novo, com o que
 * o gráfico precisa para atenuar o mês fora do corte e marcar o corrente.
 */
export function pontosDoLancamento(
  meses: LancamentoDoMes[],
  hoje: Date = new Date(),
): PontoDoLancamento[] {
  const corrente = `${diaLocal(hoje).slice(0, 7)}-01`;
  return [...meses]
    .sort((a, b) => a.mes.localeCompare(b.mes))
    .map((m) => ({
      rotulo: rotuloDoMesCurto(m.mes),
      pct: m.pct_sem_tiny,
      naLista: m.na_lista,
      parcial: m.mes.slice(0, 10) === corrente,
    }));
}

function trechoDoVies(fracao: number, lado: string): string {
  const sentido = fracao >= 0 ? "para mais" : "para menos";
  return `${Math.round(Math.abs(fracao) * 100)}% ${sentido} ${lado}`;
}

/** A linha embaixo do gráfico: quanto a projeção errou no backtest. Sem viés, sem linha. */
export function textoDoVies(
  vies: ViesDaProjecao | null | undefined,
): string | null {
  if (!vies) return null;
  const partes = [
    vies.entrada !== null ? trechoDoVies(vies.entrada, "na entrada") : null,
    vies.saida !== null ? trechoDoVies(vies.saida, "na saída") : null,
  ].filter((p): p is string => p !== null);
  if (partes.length === 0) return null;
  return `Nos testes com o passado, a projeção errou em média ${partes.join(" e ")} (acumulado de até 13 semanas).`;
}
