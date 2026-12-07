import { describe, expect, it } from "vitest";

import type { BancoDaPosicao, PosicaoBancaria } from "../../services/bancos";
import { avisosDaPosicao, rotuloDaCategoria } from "./bancos";

const HOJE = new Date("2026-12-07T12:00:00Z");

function banco(extra: Partial<BancoDaPosicao>): BancoDaPosicao {
  return {
    banco: "Santander",
    conectado: true,
    status: "UPDATED",
    erro: null,
    atualizado_na_pluggy: null,
    desatualizado: false,
    consentimento_expira: null,
    regra_confirmada: true,
    conta_corrente: 0,
    aplicacao_automatica: 0,
    aplicacao_entra_no_disponivel: false,
    disponivel: 0,
    investido: 0,
    cheque_especial_limite: null,
    cheque_especial_usado: null,
    cartao_fatura: 0,
    cartao_limite: null,
    total: 0,
    ...extra,
  };
}

function posicao(
  bancos: BancoDaPosicao[],
  foraDoTotal: string[] = [],
): PosicaoBancaria {
  return {
    atualizado_em: null,
    totais: {
      disponivel: 0,
      investido: 0,
      faturas: 0,
      posicao_liquida: 0,
      bancos_fora_do_total: foraDoTotal,
    },
    bancos,
    investimentos: [],
    emprestimos: [],
  };
}

describe("avisosDaPosicao", () => {
  it("avisa do consentimento que vence em 10 dias, citando o banco", () => {
    const avisos = avisosDaPosicao(
      posicao([banco({ consentimento_expira: "2026-12-17T12:00:00Z" })]),
      HOJE,
    );
    expect(avisos).toHaveLength(1);
    expect(avisos[0]).toContain("Santander");
  });

  it("não avisa com 40 dias de folga", () => {
    const avisos = avisosDaPosicao(
      posicao([banco({ consentimento_expira: "2027-01-16T12:00:00Z" })]),
      HOJE,
    );
    expect(avisos).toEqual([]);
  });

  it("avisa de cada banco fora do total", () => {
    const avisos = avisosDaPosicao(posicao([], ["999"]), HOJE);
    expect(avisos).toHaveLength(1);
    expect(avisos[0]).toContain("999");
  });

  it("avisa do banco desatualizado, com a data da última atualização", () => {
    const avisos = avisosDaPosicao(
      posicao([
        banco({
          banco: "Itaú",
          desatualizado: true,
          atualizado_na_pluggy: "2026-12-03T12:00:00Z",
        }),
      ]),
      HOJE,
    );
    expect(avisos).toHaveLength(1);
    expect(avisos[0]).toContain("Itaú");
    expect(avisos[0]).toContain("03/12/2026");
  });

  it("avisa da conexão com erro", () => {
    const avisos = avisosDaPosicao(
      posicao([banco({ banco: "Itaú", erro: "LOGIN_ERROR" })]),
      HOJE,
    );
    expect(avisos).toHaveLength(1);
    expect(avisos[0]).toContain("Itaú");
  });
});

describe("rotuloDaCategoria", () => {
  it("traduz a categoria do catálogo", () => {
    expect(rotuloDaCategoria("Transfer - PIX")).toBe("Transferência PIX");
  });
  it("devolve crua a categoria desconhecida", () => {
    expect(rotuloDaCategoria("Coisa Nova")).toBe("Coisa Nova");
  });
});
