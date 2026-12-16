import { describe, expect, it } from "vitest";

import { ANOS, PARES_YOY, anoCorrente, anosAte } from "./financeiro";

describe("janela de anos", () => {
  it("vai de 2022 ao ano corrente", () => {
    expect(anosAte(2026)).toEqual([2022, 2023, 2024, 2025, 2026]);
    expect(anosAte(2028)).toEqual([2022, 2023, 2024, 2025, 2026, 2027, 2028]);
  });

  it("nunca encolhe abaixo de 2026", () => {
    expect(anosAte(2024)).toEqual(anosAte(2026));
  });

  it("ANOS termina no ano corrente e os pares encadeiam anos vizinhos", () => {
    expect(ANOS[ANOS.length - 1]).toBeGreaterThanOrEqual(anoCorrente());
    expect(PARES_YOY).toHaveLength(ANOS.length - 1);
    for (const [base, comp] of PARES_YOY) expect(comp).toBe(base + 1);
  });

  it("o ano corrente usa o fuso de São Paulo", () => {
    expect(anoCorrente(new Date("2027-01-01T01:00:00Z"))).toBe(2026);
    expect(anoCorrente(new Date("2027-01-01T04:00:00Z"))).toBe(2027);
  });
});
