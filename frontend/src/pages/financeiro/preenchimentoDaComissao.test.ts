import { describe, expect, it } from "vitest";

import {
  lerChaveDoMes,
  mesPadrao,
  mesesDoSeletor,
  paraTexto,
  semCanalDoMes,
} from "./preenchimentoDaComissao";
import { converterParaNumero } from "../../lib/dinheiro";

describe("preenchimento da comissão — meses", () => {
  it("abre no mês anterior, atravessando a virada do ano", () => {
    // Hora local, no primeiro dia: é a borda em que um cálculo por UTC
    // voltaria para o mês errado a oeste de Greenwich.
    expect(mesPadrao(new Date(2027, 0, 1, 0, 30))).toBe("2026-12");
    expect(mesPadrao(new Date(2026, 11, 3))).toBe("2026-11");
  });

  it("o seletor começa no mês atual e vai para trás", () => {
    const meses = mesesDoSeletor(new Date(2026, 1, 15), 3);
    expect(meses.map((m) => m.valor)).toEqual([
      "2026-02",
      "2026-01",
      "2025-12",
    ]);
    expect(meses[0].rotulo).toBe("fevereiro de 2026");
  });

  it("lê a chave do mês", () => {
    expect(lerChaveDoMes("2026-11")).toEqual({ ano: 2026, mes: 11 });
  });
});

describe("preenchimento da comissão — valores", () => {
  it("escreve o número no formato do campo, e o campo lê de volta igual", () => {
    expect(paraTexto(1234567.8)).toBe("1.234.567,80");
    expect(converterParaNumero(paraTexto(1234567.8))).toBe(1234567.8);
  });

  it("zero vira campo vazio", () => {
    expect(paraTexto(0)).toBe("");
  });

  it("soma o que está sem canal no mês", () => {
    const total = semCanalDoMes({
      ano: 2026,
      mes: 11,
      faturamento_vendas: 0,
      faturamento_servicos: 0,
      vendedores_conhecidos: [],
      equipe_servicos: [],
      vendedores: [
        {
          nome: "A",
          inbound: 0,
          recompra: 0,
          outbound: 0,
          sem_canal: 100,
          notas_sem_canal: 1,
        },
        {
          nome: "B",
          inbound: 0,
          recompra: 0,
          outbound: 0,
          sem_canal: 50,
          notas_sem_canal: 2,
        },
      ],
    });
    expect(total).toEqual({ valor: 150, notas: 3 });
  });
});
