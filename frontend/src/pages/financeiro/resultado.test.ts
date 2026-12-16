import { describe, expect, it } from "vitest";

import {
  GRUPOS_DA_DESPESA,
  LINHAS_DO_DRE,
  formatarPct,
  rotuloDaLinhaDeNegocio,
  rotuloDoEstado,
} from "./resultado";

describe("LINHAS_DO_DRE", () => {
  it("segue a ordem do DRE, com a margem logo abaixo do lucro e do resultado", () => {
    expect(LINHAS_DO_DRE.map((l) => l.chave)).toEqual([
      "receita_bruta",
      "impostos_sobre_venda",
      "receita_liquida",
      "cmv",
      "lucro_bruto",
      "margem_bruta_pct",
      "despesa_operacional",
      "resultado_operacional",
      "despesa_financeira",
      "impostos_sobre_lucro",
      "resultado",
      "margem_pct",
      "amortizacao_de_divida",
      "resultado_apos_divida",
      "importacao",
      "dividendos",
      "investimento",
    ]);
  });

  it("rotula as linhas e marca subtotais e percentuais", () => {
    expect(LINHAS_DO_DRE.map((l) => l.rotulo)).toEqual([
      "Receita bruta",
      "Impostos sobre venda",
      "Receita líquida",
      "CMV",
      "Lucro bruto",
      "Margem bruta",
      "Despesa operacional",
      "Resultado operacional",
      "Despesa financeira",
      "Impostos sobre lucro",
      "Resultado",
      "Margem",
      "Amortização de dívida",
      "Resultado após dívida",
      "Importação",
      "Dividendos",
      "Investimento",
    ]);
    expect(LINHAS_DO_DRE.filter((l) => l.tipo === "pct").map((l) => l.chave)).toEqual([
      "margem_bruta_pct",
      "margem_pct",
    ]);
    expect(
      LINHAS_DO_DRE.filter((l) => l.tipo === "subtotal").map((l) => l.chave),
    ).toContain("resultado_apos_divida");
  });
});

describe("GRUPOS_DA_DESPESA", () => {
  it("usa os rótulos do plano de contas e deixa o sem categoria por último", () => {
    expect(GRUPOS_DA_DESPESA[0].rotulo).toBe("1 - CUSTOS E DESPESAS FIXAS - EQUIPE");
    expect(GRUPOS_DA_DESPESA[GRUPOS_DA_DESPESA.length - 1]).toEqual({
      chave: "despesa_sem_categoria",
      rotulo: "SEM CATEGORIA",
    });
  });
});

describe("rotuloDoEstado", () => {
  it("só o mês em curso e o provisório ganham selo", () => {
    expect(rotuloDoEstado("em_curso")).toBe("em curso");
    expect(rotuloDoEstado("provisorio")).toBe("provisório");
    expect(rotuloDoEstado("fechado")).toBeNull();
    expect(rotuloDoEstado("medido")).toBeNull();
    expect(rotuloDoEstado("futuro")).toBeNull();
  });
});

describe("formatarPct", () => {
  it("uma casa e vírgula; nulo vira travessão", () => {
    expect(formatarPct(40)).toBe("40,0%");
    expect(formatarPct(-3.25)).toBe("-3,3%");
    expect(formatarPct(null)).toBe("—");
  });
});

describe("rotuloDaLinhaDeNegocio", () => {
  it("traduz as linhas conhecidas e deixa a desconhecida como veio", () => {
    expect(rotuloDaLinhaDeNegocio("servico_tecnico")).toBe("Serviço técnico");
    expect(rotuloDaLinhaDeNegocio("linha_nova")).toBe("linha_nova");
  });
});
