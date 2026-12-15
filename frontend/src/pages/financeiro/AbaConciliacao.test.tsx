import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AbaConciliacao from "./AbaConciliacao";

const fetchResumoConciliacao = vi.hoisted(() => vi.fn());
const fetchPendencias = vi.hoisted(() => vi.fn());
const fetchSocio = vi.hoisted(() => vi.fn());
const fetchBaixarNoTiny = vi.hoisted(() =>
  vi.fn().mockResolvedValue({
    itens: [],
    total: { quantidade: 0, valor: 0 },
    sem_conta: [],
  }),
);
const fetchPedidoDeBaixa = vi.hoisted(() => vi.fn().mockResolvedValue(null));
vi.mock("../../services/conciliacao", () => ({
  fetchBaixarNoTiny,
  fetchPedidoDeBaixa,
  pedirBaixaNoTiny: vi.fn(),
  fetchResumoConciliacao,
  fetchPendencias,
  fetchSocio,
}));

const par = (quantidade: number, valor: number) => ({ quantidade, valor });

const RESUMO = {
  rodada: {
    iniciada_em: "2026-12-07T16:15:00Z",
    janela_inicio: "2026-12-01",
    qualidade: {
      receber: {
        movimentos: 10,
        valor: 1000,
        casados: 8,
        valor_casado: 800,
        por_criterio: {
          R1: { qtd: 5, valor: 500 },
          R3: { qtd: 3, valor: 300 },
        },
      },
      pagar: {
        movimentos: 4,
        valor: 400,
        casados: 3,
        valor_casado: 100,
        por_criterio: { P2: { qtd: 3, valor: 100 } },
      },
    },
  },
  pendencias: {
    recebido_aberto: par(2, 1500),
    pago_aberto: par(1, 500),
    faturado_nao_recebido: par(7, 7777),
    receber_em_aberto: par(9, 9277),
    nota_sem_titulo: par(4, 4444),
    entrada_sem_titulo: par(3, 3030),
    saida_sem_titulo: par(2, 2020),
    baixado_sem_movimento: par(0, 0),
    faturado_nao_recebido_vencido: par(1, 700),
    nfse_sem_rps: par(2, 300),
  },
};

const PENDENCIAS = {
  itens: [
    {
      titulo: {
        id: 1,
        lado: "receber",
        nome: "Cliente Alfa",
        documento: "11222333000181",
        numero: "123",
        vencimento: "2026-12-05",
        valor: 1500,
        situacao: "aberto",
      },
      movimento: {
        transacao_id: "t1",
        data: "2026-12-06",
        banco: "Santander",
        descricao: "PIX recebido",
        contraparte: "Alfa Ltda",
        valor: 1500,
      },
      forca: "provavel",
      criterio: "R3",
      vencido: null,
    },
  ],
  total: 1,
  pagina: 1,
  tamanho: 50,
};

const SOCIO = {
  total: 800,
  itens: [
    {
      transacao_id: "s1",
      data: "2026-12-02",
      banco: "Itaú",
      descricao: "PIX enviado",
      contraparte: "Sócio Beta",
      valor: -800,
    },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  fetchResumoConciliacao.mockResolvedValue(RESUMO);
  fetchPendencias.mockResolvedValue(PENDENCIAS);
  fetchSocio.mockResolvedValue(SOCIO);
});

describe("AbaConciliacao", () => {
  it("mostra a data e a hora da rodada, os percentuais e os 4 cards", async () => {
    render(<AbaConciliacao />);
    expect(
      await screen.findByText(/Conciliado em 07\/12\/2026,? 13:15/),
    ).toBeInTheDocument();
    expect(screen.getByText(/80% do dinheiro que entrou/)).toBeInTheDocument();
    expect(screen.getByText(/25% do que saiu/)).toBeInTheDocument();
    expect(screen.getByText("Baixar no Tiny")).toBeInTheDocument();
    expect(screen.getByText("R$ 2.000,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 7.777,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 4.444,00")).toBeInTheDocument();
    expect(screen.getByText("Movimento sem título")).toBeInTheDocument();
    expect(screen.getByText("R$ 5.050,00")).toBeInTheDocument();
    expect(
      screen.getByText(/2 NFS-e sem RPS fora da lista/),
    ).toBeInTheDocument();
  });

  it("sem rodada mostra 'Ainda não conciliado.'", async () => {
    fetchResumoConciliacao.mockResolvedValue({
      rodada: null,
      pendencias: Object.fromEntries(
        Object.keys(RESUMO.pendencias).map((k) => [k, par(0, 0)]),
      ),
    });
    render(<AbaConciliacao />);
    expect(
      await screen.findByText("Ainda não conciliado."),
    ).toBeInTheDocument();
  });

  it("começa em 'Recebido, aberto no Tiny' e troca de tipo chama fetchPendencias com o tipo", async () => {
    render(<AbaConciliacao />);
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenCalledWith(
        expect.objectContaining({ tipo: "recebido_aberto", pagina: 1 }),
      ),
    );
    fireEvent.change(screen.getByLabelText("Tipo de pendência"), {
      target: { value: "nota_sem_titulo" },
    });
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenLastCalledWith(
        expect.objectContaining({ tipo: "nota_sem_titulo", pagina: 1 }),
      ),
    );
  });

  it("destaca o casamento provável e mostra o critério com a legenda", async () => {
    render(<AbaConciliacao />);
    expect(await screen.findByText("conferir")).toBeInTheDocument();
    expect(screen.getByText("Cliente Alfa")).toBeInTheDocument();
    expect(screen.getByTitle("boleto sem CNPJ (provável)")).toHaveTextContent(
      "R3",
    );
  });

  it("pinta a linha do provável e deixa a do forte sem cor", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [
        {
          ...PENDENCIAS.itens[0],
          forca: "forte",
          criterio: "R1",
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            id: 2,
            nome: "Cliente Forte",
          },
        },
        PENDENCIAS.itens[0],
      ],
    });
    render(<AbaConciliacao />);
    expect((await screen.findByText("Cliente Alfa")).closest("tr")).toHaveClass(
      "bg-tint-success",
    );
    expect(screen.getByText("Cliente Forte").closest("tr")).not.toHaveClass(
      "bg-tint-success",
    );
  });

  it("no a receber em aberto pinta tudo que já bateu no banco, forte também", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [
        {
          ...PENDENCIAS.itens[0],
          forca: null,
          criterio: null,
          movimento: null,
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            id: 3,
            nome: "Cliente Sem Banco",
          },
        },
        {
          ...PENDENCIAS.itens[0],
          forca: "forte",
          criterio: "R1",
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            id: 2,
            nome: "Cliente Forte",
          },
        },
        PENDENCIAS.itens[0],
      ],
    });
    render(<AbaConciliacao />);
    fireEvent.change(await screen.findByLabelText("Tipo de pendência"), {
      target: { value: "receber_em_aberto" },
    });
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenLastCalledWith(
        expect.objectContaining({ tipo: "receber_em_aberto", pagina: 1 }),
      ),
    );
    expect(
      screen.getByRole("option", { name: "A receber em aberto (9)" }),
    ).toBeInTheDocument();
    expect(
      (await screen.findByText("Cliente Forte")).closest("tr"),
    ).toHaveClass("bg-tint-success");
    expect(screen.getByText("Cliente Alfa").closest("tr")).toHaveClass(
      "bg-tint-success",
    );
    expect(screen.getByText("Cliente Sem Banco").closest("tr")).not.toHaveClass(
      "bg-tint-success",
    );
    expect(screen.getByLabelText("Banco")).toBeDisabled();
  });

  it("casamento forte tem o selo 'forte' e o critério, nunca 'certo'", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [{ ...PENDENCIAS.itens[0], forca: "forte", criterio: "R1R" }],
    });
    render(<AbaConciliacao />);
    expect(await screen.findByText("forte")).toBeInTheDocument();
    expect(screen.queryByText("certo")).not.toBeInTheDocument();
    expect(screen.getByTitle("filial pela raiz do CNPJ")).toHaveTextContent(
      "R1R",
    );
  });

  it("baixado sem movimento mostra a liquidação", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [
        {
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            situacao: "pago",
            liquidacao: "2026-11-26",
          },
          movimento: null,
          forca: null,
          criterio: null,
          vencido: null,
        },
      ],
    });
    render(<AbaConciliacao />);
    expect(
      await screen.findByText(/liquidado 26\/11\/2026/),
    ).toBeInTheDocument();
  });

  it("desabilita o banco nos tipos sem movimento", async () => {
    render(<AbaConciliacao />);
    const banco = screen.getByLabelText("Banco");
    expect(banco).not.toBeDisabled();
    fireEvent.change(banco, { target: { value: "Itaú" } });
    fireEvent.change(screen.getByLabelText("Tipo de pendência"), {
      target: { value: "faturado_nao_recebido" },
    });
    expect(screen.getByLabelText("Banco")).toBeDisabled();
    await waitFor(() =>
      expect(fetchPendencias.mock.lastCall?.[0]).toMatchObject({
        tipo: "faturado_nao_recebido",
      }),
    );
    expect(fetchPendencias.mock.lastCall?.[0].banco).toBeUndefined();
  });

  it("apagar o texto da busca limpa o filtro sem Enter", async () => {
    render(<AbaConciliacao />);
    const campo = screen.getByLabelText("Buscar pendência");
    fireEvent.change(campo, { target: { value: "alfa" } });
    fireEvent.submit(campo);
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenLastCalledWith(
        expect.objectContaining({ busca: "alfa" }),
      ),
    );
    const chamadas = fetchPendencias.mock.calls.length;
    fireEvent.change(campo, { target: { value: "" } });
    await waitFor(() =>
      expect(fetchPendencias.mock.calls.length).toBeGreaterThan(chamadas),
    );
    expect(fetchPendencias.mock.lastCall?.[0].busca).toBeUndefined();
  });

  it("mostra o total das retiradas do sócio", async () => {
    render(<AbaConciliacao />);
    expect(await screen.findByText("Retiradas do sócio")).toBeInTheDocument();
    expect((await screen.findAllByText("R$ 800,00")).length).toBeGreaterThan(0);
    expect(await screen.findByText(/Sócio Beta/)).toBeInTheDocument();
  });

  it("explica os critérios da tabela de qualidade", async () => {
    render(<AbaConciliacao />);
    expect(
      (await screen.findAllByText("mesmo CNPJ, valor e data")).length,
    ).toBe(2);
    expect(
      screen.getByText("valor e data, sem CNPJ (provável)"),
    ).toBeInTheDocument();
  });

  it("mostra Alert quando a API falha", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    fetchResumoConciliacao.mockRejectedValue(new Error("falhou"));
    render(<AbaConciliacao />);
    expect(
      await screen.findByText("A conciliação não carregou"),
    ).toBeInTheDocument();
  });
});
