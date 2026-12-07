import { render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const api = vi.hoisted(() => ({
  criarConnectToken: vi.fn(),
  fetchContasDoItem: vi.fn(),
  fetchItens: vi.fn(),
}));
vi.mock("../services/openFinance", () => api);

import OpenFinance from "./OpenFinance";

const item = (extra: object) => ({
  item_id: "i-1",
  banco: "Itaú",
  status: "UPDATED",
  status_execucao: "SUCCESS",
  erro: null,
  atualizado_na_pluggy: null,
  consentimento_expira: null,
  contas: 2,
  ...extra,
});

describe("OpenFinance", () => {
  beforeEach(() => {
    for (const f of Object.values(api)) f.mockReset();
  });

  it("lista as conexões, com banco desconhecido quando o nome é nulo", async () => {
    api.fetchItens.mockResolvedValue([
      item({}),
      item({ item_id: "i-2", banco: null, contas: 0 }),
    ]);
    render(<OpenFinance />);
    expect(await screen.findByText("Itaú")).toBeInTheDocument();
    expect(screen.getByText("Banco desconhecido")).toBeInTheDocument();
    await waitFor(() => expect(api.fetchItens).toHaveBeenCalledTimes(1));
  });
});
