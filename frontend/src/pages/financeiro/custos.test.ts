import { describe, expect, it } from "vitest";

import {
  faixaDeNumeros,
  rotuloDaCategoria,
  rotuloDaOrigem,
  rotuloDoTipoDeCusto,
  taxaLegivel,
} from "./custos";

describe("rótulos", () => {
  it("origem da dívida", () => {
    expect(rotuloDaOrigem("pluggy")).toBe("Banco (Pluggy)");
    expect(rotuloDaOrigem("tiny_parcelamento")).toBe("Parcelamento no Tiny");
    expect(rotuloDaOrigem("extrato_giro")).toBe("Giro pelo extrato");
    expect(rotuloDaOrigem("outra")).toBe("outra");
  });

  it("tipo de custo bancário", () => {
    expect(rotuloDoTipoDeCusto("tarifa_conta")).toBe("Tarifa da conta");
    expect(rotuloDoTipoDeCusto("tarifa_cartao")).toBe("Tarifa do cartão");
    expect(rotuloDoTipoDeCusto("juros")).toBe("Juros");
    expect(rotuloDoTipoDeCusto("iof")).toBe("IOF");
    expect(rotuloDoTipoDeCusto("iof_cartao")).toBe("IOF do cartão");
  });

  it("taxa legível", () => {
    expect(taxaLegivel(103, "CDI")).toBe("103% CDI");
    expect(taxaLegivel(null, "CDI")).toBe("—");
    expect(taxaLegivel(103, null)).toBe("—");
  });
});

describe("faixaDeNumeros", () => {
  const meses = Array.from({ length: 13 }, (_, i) => {
    const m = i + 1; // 2025-12 .. 2026-11
    const mes =
      m <= 1 ? "2025-12-01" : `2026-${String(m - 1).padStart(2, "0")}-01`;
    return { mes, banco: "B", tipo_custo: "juros", movimentos: 1, valor: 10 };
  });

  it("soma investimentos, giro pelo extrato, cartões e 12 meses de custo", () => {
    const f = faixaDeNumeros(
      {
        investimentos: [{ saldo: 100 }, { saldo: 50 }, { saldo: null }],
        dividas: [
          { origem: "extrato_giro", saldo: 30 },
          { origem: "extrato_giro", saldo: 20 },
          { origem: "pluggy", saldo: 999 },
        ],
        cartoes: [
          { usado: 10, limite: 100 },
          { usado: 5, limite: 50 },
        ],
        custos: meses,
      },
      new Date("2026-12-10T15:00:00Z"),
    );
    expect(f.investimentos).toBe(150);
    expect(f.giroPeloExtrato).toBe(50);
    expect(f.cartoesUsado).toBe(15);
    expect(f.cartoesLimite).toBe(150);
    expect(f.custoBancario12m).toBe(120);
  });

  it("o custo de 12 meses ignora o mês corrente", () => {
    const f = faixaDeNumeros(
      {
        investimentos: [],
        dividas: [],
        cartoes: [],
        custos: [
          ...meses,
          { ...meses[12], mes: "2026-12-01", valor: 1000 }, // o corrente
        ],
      },
      new Date("2026-12-10T15:00:00Z"),
    );
    expect(f.custoBancario12m).toBe(120);
  });

  it("sem dado devolve nulo", () => {
    const f = faixaDeNumeros({
      investimentos: [],
      dividas: [],
      cartoes: [],
      custos: [],
    });
    expect(f.investimentos).toBeNull();
    expect(f.giroPeloExtrato).toBeNull();
    expect(f.cartoesLimite).toBeNull();
    expect(f.custoBancario12m).toBeNull();
  });
});

describe("rotuloDaCategoria", () => {
  it("sem_categoria do dbt vira Sem categoria; as demais ficam como vêm", () => {
    expect(rotuloDaCategoria("sem_categoria")).toBe("Sem categoria");
    expect(rotuloDaCategoria(null)).toBe("Sem categoria");
    expect(rotuloDaCategoria("Viagens")).toBe("Viagens");
  });
});
