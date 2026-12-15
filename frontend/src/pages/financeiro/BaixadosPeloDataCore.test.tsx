import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import BaixadosPeloDataCore from "./BaixadosPeloDataCore";

const fetchBaixasDoDataCore = vi.hoisted(() => vi.fn());
vi.mock("../../services/conciliacao", () => ({ fetchBaixasDoDataCore }));

const baixa = (id: number, resultado: string, extra: object = {}) => ({
  id,
  titulo_id: 100 + id,
  cliente: `Cliente ${id}`,
  numero: `NF-${id}`,
  valor: 1500,
  data_baixa: "2026-12-01",
  tentado_em: "2026-12-01T13:00:00Z",
  conta_destino: "Santander Empresa",
  resultado,
  detalhe: null,
  precisa_acao: resultado === "erro",
  ...extra,
});

const DA_DIRETORIA = {
  criterio: "R1",
  transacao_id: "tr-1",
  pedido_por: "fulano",
};

function pagina(itens: object[], aResolver = 0) {
  return {
    itens,
    total: itens.length,
    a_resolver: aResolver,
    pagina: 1,
    tamanho: 50,
  };
}

beforeEach(() => {
  vi.clearAllMocks();
});

describe("BaixadosPeloDataCore", () => {
  it("financeiro: lista sem as colunas da diretoria e destaca o que resolver no Tiny", async () => {
    fetchBaixasDoDataCore.mockResolvedValue(
      pagina(
        [
          baixa(1, "erro", { detalhe: "Tiny recusou a baixa" }),
          baixa(2, "baixado"),
          baixa(4, "divergente", { detalhe: "valor mudou no Tiny" }),
        ],
        1,
      ),
    );
    render(<BaixadosPeloDataCore diretoria={false} />);
    expect(await screen.findByText("Cliente 1")).toBeInTheDocument();
    expect(screen.getByText("Baixados pelo DataCore")).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Critério" })).toBeNull();
    expect(
      screen.queryByRole("columnheader", { name: "Pedido por" }),
    ).toBeNull();

    const linhaDivergente = screen.getByText("Cliente 1").closest("tr")!;
    const linhaBaixada = screen.getByText("Cliente 2").closest("tr")!;
    // quem decide o destaque é a API (por título); divergente vem sem
    const linhaSemAcao = screen.getByText("Cliente 4").closest("tr")!;
    expect(linhaSemAcao).not.toHaveAttribute("data-precisa-acao");
    expect(within(linhaSemAcao).queryByText("resolver no Tiny")).toBeNull();
    expect(linhaDivergente).toHaveAttribute("data-precisa-acao", "true");
    expect(linhaDivergente.className).toContain("bg-tint-danger");
    expect(linhaBaixada).not.toHaveAttribute("data-precisa-acao");
    expect(linhaBaixada.className).not.toContain("bg-tint-danger");
    expect(
      within(linhaDivergente).getByText("resolver no Tiny"),
    ).toBeInTheDocument();
    expect(
      within(linhaDivergente).getByText("Tiny recusou a baixa"),
    ).toBeInTheDocument();
    expect(within(linhaBaixada).queryByText("resolver no Tiny")).toBeNull();
    expect(
      screen.getByText(/1 título precisa de ação manual no Tiny/),
    ).toBeInTheDocument();
  });

  it("diretoria: mostra critério e quem pediu", async () => {
    fetchBaixasDoDataCore.mockResolvedValue(
      pagina([baixa(2, "baixado", DA_DIRETORIA)]),
    );
    render(<BaixadosPeloDataCore diretoria />);
    const linha = (await screen.findByText("Cliente 2")).closest("tr")!;
    expect(
      screen.getByRole("columnheader", { name: "Critério" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: "Pedido por" }),
    ).toBeInTheDocument();
    expect(within(linha).getByText("R1")).toBeInTheDocument();
    expect(within(linha).getByText("fulano")).toBeInTheDocument();
    expect(screen.queryByText(/precisa.* de ação manual/)).toBeNull();
  });

  it("mostra o pagamento no banco e o dia da tentativa em São Paulo", async () => {
    fetchBaixasDoDataCore.mockResolvedValue(
      pagina([
        baixa(3, "erro", {
          data_baixa: null,
          tentado_em: "2026-12-04T15:00:00Z",
        }),
        // 02:00 UTC de 06/12 ainda é 05/12 em São Paulo
        baixa(5, "baixado", {
          data_baixa: "2026-12-01",
          tentado_em: "2026-12-06T02:00:00Z",
        }),
      ]),
    );
    render(<BaixadosPeloDataCore diretoria={false} />);
    const semData = (await screen.findByText("Cliente 3")).closest("tr")!;
    const comData = screen.getByText("Cliente 5").closest("tr")!;
    expect(
      screen.getByRole("columnheader", { name: "Pagamento no banco" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("columnheader", { name: "Tentativa em" }),
    ).toBeInTheDocument();
    expect(screen.queryByRole("columnheader", { name: "Data da baixa" })).toBeNull();
    expect(within(semData).getByText("04/12/2026")).toBeInTheDocument();
    expect(within(semData).getByText("—")).toBeInTheDocument();
    expect(within(comData).getByText("01/12/2026")).toBeInTheDocument();
    expect(within(comData).getByText("05/12/2026")).toBeInTheDocument();
  });

  it("filtros de resultado e período vão para a API e voltam à página 1", async () => {
    fetchBaixasDoDataCore.mockResolvedValue(pagina([]));
    render(<BaixadosPeloDataCore diretoria={false} />);
    await waitFor(() =>
      expect(fetchBaixasDoDataCore).toHaveBeenCalledWith({ pagina: 1 }),
    );
    expect(
      await screen.findByText("Nenhuma baixa neste recorte."),
    ).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText("Resultado da baixa"), {
      target: { value: "a_resolver" },
    });
    await waitFor(() =>
      expect(fetchBaixasDoDataCore).toHaveBeenLastCalledWith({
        resultado: "a_resolver",
        pagina: 1,
      }),
    );
    fireEvent.change(screen.getByLabelText("Tentativas a partir de"), {
      target: { value: "2026-12-01" },
    });
    fireEvent.change(screen.getByLabelText("Tentativas até"), {
      target: { value: "2026-12-10" },
    });
    await waitFor(() =>
      expect(fetchBaixasDoDataCore).toHaveBeenLastCalledWith({
        resultado: "a_resolver",
        de: "2026-12-01",
        ate: "2026-12-10",
        pagina: 1,
      }),
    );
  });

  it("falha da API mostra o aviso", async () => {
    fetchBaixasDoDataCore.mockRejectedValue(new Error("x"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<BaixadosPeloDataCore diretoria={false} />);
    expect(
      await screen.findByText("As baixas não carregaram"),
    ).toBeInTheDocument();
  });
});
