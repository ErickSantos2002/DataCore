import { describe, expect, it } from "vitest";

import { montarBalancete, type ContaDoBalancete } from "./financeiro";

/**
 * Parcelamento no balancete.
 *
 * Em out–nov/2026 o financeiro lançou de uma vez 181 parcelas do Itaú (até
 * 2030) e os impostos renegociados com a SEFAZ (até 2031), todas com a
 * emissão do dia do lançamento. Somadas pela emissão, viravam R$ 4 mi de
 * saída em dois meses e o ano fechava em −R$ 1,26 mi — um rombo que não
 * existia. Parcela de parcelamento vai para o mês do VENCIMENTO, como no
 * DRE (`fato_contas_pagar.mes_dre`); o resto continua na emissão.
 */

const ITAU = "Itaú";
const DIVIDA = "9.3 - Tarifas Bancárias";

function conta(campos: Partial<ContaDoBalancete>): ContaDoBalancete {
  return {
    data_emissao: "2026-10-14",
    vencimento: "2026-10-14",
    cliente_nome: "Fornecedor",
    categoria: "1 - EQUIPE",
    valor: 1000,
    ...campos,
  };
}

/** Um lote de parcelas mensais lançadas no mesmo dia. */
function lote(
  n: number,
  primeiroVencimento: [number, number],
  campos: Partial<ContaDoBalancete> = {},
): ContaDoBalancete[] {
  const [ano, mes] = primeiroVencimento;
  return Array.from({ length: n }, (_, i) => {
    const d = new Date(Date.UTC(ano, mes - 1 + i, 20));
    return conta({
      cliente_nome: ITAU,
      categoria: DIVIDA,
      vencimento: d.toISOString().slice(0, 10),
      ...campos,
    });
  });
}

const vazio = {};

describe("montarBalancete — parcelamento", () => {
  it("distribui as parcelas de um lote pelo mês do vencimento", () => {
    const b = montarBalancete(vazio, vazio, lote(6, [2026, 10]), 2026);
    // out, nov, dez de 2026 ficam no ano; jan–mar de 2027 não.
    expect(b.totalSaidasMes[9]).toBe(1000);
    expect(b.totalSaidasMes[10]).toBe(1000);
    expect(b.totalSaidasMes[11]).toBe(1000);
    expect(b.totalSaidasAno).toBe(3000);
  });

  it("mostra no ano seguinte as parcelas que vencem nele", () => {
    const b = montarBalancete(vazio, vazio, lote(6, [2026, 10]), 2027);
    expect(b.totalSaidasMes.slice(0, 3)).toEqual([1000, 1000, 1000]);
    expect(b.totalSaidasAno).toBe(3000);
  });

  it("informa quanto do que foi lançado no ano vence depois dele", () => {
    const b = montarBalancete(vazio, vazio, lote(6, [2026, 10]), 2026);
    expect(b.parceladoParaDepois).toBe(3000);
  });

  it("leva o lote inteiro, inclusive as primeiras parcelas que vencem logo", () => {
    // 1ª parcela em 30 dias, a última em 150: o lote é de parcelamento, e a
    // 1ª vai para o vencimento junto com as outras.
    const contas = lote(5, [2026, 11], { data_emissao: "2026-10-14" });
    const b = montarBalancete(vazio, vazio, contas, 2026);
    expect(b.totalSaidasMes[9]).toBe(0);
    expect(b.totalSaidasMes[10]).toBe(1000);
  });

  it("deixa na emissão a conta do mês que vence no mês seguinte", () => {
    // Imposto do mês: emitido em outubro, vence em novembro. Não é parcelamento.
    const contas = [
      conta({ categoria: "7.4 - ICMS", vencimento: "2026-11-20" }),
      conta({ categoria: "7.4 - ICMS", vencimento: "2026-11-25" }),
    ];
    const b = montarBalancete(vazio, vazio, contas, 2026);
    expect(b.totalSaidasMes[9]).toBe(2000);
    expect(b.parceladoParaDepois).toBe(0);
  });

  it("deixa na emissão a conta sozinha com vencimento distante", () => {
    // Sem lote não há parcelamento: costuma ser emissão digitada errada.
    const contas = [conta({ vencimento: "2027-06-01" })];
    const b = montarBalancete(vazio, vazio, contas, 2026);
    expect(b.totalSaidasMes[9]).toBe(1000);
  });

  it("separa lotes de fornecedores diferentes lançados no mesmo dia", () => {
    const contas = [
      conta({ cliente_nome: "A", vencimento: "2027-06-01" }),
      conta({ cliente_nome: "B", vencimento: "2027-06-01" }),
    ];
    const b = montarBalancete(vazio, vazio, contas, 2026);
    expect(b.totalSaidasMes[9]).toBe(2000);
  });

  it("usa a emissão quando falta o vencimento", () => {
    const contas = [
      ...lote(2, [2027, 3]),
      conta({ cliente_nome: ITAU, categoria: DIVIDA, vencimento: "" }),
    ];
    const b = montarBalancete(vazio, vazio, contas, 2026);
    expect(b.totalSaidasMes[9]).toBe(1000);
  });
});
