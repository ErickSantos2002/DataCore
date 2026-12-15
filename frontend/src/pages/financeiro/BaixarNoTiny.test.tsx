import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import BaixarNoTiny, { INTERVALO_DA_BAIXA_MS } from "./BaixarNoTiny";

const fetchBaixarNoTiny = vi.hoisted(() => vi.fn());
const pedirBaixaNoTiny = vi.hoisted(() => vi.fn());
const fetchPedidoDeBaixa = vi.hoisted(() => vi.fn());
vi.mock("../../services/conciliacao", () => ({
  fetchBaixarNoTiny,
  pedirBaixaNoTiny,
  fetchPedidoDeBaixa,
}));

const item = (
  id: number,
  nome: string,
  valor: number,
  banco = "Santander",
) => ({
  titulo_id: id,
  nome,
  documento: null,
  numero: `${id}/01`,
  vencimento: "2026-12-01",
  valor,
  data_movimento: "2026-12-01",
  banco,
  criterio: "R1",
  conta_destino: "Conta X",
});

const PREVIA = {
  itens: [item(1, "Cliente Alfa", 1500), item(2, "Cliente Beta", 500)],
  total: { quantidade: 2, valor: 2000 },
  sem_conta: [],
};

const pedido = (extra: object = {}) => ({
  id: 9,
  pedido_em: "2026-12-15T13:42:00Z",
  pedido_por: "fulano",
  iniciado_em: null,
  concluido_em: null,
  resultado: null,
  detalhe: null,
  tipo: "baixar_receber",
  parametros: { titulos: [1, 2] },
  ...extra,
});

// Dinheiro sai com espaço não separável; o texto do botão junta tudo.
const norm = (s: string | null) => (s ?? "").replace(/\s/g, " ");

beforeEach(() => {
  vi.clearAllMocks();
  fetchBaixarNoTiny.mockResolvedValue(PREVIA);
  fetchPedidoDeBaixa.mockResolvedValue(null);
});
afterEach(() => vi.useRealTimers());

function botaoDeBaixar() {
  return screen.getByRole("button", { name: /^Baixar \d+ t/ });
}

describe("BaixarNoTiny", () => {
  it("mostra a previa com todos marcados e o total", async () => {
    render(<BaixarNoTiny />);
    expect(await screen.findByText("Cliente Alfa")).toBeInTheDocument();
    expect(screen.getByLabelText(/Cliente Alfa/)).toBeChecked();
    expect(screen.getByLabelText(/Cliente Beta/)).toBeChecked();
    expect(
      norm(screen.getByText(/a receber pagos no banco/).textContent),
    ).toContain(
      "2 títulos a receber pagos no banco (casamento forte) · R$ 2.000,00",
    );
    expect(norm(botaoDeBaixar().textContent)).toBe(
      "Baixar 2 títulos no Tiny (R$ 2.000,00)",
    );
  });

  it("desmarcar muda o total do botao", async () => {
    render(<BaixarNoTiny />);
    fireEvent.click(await screen.findByLabelText(/Cliente Beta/));
    expect(norm(botaoDeBaixar().textContent)).toBe(
      "Baixar 1 título no Tiny (R$ 1.500,00)",
    );
    fireEvent.click(screen.getByLabelText(/Cliente Alfa/));
    expect(botaoDeBaixar()).toBeDisabled();
  });

  it("confirmar chama pedirBaixaNoTiny com os ids marcados", async () => {
    pedirBaixaNoTiny.mockResolvedValue(pedido());
    render(<BaixarNoTiny />);
    fireEvent.click(await screen.findByLabelText(/Cliente Beta/));
    fireEvent.click(botaoDeBaixar());
    expect(
      screen.getByText(
        "Isto baixa 1 título no Tiny e não se desfaz por aqui. Baixa errada se estorna à mão no Tiny.",
      ),
    ).toBeInTheDocument();
    expect(pedirBaixaNoTiny).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Confirmar baixa" }));
    await waitFor(() => expect(pedirBaixaNoTiny).toHaveBeenCalledWith([1]));
    expect(
      await screen.findByText(/pedido às .* por fulano/),
    ).toBeInTheDocument();
  });

  it("pedido aberto desabilita e mostra andamento", async () => {
    fetchPedidoDeBaixa.mockResolvedValue({
      pedido: pedido(),
      resumo: null,
      problemas: [],
    });
    render(<BaixarNoTiny />);
    expect(
      await screen.findByText(
        /Baixando no Tiny… \(pedido às \d\d:\d\d por fulano\)/,
      ),
    ).toBeInTheDocument();
    expect(botaoDeBaixar()).toBeDisabled();
  });

  it("consulta o pedido a cada 10 s e recarrega a previa ao concluir", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fetchPedidoDeBaixa.mockResolvedValueOnce({
      pedido: pedido(),
      resumo: null,
      problemas: [],
    });
    const { unmount } = render(<BaixarNoTiny />);
    await screen.findByText(/Baixando no Tiny… \(/);
    expect(fetchBaixarNoTiny).toHaveBeenCalledTimes(1);

    fetchPedidoDeBaixa.mockResolvedValue({
      pedido: pedido({
        concluido_em: "2026-12-15T13:43:00Z",
        resultado: "sucesso",
      }),
      resumo: { baixado: 2, ja_pago_no_tiny: 0, divergente: 0, erro: 0 },
      problemas: [],
    });
    fetchBaixarNoTiny.mockResolvedValue({
      itens: [],
      total: { quantidade: 0, valor: 0 },
      sem_conta: [],
    });
    await act(async () => {
      await vi.advanceTimersByTimeAsync(INTERVALO_DA_BAIXA_MS);
    });
    expect(await screen.findByText(/2 baixados/)).toBeInTheDocument();
    expect(fetchBaixarNoTiny).toHaveBeenCalledTimes(2);

    unmount();
    const chamadas = fetchPedidoDeBaixa.mock.calls.length;
    await act(async () => {
      await vi.advanceTimersByTimeAsync(INTERVALO_DA_BAIXA_MS * 3);
    });
    expect(fetchPedidoDeBaixa.mock.calls.length).toBe(chamadas);
  });

  it("pedido concluido mostra resumo e problemas", async () => {
    fetchBaixarNoTiny.mockResolvedValue({
      itens: [],
      total: { quantidade: 0, valor: 0 },
      sem_conta: [],
    });
    fetchPedidoDeBaixa.mockResolvedValue({
      pedido: pedido({
        concluido_em: "2026-12-15T13:43:00Z",
        resultado: "sucesso",
      }),
      resumo: { baixado: 70, ja_pago_no_tiny: 2, divergente: 0, erro: 1 },
      problemas: [
        {
          titulo_id: 5,
          nome: "Cliente Gama",
          numero: "5/01",
          valor: 300,
          resultado: "erro",
          detalhe: "Tiny recusou a baixa",
        },
      ],
    });
    render(<BaixarNoTiny />);
    expect(
      await screen.findByText(
        "70 baixados · 2 já estavam pagos no Tiny · 1 com problema",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/Cliente Gama/)).toBeInTheDocument();
    expect(screen.getByText(/Tiny recusou a baixa/)).toBeInTheDocument();
  });

  it("pedido concluido com falha mostra Alert danger e o resumo", async () => {
    fetchPedidoDeBaixa.mockResolvedValue({
      pedido: pedido({
        concluido_em: "2026-12-15T13:43:00Z",
        resultado: "falha",
        detalhe: "Tiny fora do ar",
      }),
      resumo: { baixado: 3, ja_pago_no_tiny: 0, divergente: 0, erro: 0 },
      problemas: [],
    });
    render(<BaixarNoTiny />);
    expect(await screen.findByText("Tiny fora do ar")).toBeInTheDocument();
    expect(screen.getByText(/3 baixados/)).toBeInTheDocument();
  });

  it("pedido abandonado sem detalhe diz que a baixa nao terminou", async () => {
    fetchPedidoDeBaixa.mockResolvedValue({
      pedido: pedido({
        concluido_em: "2026-12-15T14:43:00Z",
        resultado: "abandonado",
      }),
      resumo: null,
      problemas: [],
    });
    render(<BaixarNoTiny />);
    expect(
      await screen.findByText(/A baixa não foi concluída/),
    ).toBeInTheDocument();
  });

  it("duplo clique em confirmar pede a baixa uma vez so", async () => {
    pedirBaixaNoTiny.mockResolvedValue(pedido());
    render(<BaixarNoTiny />);
    fireEvent.click(await screen.findByLabelText(/Cliente Beta/));
    fireEvent.click(botaoDeBaixar());
    const confirmar = screen.getByRole("button", { name: "Confirmar baixa" });
    fireEvent.click(confirmar);
    fireEvent.click(confirmar);
    await screen.findByText(/pedido às .* por fulano/);
    expect(pedirBaixaNoTiny).toHaveBeenCalledTimes(1);
  });

  it("falha ao recarregar a previa mantem o resumo e mostra o erro", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    fetchPedidoDeBaixa.mockResolvedValueOnce({
      pedido: pedido(),
      resumo: null,
      problemas: [],
    });
    render(<BaixarNoTiny />);
    await screen.findByText(/Baixando no Tiny… \(/);
    fetchPedidoDeBaixa.mockResolvedValue({
      pedido: pedido({
        concluido_em: "2026-12-15T13:43:00Z",
        resultado: "sucesso",
      }),
      resumo: { baixado: 2, ja_pago_no_tiny: 0, divergente: 0, erro: 0 },
      problemas: [],
    });
    fetchBaixarNoTiny.mockRejectedValue(new Error("rede"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    await act(async () => {
      await vi.advanceTimersByTimeAsync(INTERVALO_DA_BAIXA_MS);
    });
    expect(await screen.findByText(/2 baixados/)).toBeInTheDocument();
    expect(
      screen.getByText("A baixa no Tiny não carregou"),
    ).toBeInTheDocument();
  });

  it("sem_conta mostra a nota", async () => {
    fetchBaixarNoTiny.mockResolvedValue({
      ...PREVIA,
      sem_conta: [item(7, "Cliente Z", 100, "Bradesco")],
    });
    render(<BaixarNoTiny />);
    expect(
      await screen.findByText(
        /1 fora: conta sem correspondente no Tiny configurado \(Bradesco\)/,
      ),
    ).toBeInTheDocument();
  });

  it("409 mostra Alert", async () => {
    pedirBaixaNoTiny.mockRejectedValue({
      response: {
        status: 409,
        data: {
          detail: {
            mensagem: "Alguns títulos não estão mais elegíveis.",
            fora: [1],
          },
        },
      },
    });
    render(<BaixarNoTiny />);
    await screen.findByText("Cliente Alfa");
    fireEvent.click(botaoDeBaixar());
    fireEvent.click(screen.getByRole("button", { name: "Confirmar baixa" }));
    expect(
      await screen.findByText("Alguns títulos não estão mais elegíveis."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await waitFor(() => expect(fetchBaixarNoTiny).toHaveBeenCalledTimes(2));
  });

  it("falha de rede no pedido fica no modal e nao baixa nada", async () => {
    pedirBaixaNoTiny.mockRejectedValue(new Error("rede"));
    render(<BaixarNoTiny />);
    await screen.findByText("Cliente Alfa");
    fireEvent.click(botaoDeBaixar());
    fireEvent.click(screen.getByRole("button", { name: "Confirmar baixa" }));
    expect(await screen.findByText(/Nada foi baixado/)).toBeInTheDocument();
    expect(screen.getByRole("dialog")).toBeInTheDocument();
  });

  it("falha ao carregar mostra Alert danger", async () => {
    fetchBaixarNoTiny.mockRejectedValue(new Error("rede"));
    render(<BaixarNoTiny />);
    expect(
      await screen.findByText(/A baixa no Tiny não carregou/),
    ).toBeInTheDocument();
  });

  it("sem itens e sem pedido nao renderiza", async () => {
    fetchBaixarNoTiny.mockResolvedValue({
      itens: [],
      total: { quantidade: 0, valor: 0 },
      sem_conta: [],
    });
    const { container } = render(<BaixarNoTiny />);
    await waitFor(() => expect(fetchPedidoDeBaixa).toHaveBeenCalled());
    await act(async () => {});
    expect(container).toBeEmptyDOMElement();
  });
});
