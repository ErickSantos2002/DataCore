import { describe, expect, it } from "vitest";

import type {
  LancamentoDoMes,
  MesPeloBanco,
  SemanaDoCaixa,
  SemanaPeloBanco,
} from "../../services/caixa";
import {
  textoDoVies,
  comparacaoDaSemana,
  naoLidoHoje,
  pontosDoGrafico,
  pontosDoLancamento,
  pontosDoMes,
  textoDoMinimo,
  variacaoPercentual,
} from "./caixa";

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

const pelaSemana = (
  inicio: string,
  completa: boolean,
  entradas: number,
): SemanaPeloBanco =>
  ({
    semana: inicio,
    semana_completa: completa,
    entradas_clientes: entradas,
    saidas_operacionais: -entradas,
    impostos: 0,
    amortizacao_de_divida: 0,
    importacao: 0,
    dividendos: 0,
    variacao_extrato: entradas,
  }) as SemanaPeloBanco;

describe("comparacaoDaSemana", () => {
  const seis = [
    pelaSemana("2026-11-09", true, 50),
    pelaSemana("2026-12-07", false, 999),
    pelaSemana("2026-11-16", true, 40),
    pelaSemana("2026-11-30", true, 100),
    pelaSemana("2026-11-23", true, 20),
    pelaSemana("2026-11-02", true, 30),
  ];

  it("última completa, média das 4 anteriores e a corrente", () => {
    const r = comparacaoDaSemana(seis);
    expect(r.ultima?.semana).toBe("2026-11-30");
    expect(r.corrente?.semana).toBe("2026-12-07");
    expect(r.media?.entradas_clientes).toBe((20 + 40 + 50 + 30) / 4);
    expect(r.anteriores).toBe(4);
  });

  it("com 2 completas, a média é de 1", () => {
    const r = comparacaoDaSemana([
      pelaSemana("2026-11-23", true, 20),
      pelaSemana("2026-11-30", true, 100),
    ]);
    expect(r.media?.entradas_clientes).toBe(20);
    expect(r.anteriores).toBe(1);
  });

  it("com 1 completa, sem média", () => {
    const r = comparacaoDaSemana([pelaSemana("2026-11-30", true, 100)]);
    expect(r.ultima?.semana).toBe("2026-11-30");
    expect(r.media).toBeNull();
    expect(r.anteriores).toBe(0);
  });
});

describe("variacaoPercentual", () => {
  it("calcula e trata média zero", () => {
    expect(variacaoPercentual(110, 100)).toBe(10);
    expect(variacaoPercentual(5, 0)).toBeNull();
  });
});

describe("pontosDoMes", () => {
  const mes = (n: number, completo: boolean): MesPeloBanco =>
    ({
      mes: `${2025 + Math.floor(n / 12)}-${String((n % 12) + 1).padStart(2, "0")}-01`,
      mes_completo: completo,
      resultado_caixa: n * 10,
      resultado_papel_sem_cmv: n * 5,
    }) as MesPeloBanco;

  it("so meses completos, ultimos 12, em ordem cronologica", () => {
    // 13 meses, do mais novo (jan/2026 = n 12, incompleto) para tras
    const meses = Array.from({ length: 13 }, (_, i) => mes(12 - i, i !== 0));
    const pontos = pontosDoMes(meses);
    expect(pontos).toHaveLength(12);
    expect(pontos[0]).toEqual({ rotulo: "Jan/25", banco: 0, papel: 0 });
    expect(pontos[11]).toEqual({ rotulo: "Dez/25", banco: 110, papel: 55 });
  });

  it("mes sem resultado vira null (lacuna), nao zero", () => {
    const m = {
      ...mes(0, true),
      resultado_caixa: null,
      resultado_papel_sem_cmv: null,
    } as MesPeloBanco;
    expect(pontosDoMes([m])[0]).toEqual({
      rotulo: "Jan/25",
      banco: null,
      papel: null,
    });
  });
});

describe("pontosDoLancamento", () => {
  const mes = (m: string, pct: number | null): LancamentoDoMes => ({
    mes: m,
    valor_total: 1000,
    valor_sem_tiny: 100,
    pct_sem_tiny: pct,
    na_lista: m >= "2026-10-01",
  });

  const HOJE = new Date(2026, 11, 9, 12);

  it("em ordem cronológica, rótulo curto, sem dado vira lacuna", () => {
    expect(
      pontosDoLancamento(
        [mes("2026-11-01", 97.6), mes("2026-10-01", null)],
        HOJE,
      ),
    ).toEqual([
      { rotulo: "Out/26", pct: null, naLista: true, parcial: false },
      { rotulo: "Nov/26", pct: 97.6, naLista: true, parcial: false },
    ]);
  });

  it("marca o mês fora do corte e o mês corrente como parcial", () => {
    expect(
      pontosDoLancamento(
        [mes("2026-12-01", 40), mes("2026-09-01", 50)],
        HOJE,
      ),
    ).toEqual([
      { rotulo: "Set/26", pct: 50, naLista: false, parcial: false },
      { rotulo: "Dez/26", pct: 40, naLista: true, parcial: true },
    ]);
  });
});

describe("textoDoVies", () => {
  it("entrada e saída, com o sentido do erro", () => {
    expect(
      textoDoVies({ entrada: 0.061, saida: -0.103, origens_entrada: 10, origens_saida: 7 }),
    ).toBe(
      "Nos testes com o passado, a projeção errou em média 6% para mais na entrada e 10% para menos na saída (acumulado de até 13 semanas).",
    );
  });

  it("só um lado, ou nenhum", () => {
    expect(
      textoDoVies({ entrada: -0.02, saida: null, origens_entrada: 3, origens_saida: 0 }),
    ).toBe(
      "Nos testes com o passado, a projeção errou em média 2% para menos na entrada (acumulado de até 13 semanas).",
    );
    expect(
      textoDoVies({ entrada: null, saida: null, origens_entrada: 0, origens_saida: 0 }),
    ).toBeNull();
    expect(textoDoVies(null)).toBeNull();
    expect(textoDoVies(undefined)).toBeNull();
  });
});
