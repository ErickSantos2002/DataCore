import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { useBalancete } from "./useBalancete";

const fetchBalancete = vi.hoisted(() => vi.fn());
vi.mock("../../services/resultado", () => ({ fetchBalancete }));

const resposta = (ano: number, vendasDeJaneiro = 0) => ({
  ano,
  vendas: [vendasDeJaneiro, ...Array(11).fill(0)],
  servicos: Array(12).fill(0),
  saidas: [],
  parcelado_para_depois: 0,
  ajustes: [],
  dbt_em: null,
});

beforeEach(() => {
  fetchBalancete.mockReset();
  vi.spyOn(console, "error").mockImplementation(() => {});
});

describe("useBalancete", () => {
  it("busca o ano e devolve o balancete montado", async () => {
    fetchBalancete.mockResolvedValue(resposta(2026, 500));
    const { result } = renderHook(() => useBalancete(2026));

    expect(result.current.carregando).toBe(true);
    await waitFor(() => expect(result.current.carregando).toBe(false));

    expect(fetchBalancete).toHaveBeenCalledWith(2026);
    expect(result.current.erro).toBeNull();
    expect(result.current.dado?.totalEntradasAno).toBe(500);
  });

  it("a falha vira a frase de erro, sem dado", async () => {
    fetchBalancete.mockRejectedValue(new Error("rede"));
    const { result } = renderHook(() => useBalancete(2026));

    await waitFor(() =>
      expect(result.current.erro).toBe(
        "Não foi possível carregar o balancete.",
      ),
    );
    expect(result.current.dado).toBeNull();
    expect(result.current.carregando).toBe(false);
  });

  it("descarta a resposta do ano anterior quando ela chega depois", async () => {
    let resolverAntigo: (r: unknown) => void = () => {};
    fetchBalancete.mockImplementation((ano: number) =>
      ano === 2025
        ? new Promise((r) => (resolverAntigo = r))
        : Promise.resolve(resposta(2026, 700)),
    );
    const { result, rerender } = renderHook(({ ano }) => useBalancete(ano), {
      initialProps: { ano: 2025 },
    });

    rerender({ ano: 2026 });
    await waitFor(() =>
      expect(result.current.dado?.totalEntradasAno).toBe(700),
    );

    await act(async () => resolverAntigo(resposta(2025, 111)));

    expect(result.current.dado?.totalEntradasAno).toBe(700);
  });

  it("ao trocar de ano, não mostra o balancete do ano velho como se fosse o novo", async () => {
    let resolverNovo: (r: unknown) => void = () => {};
    fetchBalancete.mockImplementation((ano: number) =>
      ano === 2025
        ? Promise.resolve(resposta(2025, 111))
        : new Promise((r) => (resolverNovo = r)),
    );
    const { result, rerender } = renderHook(({ ano }) => useBalancete(ano), {
      initialProps: { ano: 2025 },
    });
    await waitFor(() => expect(result.current.dado).not.toBeNull());

    rerender({ ano: 2026 });

    expect(result.current.carregando).toBe(true);
    expect(result.current.dado).toBeNull();

    await act(async () => resolverNovo(resposta(2026, 222)));
    expect(result.current.dado?.totalEntradasAno).toBe(222);
  });
});
