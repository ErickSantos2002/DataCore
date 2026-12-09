import type { SemanaDoCaixa } from "../../services/caixa";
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
