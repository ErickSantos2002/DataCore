import type React from "react";
import { render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import AbaCustos from "./AbaCustos";
import { formatarMoeda } from "./financeiro";

// O recharts mede a caixa com ResizeObserver, que o jsdom não tem; o gráfico
// não é o que se testa aqui (o rótulo acessível da caixa é).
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
  };
});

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
  posicoes: [
    {
      investimento_id: "i1",
      banco: "Banco Exemplo",
      tipo: "FIXED_INCOME",
      subtipo: "CDB",
      nome: "CDB Teste",
      emissor: "Emissor Teste",
      saldo: 40000,
      taxa: 103,
      tipo_taxa: "CDI",
      vencimento: "2027-05-20",
      data_posicao: "2026-12-10",
    },
    {
      investimento_id: "i2",
      banco: "Banco Exemplo",
      tipo: null,
      subtipo: "LCI",
      nome: null,
      emissor: null,
      saldo: null,
      taxa: null,
      tipo_taxa: null,
      vencimento: null,
      data_posicao: null,
    },
  ],
  diario: [],
  dbt_em: null,
};

const diarioDe = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    investimento_id: "i1",
    data_posicao: `2026-12-${String(i + 1).padStart(2, "0")}`,
    saldo: 40000 + i,
  }));

const linhaBancaria = (
  mes: string,
  banco: string,
  tipo: string,
  valor: number,
) => ({
  mes,
  banco,
  tipo_custo: tipo,
  movimentos: 1,
  valor,
});

const BANCARIO = {
  linhas: [
    linhaBancaria("2026-11-01", "Banco B", "juros", 250),
    linhaBancaria("2026-11-01", "Banco B", "iof", 50),
    linhaBancaria("2026-10-01", "Banco C", "juros", 100),
    linhaBancaria("2026-12-01", "Banco B", "tarifa_conta", 30),
  ],
  dbt_em: null,
};

beforeEach(() => {
  // Só o relógio: o "mês corrente" e o "(parcial)" dependem da data de hoje.
  vi.useFakeTimers({ toFake: ["Date"], now: new Date("2026-12-10T15:00:00Z") });
  vi.clearAllMocks();
  fetchDivida.mockResolvedValue(DIVIDAS);
  fetchCartoes.mockResolvedValue(CARTOES);
  fetchInvestimentos.mockResolvedValue(INVESTIMENTOS);
  fetchCustoBancario.mockResolvedValue(BANCARIO);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("AbaCustos", () => {
  it("mostra a faixa de números", async () => {
    render(<AbaCustos />);
    expect((await screen.findAllByText(moeda(40000))).length).toBeGreaterThan(
      0,
    );
    expect(screen.getAllByText(moeda(5000)).length).toBeGreaterThan(0);
    expect(screen.getAllByText(moeda(400)).length).toBeGreaterThan(0);
    expect(
      screen.getByText("12 meses fechados (sem o mês corrente)"),
    ).toBeInTheDocument();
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

  it("custo bancário: mês × tipo com totais, parcial e nota", async () => {
    render(<AbaCustos />);
    const tabela = (await screen.findByText("Tarifa da conta")).closest(
      "table",
    )!;
    const t = within(tabela);
    expect(t.getByText("Tarifa do cartão")).toBeInTheDocument();
    expect(t.getByText("IOF do cartão")).toBeInTheDocument();
    const nov = t.getByText("Nov/26").closest("tr")!;
    expect(within(nov).getByText(moeda(250))).toBeInTheDocument();
    expect(within(nov).getByText(moeda(300))).toBeInTheDocument(); // total da linha
    expect(t.getByText("(parcial)")).toBeInTheDocument();
    const dez = t.getByText("Dez/26").closest("tr")!;
    expect(within(dez).getAllByText(moeda(30)).length).toBe(2);
    const totais = t.getByText("Total", { selector: "span" }).closest("tr")!;
    expect(within(totais).getByText(moeda(430))).toBeInTheDocument(); // juros 350 + iof 50 + tarifa da conta 30
    expect(
      screen.getByText("Pagamento de fatura não é custo; está em Cartões."),
    ).toBeInTheDocument();
    const porBanco = screen.getByText("Total por banco nos meses da tabela")
      .nextElementSibling as HTMLElement;
    const doBanco = (nome: string) =>
      within(within(porBanco).getByText(nome).closest("tr")!);
    expect(doBanco("Banco C").getByText(moeda(100))).toBeInTheDocument();
    expect(doBanco("Banco B").getByText(moeda(330))).toBeInTheDocument();
    // Célula sem movimento: "—", não R$ 0,00.
    expect(within(nov).getAllByText("—").length).toBeGreaterThan(0);
    expect(within(tabela).queryByText(/R\$\s*0,00/)).not.toBeInTheDocument();
  });

  it("investimentos: taxa legível, traços em nulos e posição DD/MM", async () => {
    render(<AbaCustos />);
    expect(await screen.findByText("103% CDI")).toBeInTheDocument();
    expect(screen.getByText("CDB Teste")).toBeInTheDocument();
    expect(screen.getByText("20/05/2027")).toBeInTheDocument();
    expect(screen.getByText("10/12")).toBeInTheDocument();
    const linhaNula = screen.getByText("LCI").closest("tr")!;
    expect(within(linhaNula).getAllByText("—").length).toBeGreaterThanOrEqual(
      4,
    );
  });

  it("investimentos com menos de 7 datas: frase e nenhum gráfico", async () => {
    fetchInvestimentos.mockResolvedValue({
      ...INVESTIMENTOS,
      diario: diarioDe(6),
    });
    render(<AbaCustos />);
    expect(
      await screen.findByText(/histórico começa em 10\/12\/2026/i),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("img", { name: /evolução do saldo/i }),
    ).not.toBeInTheDocument();
  });

  it("investimentos com 7 datas: o gráfico aparece", async () => {
    fetchInvestimentos.mockResolvedValue({
      ...INVESTIMENTOS,
      diario: diarioDe(7),
    });
    render(<AbaCustos />);
    expect(
      await screen.findByRole("img", { name: /evolução do saldo/i }),
    ).toBeInTheDocument();
    expect(screen.queryByText(/histórico começa em/i)).not.toBeInTheDocument();
  });

  it("custo bancário rejeitado não derruba os investimentos", async () => {
    fetchCustoBancario.mockRejectedValue(new Error("falhou"));
    render(<AbaCustos />);
    expect(
      await screen.findByText(/Não foi possível carregar o custo bancário/),
    ).toBeInTheDocument();
    expect(await screen.findByText("CDB Teste")).toBeInTheDocument();
  });

  it("investimentos rejeitados não derrubam o custo bancário", async () => {
    fetchInvestimentos.mockRejectedValue(new Error("falhou"));
    render(<AbaCustos />);
    expect(
      await screen.findByText(/Não foi possível carregar os investimentos/),
    ).toBeInTheDocument();
    expect(await screen.findByText("Tarifa da conta")).toBeInTheDocument();
  });

  it("gastos de cartão: mês sem gasto no cartão mostra traço, não zero", async () => {
    fetchCartoes.mockResolvedValue({
      ...CARTOES,
      gastos: [
        ...CARTOES.gastos,
        {
          ...CARTOES.gastos[0],
          conta_id: "c2",
          cartao: "Cartão Beta",
          valor: 90,
        },
      ],
    });
    render(<AbaCustos />);
    const cab = await screen.findByText("Cartão Beta", { selector: "th" });
    const tabela = cab.closest("table")!;
    const out = within(tabela).getByText("Out/26").closest("tr")!;
    expect(within(out).getByText("—")).toBeInTheDocument(); // Beta não gastou em out
    expect(within(tabela).queryByText(/R\$\s*0,00/)).not.toBeInTheDocument();
  });

  it("dois cartões de mesmo nome em bancos diferentes viram duas colunas", async () => {
    fetchCartoes.mockResolvedValue({
      ...CARTOES,
      gastos: [
        ...CARTOES.gastos,
        {
          ...CARTOES.gastos[0],
          conta_id: "c9",
          banco: "Banco Outro",
          valor: 90,
        },
      ],
    });
    render(<AbaCustos />);
    const a = await screen.findByText("Cartão Alfa (Banco Exemplo)", {
      selector: "th",
    });
    expect(
      within(a.closest("table")!).getByText("Cartão Alfa (Banco Outro)", {
        selector: "th",
      }),
    ).toBeInTheDocument();
  });

  it("sem cartão vigente mas com gastos: mostra a frase no lugar da posição", async () => {
    fetchCartoes.mockResolvedValue({ ...CARTOES, cartoes: [] });
    render(<AbaCustos />);
    expect(
      await screen.findByText("Nenhum cartão vigente."),
    ).toBeInTheDocument();
    expect(screen.getByText("Gastos dos últimos 6 meses")).toBeInTheDocument();
    expect(screen.queryByText("Vencimento da fatura")).not.toBeInTheDocument();
  });

  it("cartão com limite, usado e percentual nulos mostra traço", async () => {
    fetchCartoes.mockResolvedValue({
      ...CARTOES,
      cartoes: [
        {
          ...CARTOES.cartoes[0],
          limite: null,
          usado: null,
          pct_usado: null,
          vencimento_fatura: null,
        },
      ],
    });
    render(<AbaCustos />);
    const linha = (
      await screen.findByText("Cartão Alfa", { selector: "span" })
    ).closest("tr")!;
    expect(within(linha).getAllByText("—").length).toBeGreaterThanOrEqual(3);
    expect(within(linha).queryByText(/% usado/)).not.toBeInTheDocument();
  });
});
