import { describe, expect, it } from "vitest";

import { semanasDaQualidade } from "./qualidadeDaConciliacao";

const lado = (valor_casado: number, valor = 1000) => ({
  casados: 1,
  movimentos: 1,
  valor,
  valor_casado,
});

describe("semanasDaQualidade", () => {
  it("última rodada de cada semana, baixas juntas, mais recente primeiro", () => {
    expect(
      semanasDaQualidade({
        rodadas: [
          {
            iniciada_em: "2026-12-08T16:00:00Z",
            receber: lado(700),
            pagar: lado(500),
          },
          {
            iniciada_em: "2026-12-10T16:00:00Z",
            receber: lado(800),
            pagar: null,
          },
          // 02h UTC de segunda ainda é domingo em São Paulo: semana anterior
          {
            iniciada_em: "2026-12-14T02:00:00Z",
            receber: lado(900),
            pagar: lado(0, 0),
          },
        ],
        baixas: [
          {
            semana: "2026-12-14",
            baixado: 3,
            ja_pago_no_tiny: 0,
            divergente: 1,
            erro: 0,
          },
        ],
      }),
    ).toEqual([
      {
        semana: "2026-12-14",
        entrada: "—",
        saida: "—",
        baixas: { baixado: 3, ja_pago_no_tiny: 0, divergente: 1, erro: 0 },
      },
      { semana: "2026-12-07", entrada: "90%", saida: "—", baixas: null },
    ]);
  });

  it("sem dados, sem semanas", () => {
    expect(semanasDaQualidade({ rodadas: [], baixas: [] })).toEqual([]);
  });
});
