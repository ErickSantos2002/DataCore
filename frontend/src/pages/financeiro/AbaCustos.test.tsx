import { render, screen, waitFor, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AbaCustos from "./AbaCustos";
import { formatarMoeda } from "./financeiro";

const fetchCustoBancario = vi.hoisted(() => vi.fn());
const fetchCartoes = vi.hoisted(() => vi.fn());
const fetchDivida = vi.hoisted(() => vi.fn());
const fetchInvestimentos = vi.hoisted(() => vi.fn());
vi.mock("../../services/custos", () => ({
  fetchCustoBancario,
  fetchCartoes,
  fetchDivida,
  fetchInvestimentos,
}));

const moeda = (v: number) => formatarMoeda(v).replace(/\s/g, " ");

const divida = (id: string, origem: string, extra = {}) => ({
  divida_id: id,
  origem,
  credor: "Banco Exemplo",
  descricao: `Contrato ${id}`,
  saldo: 1000,
  parcela_valor: 100,
  parcelas_restantes: 10,
  proximo_vencimento: "2099-01-10",
  ultimo_vencimento: "2099-10-10",
  estimado: false,
  sobrepoe_tiny: false,
  lido_em: null,
  referencia: null,
  ...extra,
});

const DIVIDAS = {
  dividas: [
    divida("d1", "pluggy"),
    divida("d2", "tiny_parcelamento", {
      saldo: 2000,
      proximo_vencimento: "2020-01-10",
    }),
    divida("d3", "extrato_giro", {
      saldo: 5000,
      estimado: true,
      sobrepoe_tiny: true,
    }),
  ],
  dbt_em: "2026-12-09T14:05:00Z",
};

const CARTOES = {
  cartoes: [
    {
      conta_id: "c1",
      banco: "Banco Exemplo",
      nome: "Cartão Alfa",
      limite: 10000,
      disponivel: 7500,
      usado: 2500,
      pct_usado: 25,
      vencimento_fatura: "2026-12-20",
      lido_em: null,
    },
  ],
  gastos: [
    {
      mes: "2026-11-01",
      conta_id: "c1",
      banco: "Banco Exemplo",
      cartao: "Cartão Alfa",
      categoria_pluggy: "Viagens",
      compras: 3,
      valor: 700,
      maior_estabelecimento: "Loja Teste",
    },
    {
      mes: "2026-10-01",
      conta_id: "c1",
      banco: "Banco Exemplo",
      cartao: "Cartão Alfa",
      categoria_pluggy: "Software",
      compras: 2,
      valor: 300,
      maior_estabelecimento: null,
    },
  ],
  dbt_em: "2026-12-09T14:05:00Z",
};

const INVESTIMENTOS = {
  posicoes: [{ investimento_id: "i1", saldo: 40000 }],
  diario: [],
  dbt_em: null,
};

const BANCARIO = {
  linhas: [
    {
      mes: "2026-11-01",
      banco: "B",
      tipo_custo: "juros",
      movimentos: 1,
      valor: 250,
    },
  ],
  dbt_em: null,
};

beforeEach(() => {
  vi.clearAllMocks();
  fetchDivida.mockResolvedValue(DIVIDAS);
  fetchCartoes.mockResolvedValue(CARTOES);
  fetchInvestimentos.mockResolvedValue(INVESTIMENTOS);
  fetchCustoBancario.mockResolvedValue(BANCARIO);
});

describe("AbaCustos", () => {
  it("mostra a faixa de números", async () => {
    render(<AbaCustos />);
    expect(await screen.findByText(moeda(40000))).toBeInTheDocument();
    expect(screen.getAllByText(moeda(5000)).length).toBeGreaterThan(0);
    expect(screen.getByText(moeda(250))).toBeInTheDocument();
    expect(
      screen.getByText(`${moeda(2500)} de ${moeda(10000)}`),
    ).toBeInTheDocument();
  });

  it("mostra a dívida com selos e o aviso de não somar", async () => {
    render(<AbaCustos />);
    expect(
      await screen.findByText(
        "Não some as linhas: o mesmo contrato pode aparecer no Tiny e no extrato.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Banco (Pluggy)")).toBeInTheDocument();
    expect(screen.getAllByText("Parcelamento no Tiny").length).toBeGreaterThan(
      0,
    );
    expect(screen.getAllByText("Giro pelo extrato").length).toBeGreaterThan(0);
    expect(screen.getByText("estimado")).toBeInTheDocument();
    expect(screen.getByText("também no Tiny")).toBeInTheDocument();
  });

  it("vencimento passado de linha do Tiny leva a dica, sem estilo de atraso", async () => {
    render(<AbaCustos />);
    const dica = await screen.findByText(
      "parcela paga no banco e não baixada no Tiny?",
    );
    expect(dica).toBeInTheDocument();
    expect(dica.closest("td")?.className ?? "").not.toMatch(/danger/);
    expect(dica.className).not.toMatch(/danger/);
    // Só a linha do Tiny com data passada: uma dica.
    expect(
      screen.getAllByText("parcela paga no banco e não baixada no Tiny?"),
    ).toHaveLength(1);
  });

  it("mostra cartões com barra de percentual usado e gastos", async () => {
    render(<AbaCustos />);
    expect(await screen.findByText("25% usado")).toBeInTheDocument();
    expect(screen.getByText("Viagens")).toBeInTheDocument();
    expect(screen.getByText(/Loja Teste/)).toBeInTheDocument();
  });

  it("bloco vazio mostra ainda sem dados do dbt", async () => {
    fetchDivida.mockResolvedValue({ dividas: [], dbt_em: null });
    fetchCartoes.mockResolvedValue({ cartoes: [], gastos: [], dbt_em: null });
    render(<AbaCustos />);
    await waitFor(() =>
      expect(screen.getAllByText(/ainda sem dados do dbt/i)).toHaveLength(2),
    );
  });

  it("cartões rejeitados não derrubam a dívida", async () => {
    fetchCartoes.mockRejectedValue(new Error("falhou"));
    render(<AbaCustos />);
    expect(
      await screen.findByText(/Não foi possível carregar os cartões/),
    ).toBeInTheDocument();
    expect(screen.getByText("Banco (Pluggy)")).toBeInTheDocument();
    expect(within(document.body).getByText("Dívida")).toBeInTheDocument();
  });
});
