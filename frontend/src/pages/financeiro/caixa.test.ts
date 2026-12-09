import { describe, expect, it } from "vitest";

import type { SemanaDoCaixa } from "../../services/caixa";
import { naoLidoHoje, pontosDoGrafico, textoDoMinimo } from "./caixa";

const semana = (n: number, inicio: string): SemanaDoCaixa => ({
  semana: n,
  inicio_semana: inicio,
  fim_semana: inicio,
  entrada_total: 10,
  saida_total: 5,
  fluxo_acumulado: 100 + n,
  fluxo_acumulado_conservador: 50 + n,
  saldo_projetado: 1000 + n,
  saldo_projetado_conservador: 900 + n,
  confianca: null,
});

const SEMANAS = [
  semana(0, "2026-12-07"),
  semana(1, "2026-12-14"),
  semana(2, "2026-12-21"),
  semana(3, "2026-12-28"),
];

describe("textoDoMinimo", () => {
  it("semana 0 fala de esta semana", () => {
    expect(textoDoMinimo(0, SEMANAS)).toBe(
      "Esta semana já fica abaixo do mínimo no cenário pessimista",
    );
  });
  it("semana futura traz o DD/MM do início", () => {
    expect(textoDoMinimo(3, SEMANAS)).toBe(
      "A semana de 28/12 fica abaixo do mínimo no cenário pessimista",
    );
  });
  it("nulo não tem aviso", () => {
    expect(textoDoMinimo(null, SEMANAS)).toBeNull();
  });
});

describe("naoLidoHoje", () => {
  const agora = new Date("2026-12-09T04:00:00Z");
  it("compara o dia em Brasília", () => {
    expect(naoLidoHoje("2026-12-09T02:30:00Z", agora)).toBe(true);
  });
  it("nunca lido conta como não lido", () => {
    expect(naoLidoHoje(null, agora)).toBe(true);
  });
  it("mesmo dia em Brasília", () => {
    expect(naoLidoHoje("2026-12-09T03:30:00Z", agora)).toBe(false);
  });
});

describe("pontosDoGrafico", () => {
  it("com saldo usa os saldos projetados", () => {
    expect(pontosDoGrafico(SEMANAS.slice(0, 1), true)).toEqual([
      { rotulo: "07/12", provavel: 1000, pessimista: 900 },
    ]);
  });
  it("sem saldo usa o fluxo acumulado", () => {
    expect(pontosDoGrafico(SEMANAS.slice(1, 2), false)).toEqual([
      { rotulo: "14/12", provavel: 101, pessimista: 51 },
    ]);
  });
  it("saldo projetado nulo fica nulo (lacuna no gráfico)", () => {
    const s = {
      ...SEMANAS[0],
      saldo_projetado: null,
      saldo_projetado_conservador: null,
    };
    expect(pontosDoGrafico([s], true)).toEqual([
      { rotulo: "07/12", provavel: null, pessimista: null },
    ]);
  });
});
