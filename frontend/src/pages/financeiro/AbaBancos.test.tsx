import type React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AbaBancos from "./AbaBancos";

vi.mock("recharts", () => {
  const caixa = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  const semDesenho = () => null;
  return {
    ResponsiveContainer: caixa,
    LineChart: caixa,
    Line: semDesenho,
    CartesianGrid: semDesenho,
    XAxis: semDesenho,
    YAxis: semDesenho,
    Tooltip: semDesenho,
    Legend: semDesenho,
  };
});

const fetchPosicaoBancaria = vi.hoisted(() => vi.fn());
const fetchSaldoDiario = vi.hoisted(() => vi.fn());
const fetchExtrato = vi.hoisted(() => vi.fn());
vi.mock("../../services/bancos", () => ({
  fetchPosicaoBancaria,
  fetchSaldoDiario,
  fetchExtrato,
}));

function banco(nome: string, extra = {}) {
  return {
    banco: nome,
    conectado: true,
    status: "UPDATED",
    erro: null,
    atualizado_na_pluggy: "2026-12-07T10:00:00Z",
    desatualizado: false,
    consentimento_expira: "2027-06-01T00:00:00Z",
    regra_confirmada: true,
    conta_corrente: 1000,
    aplicacao_automatica: 200,
    aplicacao_entra_no_disponivel: true,
    disponivel: 1200,
    investido: 300,
    cheque_especial_limite: null,
    cheque_especial_usado: null,
    cartao_fatura: 0,
    cartao_limite: 5000,
    total: 1500,
    ...extra,
  };
}

const POSICAO = {
  atualizado_em: "2026-12-07T10:00:00Z",
  totais: {
    disponivel: 1111,
    investido: 2222,
    faturas: 333,
    posicao_liquida: 4444,
    bancos_fora_do_total: [],
  },
  bancos: [
    banco("Santander"),
    banco("Itaú", {
      aplicacao_automatica: 777,
      aplicacao_entra_no_disponivel: false,
    }),
    banco("Bradesco", {
      conectado: false,
      status: null,
      conta_corrente: null,
      aplicacao_automatica: null,
      disponivel: null,
      investido: null,
      cartao_fatura: null,
      cartao_limite: null,
      total: null,
      consentimento_expira: null,
    }),
  ],
  investimentos: [],
  emprestimos: [],
};

const EXTRATO = {
  total: 1,
  pagina: 1,
  por_pagina: 50,
  itens: [
    {
      data: "2026-12-05",
      banco: "Santander",
      tipo_conta: "BANK",
      descricao: "PIX recebido",
      contraparte_nome: "Cliente Alfa",
      contraparte_documento: null,
      categoria: "Transfer - PIX",
      classe: "externo",
      valor_caixa: 250,
      status: "POSTED",
    },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  fetchPosicaoBancaria.mockResolvedValue(POSICAO);
  fetchSaldoDiario.mockResolvedValue([]);
  fetchExtrato.mockResolvedValue(EXTRATO);
});

describe("AbaBancos", () => {
  it("mostra os 4 KPIs com os totais", async () => {
    render(<AbaBancos />);
    expect(await screen.findByText("R$ 1.111,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 2.222,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 333,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 4.444,00")).toBeInTheDocument();
    expect(screen.getByText("Disponível")).toBeInTheDocument();
    expect(screen.getAllByText("Investido").length).toBeGreaterThan(0);
    expect(screen.getByText("Faturas de cartão")).toBeInTheDocument();
    expect(screen.getByText("Posição líquida")).toBeInTheDocument();
  });

  it("só mostra a aplicação automática do banco em que ela soma no disponível", async () => {
    render(<AbaBancos />);
    expect(await screen.findByText(/Saldo em conta/)).toBeInTheDocument();
    expect(screen.queryByText(/777,00/)).not.toBeInTheDocument();
  });

  it("mostra o Bradesco como não conectado", async () => {
    render(<AbaBancos />);
    expect(
      (await screen.findAllByText(/não conectado/i)).length,
    ).toBeGreaterThan(0);
  });

  it("marca como fora do total o banco conectado sem total", async () => {
    fetchPosicaoBancaria.mockResolvedValue({
      ...POSICAO,
      totais: {
        ...POSICAO.totais,
        bancos_fora_do_total: ["Banco desconhecido"],
      },
      bancos: [
        ...POSICAO.bancos,
        banco("Banco desconhecido", { disponivel: null, total: null }),
      ],
    });
    render(<AbaBancos />);
    expect(
      (await screen.findAllByText(/fora do total/i)).length,
    ).toBeGreaterThan(0);
  });

  it("avisa do banco desatualizado e mostra a data por banco", async () => {
    fetchPosicaoBancaria.mockResolvedValue({
      ...POSICAO,
      bancos: [
        banco("Santander", {
          desatualizado: true,
          atualizado_na_pluggy: "2026-12-02T12:00:00Z",
        }),
        banco("Itaú"),
      ],
    });
    render(<AbaBancos />);
    expect(
      await screen.findByText(/Santander: dados desatualizados.*02\/12\/2026/),
    ).toBeInTheDocument();
    expect(screen.getAllByText("desatualizado").length).toBe(1);
    expect(screen.getByText(/^02\/12\/2026/)).toBeInTheDocument();
  });

  it("marca investimento e empréstimo de banco fora do total", async () => {
    fetchPosicaoBancaria.mockResolvedValue({
      ...POSICAO,
      totais: { ...POSICAO.totais, bancos_fora_do_total: ["Itaú"] },
      investimentos: [
        {
          banco: "Itaú",
          nome: "CDB",
          tipo: null,
          subtipo: null,
          emissor: null,
          saldo: 10,
          taxa: null,
          vencimento: null,
        },
        {
          banco: "Santander",
          nome: "LCI",
          tipo: null,
          subtipo: null,
          emissor: null,
          saldo: 10,
          taxa: null,
          vencimento: null,
        },
      ],
      emprestimos: [
        {
          banco: "Itaú",
          produto: "Capital",
          valor_contratado: 1,
          saldo_devedor: 1,
          parcelas_total: 1,
          parcelas_pagas: 0,
          vencimento_final: null,
        },
      ],
    });
    render(<AbaBancos />);
    await screen.findByText("CDB");
    const selos = screen.getAllByText("fora do total");
    expect(selos).toHaveLength(2);
    expect(screen.getByText("LCI").closest("tr")!.textContent).not.toContain(
      "fora do total",
    );
  });

  it("extrato com falha não diz que não há lançamentos", async () => {
    fetchExtrato.mockRejectedValue(new Error("boom"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<AbaBancos />);
    expect(
      await screen.findAllByText(/Não foi possível carregar o extrato/),
    ).not.toHaveLength(0);
    expect(screen.queryByText("Nenhum lançamento encontrado.")).toBeNull();
  });

  it("a busca do extrato chama fetchExtrato com busca", async () => {
    render(<AbaBancos />);
    const campo = await screen.findByLabelText("Buscar no extrato");
    fireEvent.change(campo, { target: { value: "alfa" } });
    fireEvent.submit(campo.closest("form")!);
    await waitFor(() =>
      expect(fetchExtrato).toHaveBeenLastCalledWith(
        expect.objectContaining({ busca: "alfa" }),
      ),
    );
  });

  it("mostra Alert quando a API falha", async () => {
    fetchPosicaoBancaria.mockRejectedValue(new Error("boom"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<AbaBancos />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });

  it("filtroInicial preenche os campos e já consulta o extrato com eles", async () => {
    render(
      <AbaBancos
        filtroInicial={{
          de: "2026-11-30",
          ate: "2026-11-30",
          busca: "Fornecedora",
        }}
      />,
    );
    await waitFor(() => expect(fetchExtrato).toHaveBeenCalled());
    expect(fetchExtrato.mock.calls[0][0]).toMatchObject({
      de: "2026-11-30",
      ate: "2026-11-30",
      busca: "Fornecedora",
    });
    expect(screen.getByDisplayValue("Fornecedora")).toBeInTheDocument();
    expect(screen.getAllByDisplayValue("2026-11-30")).toHaveLength(2);
  });
});
