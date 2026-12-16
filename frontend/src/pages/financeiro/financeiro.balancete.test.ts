import { describe, expect, it } from "vitest";

import { GRUPO_SEM_CATEGORIA, balanceteDaApi } from "./financeiro";
import type { RespostaDoBalancete } from "../../services/resultado";

/**
 * O Balancete agora chega pronto do gold (`GET /financeiro/balancete`): quem
 * decide o mês e o grupo de cada conta, e o que é parcelamento, é o dbt. O
 * navegador só soma o que a tela mostra de total e desenha na ordem recebida.
 */

const doze = (...meses: [number, number][]): number[] => {
  const valores = Array(12).fill(0);
  for (const [mes, valor] of meses) valores[mes - 1] = valor;
  return valores;
};

function resposta(
  campos: Partial<RespostaDoBalancete> = {},
): RespostaDoBalancete {
  return {
    ano: 2026,
    vendas: doze([1, 300]),
    servicos: doze([3, 20]),
    saidas: [],
    parcelado_para_depois: 0,
    ajustes: [],
    dbt_em: null,
    ...campos,
  };
}

describe("balanceteDaApi", () => {
  it("o grupo `sem` vira `outros` e fica por último, depois do 10", () => {
    const b = balanceteDaApi(
      resposta({
        saidas: [
          { grupo: "2", valores: doze([1, 5]) },
          { grupo: "10", valores: doze([1, 7]) },
          { grupo: "sem", valores: doze([2, 3]) },
        ],
      }),
    );

    expect(GRUPO_SEM_CATEGORIA).toBe("outros");
    expect(b.linhasDeSaida).toEqual(["2", "10", "outros"]);
    expect(b.saidas.outros).toEqual(doze([2, 3]));
    expect(b.saidas).not.toHaveProperty("sem");
  });

  it("segue a ordem da API para os grupos numerados", () => {
    const b = balanceteDaApi(
      resposta({
        saidas: [
          { grupo: "1", valores: doze([1, 1]) },
          { grupo: "2", valores: doze([1, 1]) },
          { grupo: "10", valores: doze([1, 1]) },
        ],
      }),
    );
    expect(b.linhasDeSaida).toEqual(["1", "2", "10"]);
  });

  it("o saldo é entradas menos saídas, mês a mês e no ano", () => {
    const b = balanceteDaApi(
      resposta({
        saidas: [
          { grupo: "1", valores: doze([1, 100], [2, 40]) },
          { grupo: "sem", valores: doze([2, 10]) },
        ],
      }),
    );

    expect(b.totalEntradasMes[0]).toBe(300);
    expect(b.totalSaidasMes.slice(0, 3)).toEqual([100, 50, 0]);
    expect(b.saldoMes.slice(0, 3)).toEqual([200, -50, 20]);
    expect(b.totalEntradasAno).toBe(320);
    expect(b.totalSaidasAno).toBe(150);
    expect(b.saldoDoAno).toBe(170);
    expect(b.pontosDoGrafico[1]).toEqual({
      mes: "Fev",
      Entradas: 0,
      Saídas: 50,
    });
  });

  it("as entradas são vendas e serviços, nesta ordem", () => {
    const b = balanceteDaApi(resposta());
    expect(b.linhasDeEntrada).toEqual(["vendas", "servicos"]);
    expect(b.entradas.vendas[0]).toBe(300);
    expect(b.entradas.servicos[2]).toBe(20);
  });

  it("o que vence depois, os ajustes e o horário do dbt vêm da API", () => {
    const ajustes = [
      { tipo: "desconsiderada" as const, contas: 1, valor: 60000 },
    ];
    const b = balanceteDaApi(
      resposta({
        parcelado_para_depois: 3000,
        ajustes,
        dbt_em: "2026-12-16T12:00:00Z",
      }),
    );
    expect(b.parceladoParaDepois).toBe(3000);
    expect(b.ajustes).toEqual(ajustes);
    expect(b.dbtEm).toBe("2026-12-16T12:00:00Z");
  });

  it("ano sem nada no gold: doze meses zerados e nenhuma linha de saída", () => {
    const b = balanceteDaApi(
      resposta({ vendas: doze(), servicos: doze(), saidas: [] }),
    );
    expect(b.linhasDeSaida).toEqual([]);
    expect(b.totalSaidasAno).toBe(0);
    expect(b.saldoDoAno).toBe(0);
  });
});
