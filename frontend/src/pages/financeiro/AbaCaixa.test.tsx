import type React from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

// O recharts mede a caixa com ResizeObserver, que o jsdom não tem; o gráfico
// não é o que se testa aqui.
vi.mock("recharts", () => {
  const caixa = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  const semDesenho = () => null;
  return {
    ResponsiveContainer: caixa,
    LineChart: caixa,
    Line: semDesenho,
    ReferenceLine: semDesenho,
    CartesianGrid: semDesenho,
    XAxis: semDesenho,
    YAxis: semDesenho,
    Tooltip: semDesenho,
    Legend: semDesenho,
    BarChart: caixa,
    Bar: semDesenho,
    Cell: semDesenho,
  };
});

import AbaCaixa from "./AbaCaixa";
import { formatarMoeda } from "./financeiro";

const fetchProjecaoDoCaixa = vi.hoisted(() => vi.fn());
const fetchAlertasDeSaida = vi.hoisted(() => vi.fn());
const fetchSemanaPeloBanco = vi.hoisted(() => vi.fn());
const fetchMesPeloBanco = vi.hoisted(() => vi.fn());
const fetchLancamentoNoTiny = vi.hoisted(() => vi.fn());
vi.mock("../../services/caixa", () => ({
  fetchProjecaoDoCaixa,
  fetchAlertasDeSaida,
  fetchSemanaPeloBanco,
  fetchMesPeloBanco,
  fetchLancamentoNoTiny,
}));

/** O `Intl` separa "R$" do número com espaço duro, que o matcher de texto normaliza. */
const moeda = (v: number) => formatarMoeda(v).replace(/\s/g, " ");

const HOJE = new Date("2026-12-09T15:00:00Z");

const semana = (n: number, inicio: string) => ({
  semana: n,
  inicio_semana: inicio,
  fim_semana: inicio,
  entrada_total: 1000,
  saida_total: 500,
  fluxo_acumulado: 100,
  fluxo_acumulado_conservador: 50,
  saldo_projetado: 287000,
  saldo_projetado_conservador: 200000,
  confianca: null,
});

const PROJECAO = {
  saldo: {
    saldo_inicial: 287000,
    saldo_lido_em: "2026-12-09T12:00:00Z",
    saldo_motivo: null,
    bancos_somados: "Itaú, Santander",
    piso_sugerido: 350000,
    semanas_de_extrato: 8,
  },
  semanas: [semana(0, "2026-12-07"), semana(1, "2026-12-14")],
  semana_abaixo_do_piso: 0,
  bancos: [
    { banco: "Itaú", atualizado_em: "2026-12-09T12:00:00Z" },
    { banco: "Santander", atualizado_em: "2026-12-07T12:00:00Z" },
    { banco: "Bradesco", atualizado_em: null },
  ],
  dbt_em: "2026-12-09T14:05:00Z",
};

const alerta = (id: string, gravidade: string, extra = {}) => ({
  alerta_id: id,
  tipo: "valor_atipico",
  gravidade,
  data: "2026-12-08",
  valor: 12345.67,
  contraparte_nome: "Fornecedora Exemplo Ltda",
  banco: "Itaú",
  natureza: null,
  explicacao: `Explicação inteira do alerta ${id}`,
  tem_conta_no_tiny: false,
  ...extra,
});

const ALERTAS = {
  alertas: [
    alerta("a1", "alta"),
    alerta("a2", "alta", { data: "2026-12-05", banco: "Santander" }),
    alerta("a3", "media", { data: "2026-12-03" }),
  ],
  dbt_em: null,
};

const pelaSemana = (
  inicio: string,
  fim: string,
  completa: boolean,
  extra = {},
) => ({
  semana: inicio,
  semana_fim: fim,
  semana_completa: completa,
  entradas_clientes: 100000,
  saidas_operacionais: -60000,
  impostos: -10000,
  amortizacao_de_divida: 0,
  importacao: 0,
  dividendos: 0,
  variacao_extrato: 30000,
  pago_sem_tiny: 54,
  pago_sem_tiny_valor: 12345.67,
  recebido_ainda_sem_baixa: 4,
  recebido_ainda_sem_baixa_valor: 4321.5,
  alertas_novos: 1,
  alertas_altos: 1,
  ...extra,
});

const SEMANAS_BANCO = {
  semanas: [
    pelaSemana("2026-12-07", "2026-12-13", false),
    pelaSemana("2026-11-30", "2026-12-06", true, { entradas_clientes: 110000 }),
    pelaSemana("2026-11-23", "2026-11-29", true),
    pelaSemana("2026-11-16", "2026-11-22", true),
  ],
  dbt_em: null,
};

const pelaMes = (mes: string, completo: boolean, extra = {}) => ({
  mes,
  mes_completo: completo,
  entradas_clientes: 500000,
  receita_bruta_papel: 450000,
  diferenca_receita: 50000,
  saidas_operacionais: -300000,
  despesa_operacional_papel: -280000,
  impostos: -40000,
  impostos_papel: null,
  resultado_caixa: 120000,
  resultado_papel_sem_cmv: 90000,
  diferenca_resultado: 30000,
  papel_provisorio: false,
  pct_saida_classificada_pelo_tiny: 0.01,
  pct_saida_por_palpite: 0.81,
  pct_saida_sem_classificacao: 0.09,
  ...extra,
});

const MESES_BANCO = {
  meses: [
    pelaMes("2026-12-01", false, { entradas_clientes: 1000 }),
    pelaMes("2026-11-01", true, { papel_provisorio: true }),
    pelaMes("2026-10-01", true),
  ],
  dbt_em: null,
};

const LANCAMENTO_VAZIO = {
  inicio: "2026-10-01",
  naturezas: [
    "fornecedor",
    "imposto",
    "folha",
    "cartao",
    "importacao",
    "outros",
  ],
  linhas: [],
  meses: [],
  dbt_em: null,
};

const naturezaDoMes = (mes: string, natureza: string, extra = {}) => ({
  mes,
  natureza,
  movimentos: 10,
  valor_total: 100000,
  movimentos_sem_tiny: 4,
  valor_sem_tiny: 25000,
  pct_sem_tiny: 25,
  mediana_dias_ate_lancar: 12.5,
  ...extra,
});

const LANCAMENTO = {
  ...LANCAMENTO_VAZIO,
  linhas: [
    naturezaDoMes("2026-11-01", "fornecedor"),
    naturezaDoMes("2026-11-01", "cartao", {
      valor_sem_tiny: 60132.87,
      pct_sem_tiny: 100,
      mediana_dias_ate_lancar: null,
    }),
    naturezaDoMes("2026-10-01", "imposto", { mediana_dias_ate_lancar: 1 }),
  ],
  meses: [
    {
      mes: "2026-09-01",
      valor_total: 1000,
      valor_sem_tiny: 500,
      pct_sem_tiny: 50,
      na_lista: false,
    },
    {
      mes: "2026-10-01",
      valor_total: 100000,
      valor_sem_tiny: 25000,
      pct_sem_tiny: 25,
      na_lista: true,
    },
    {
      mes: "2026-12-01",
      valor_total: 50000,
      valor_sem_tiny: 40000,
      pct_sem_tiny: 80,
      na_lista: true,
    },
  ],
  dbt_em: "2026-12-09T14:05:00Z",
};

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(HOJE);
  fetchProjecaoDoCaixa.mockReset();
  fetchAlertasDeSaida.mockReset();
  fetchAlertasDeSaida.mockResolvedValue({ alertas: [], dbt_em: null });
  fetchSemanaPeloBanco.mockReset();
  fetchSemanaPeloBanco.mockResolvedValue({ semanas: [], dbt_em: null });
  fetchMesPeloBanco.mockReset();
  fetchMesPeloBanco.mockResolvedValue({ meses: [], dbt_em: null });
  fetchLancamentoNoTiny.mockReset();
  fetchLancamentoNoTiny.mockResolvedValue(LANCAMENTO_VAZIO);
});

describe("AbaCaixa", () => {
  it("diz embaixo do gráfico quanto a projeção errou no backtest; sem viés, sem a linha", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue({
      ...PROJECAO,
      vies: { entrada: 0.055, saida: -0.083, origens_entrada: 10, origens_saida: 7 },
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(/errou em média 6% para mais na entrada e 8% para menos na saída/),
    ).toBeInTheDocument();
    cleanup();
    fetchProjecaoDoCaixa.mockResolvedValue({ ...PROJECAO, vies: null });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText(moeda(287000))).toBeInTheDocument();
    expect(screen.queryByText(/errou em média/)).toBeNull();
  });

  it("com saldo: saldo, mínimo, aviso e bancos não lidos hoje", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText(moeda(287000))).toBeInTheDocument();
    expect(screen.getByText(moeda(350000))).toBeInTheDocument();
    expect(
      screen.getByText(
        "Esta semana já fica abaixo do mínimo no cenário pessimista",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Santander lido em 07/12")).toHaveAttribute(
      "data-destaque",
      "true",
    );
    expect(screen.getByText("Banco Bradesco sem leitura")).toHaveAttribute(
      "data-destaque",
      "true",
    );
    expect(screen.getByText("Santander lido em 07/12")).toHaveClass(
      "text-danger",
    );
    expect(screen.getByText("Banco Bradesco sem leitura")).toHaveClass(
      "text-danger",
    );
    expect(screen.getByText("Itaú lido em 09/12")).not.toHaveAttribute(
      "data-destaque",
    );
    expect(screen.getByText("Itaú lido em 09/12")).not.toHaveClass(
      "text-danger",
    );
  });

  it("sem saldo: mostra o motivo e a frase, sem aviso de mínimo", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue({
      ...PROJECAO,
      saldo: {
        ...PROJECAO.saldo,
        saldo_inicial: null,
        piso_sugerido: null,
        saldo_motivo: "Santander sem leitura recente",
      },
      semana_abaixo_do_piso: null,
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText("Santander sem leitura recente"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Sem o saldo de hoje não dá para dizer se o caixa fura o mínimo; o gráfico mostra quanto entra e sai somado nas próximas semanas.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/abaixo do mínimo/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /semanas/i }));
    expect(
      await screen.findByText("Fluxo acumulado provável"),
    ).toBeInTheDocument();
    expect(screen.getByText("Fluxo acumulado pessimista")).toBeInTheDocument();
    expect(screen.queryByText("Saldo provável")).not.toBeInTheDocument();
  });

  it("mostra quando o saldo foi lido e a confiança de cada semana", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue({
      ...PROJECAO,
      semanas: [
        { ...semana(0, "2026-12-07"), confianca: "alta" },
        semana(1, "2026-12-14"),
        { ...semana(2, "2026-12-21"), confianca: "media" },
        { ...semana(3, "2026-12-28"), confianca: "baixa" },
      ],
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText("lido 09/12 09:00 · Itaú, Santander"),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /semanas/i }));
    expect(await screen.findByText("Confiança")).toBeInTheDocument();
    const linhas = screen.getAllByRole("row");
    expect(linhas[1]).toHaveTextContent("Alta");
    expect(linhas[2]).toHaveTextContent("—");
    expect(linhas[3]).toHaveTextContent("Média");
    expect(linhas[4]).toHaveTextContent("Baixa");
    expect(screen.getByText("Saldo provável")).toBeInTheDocument();
  });

  it("erro de rede vira Alert", async () => {
    fetchProjecaoDoCaixa.mockRejectedValue(new Error("rede"));
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Não foi possível carregar o caixa. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
  });

  it("cabeçalho com a hora do dbt em Brasília", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText("Dados montados às 11:05 de 09/12"),
    ).toBeInTheDocument();
  });

  it("dbt_em nulo: sem cabeçalho", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue({ ...PROJECAO, dbt_em: null });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    await screen.findByText(moeda(287000));
    expect(screen.queryByText(/Dados montados/)).not.toBeInTheDocument();
  });

  it("tabela das semanas recolhida por padrão", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    await screen.findByText(moeda(287000));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /semanas/i }));
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });

  it("falha dos alertas não derruba o bloco do caixa", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchAlertasDeSaida.mockRejectedValue(new Error("rede"));
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Não foi possível carregar os alertas de saída. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(moeda(287000))).toBeInTheDocument();
    expect(
      screen.queryByText(/Não foi possível carregar o caixa/),
    ).not.toBeInTheDocument();
  });

  it("falha da projeção não derruba os alertas", async () => {
    fetchProjecaoDoCaixa.mockRejectedValue(new Error("rede"));
    fetchAlertasDeSaida.mockResolvedValue(ALERTAS);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Não foi possível carregar o caixa. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
    expect(
      await screen.findByText("Explicação inteira do alerta a1"),
    ).toBeInTheDocument();
  });
});

describe("AlertasDeSaida", () => {
  it("gravidade baixa não entra na contagem de médios", async () => {
    fetchAlertasDeSaida.mockResolvedValue({
      alertas: [
        alerta("a1", "alta"),
        alerta("a3", "media"),
        alerta("a5", "baixa"),
      ],
      dbt_em: null,
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("1 alto · 1 médio")).toBeInTheDocument();
  });

  beforeEach(() => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchAlertasDeSaida.mockResolvedValue(ALERTAS);
  });

  it("cabeçalho com a contagem por gravidade", async () => {
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("Alertas de saída")).toBeInTheDocument();
    expect(screen.getByText("2 altos · 1 médio")).toBeInTheDocument();
  });

  it("singular e plural certos", async () => {
    fetchAlertasDeSaida.mockResolvedValue({
      alertas: [
        alerta("a1", "alta"),
        alerta("a3", "media"),
        alerta("a4", "media"),
      ],
      dbt_em: null,
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("1 alto · 2 médios")).toBeInTheDocument();
  });

  it("cada linha mostra gravidade, data, valor, contraparte, banco e a explicação", async () => {
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    await screen.findByText("Explicação inteira do alerta a1");
    const linhas = screen.getAllByRole("row");
    // cabeçalho + 3 alertas (a tabela das semanas está recolhida)
    expect(linhas).toHaveLength(4);
    const primeira = linhas[1];
    expect(primeira).toHaveTextContent("Alta");
    expect(primeira).toHaveTextContent("08/12");
    expect(primeira.textContent!.replace(/\s/g, " ")).toContain(
      moeda(12345.67),
    );
    expect(primeira).toHaveTextContent("Fornecedora Exemplo Ltda");
    expect(primeira).toHaveTextContent("Itaú");
    expect(primeira).toHaveTextContent("Explicação inteira do alerta a1");
    expect(linhas[3]).toHaveTextContent("Média");
  });

  it("filtro Só altas esconde as médias e Todas as traz de volta", async () => {
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    await screen.findByText("Explicação inteira do alerta a3");
    fireEvent.click(screen.getByLabelText("Só altas"));
    expect(
      screen.queryByText("Explicação inteira do alerta a3"),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText("Explicação inteira do alerta a1"),
    ).toBeInTheDocument();
    fireEvent.click(screen.getByLabelText("Todas"));
    expect(
      screen.getByText("Explicação inteira do alerta a3"),
    ).toBeInTheDocument();
  });

  it("lista vazia mostra a mensagem", async () => {
    fetchAlertasDeSaida.mockResolvedValue({ alertas: [], dbt_em: null });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText("Nenhuma saída fora do padrão."),
    ).toBeInTheDocument();
  });

  it("Só altas sem altas mostra a mesma mensagem", async () => {
    fetchAlertasDeSaida.mockResolvedValue({
      alertas: [alerta("a3", "media")],
      dbt_em: null,
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    await screen.findByText("Explicação inteira do alerta a3");
    fireEvent.click(screen.getByLabelText("Só altas"));
    expect(
      screen.getByText("Nenhuma saída fora do padrão."),
    ).toBeInTheDocument();
  });

  it("semana pelo banco: comparação, pendências e alertas", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchSemanaPeloBanco.mockResolvedValue(SEMANAS_BANCO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("Semana pelo banco")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Semana de 30/11 a 06/12 contra a média das 2 anteriores",
      ),
    ).toBeInTheDocument();
    const linha = screen.getByText("Entradas de clientes").closest("tr")!;
    expect(linha).toHaveTextContent(moeda(110000));
    expect(linha).toHaveTextContent(moeda(100000));
    expect(linha).toHaveTextContent("+10%");
    expect(
      screen.getByText(`Pago sem conta no Tiny: 54 · ${moeda(12345.67)}`),
    ).toBeInTheDocument();
    expect(
      screen.getByText(`Recebido sem baixa: 4 · ${moeda(4321.5)}`),
    ).toBeInTheDocument();
    expect(screen.getByText("Alertas: 1 novo · 1 alto")).toBeInTheDocument();
    expect(
      screen.getByText(
        `Até agora (semana de 07/12): entradas de clientes ${moeda(100000)} · saídas operacionais ${moeda(-60000)}`,
      ),
    ).toBeInTheDocument();
  });

  it("semana pelo banco: com uma só anterior, fala no singular", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchSemanaPeloBanco.mockResolvedValue({
      semanas: [
        pelaSemana("2026-11-30", "2026-12-06", true),
        pelaSemana("2026-11-23", "2026-11-29", true),
      ],
      dbt_em: null,
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Semana de 30/11 a 06/12 contra a semana anterior",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/Até agora/)).not.toBeInTheDocument();
  });

  it("spinner segue visível se um bloco anterior falhou e outro ainda carrega", async () => {
    fetchProjecaoDoCaixa.mockRejectedValue(new Error("rede"));
    fetchSemanaPeloBanco.mockReturnValue(new Promise(() => {}));
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    await screen.findByText(/Não foi possível carregar o caixa/);
    await screen.findByText("Explicação inteira do alerta a1");
    expect(screen.getByRole("status")).toBeInTheDocument();
  });

  it("semana pelo banco sem média: avisa que falta histórico", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchSemanaPeloBanco.mockResolvedValue({
      semanas: [pelaSemana("2026-11-30", "2026-12-06", true)],
      dbt_em: null,
    });
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText("Sem histórico para comparar."),
    ).toBeInTheDocument();
  });

  it("falha da semana pelo banco vira Alert e os outros blocos seguem", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchSemanaPeloBanco.mockRejectedValue(new Error("rede"));
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Não foi possível carregar a semana pelo banco. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText(moeda(287000))).toBeInTheDocument();
  });

  it("mes pelo banco: banco contra Tiny, selos e qualidade", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchMesPeloBanco.mockResolvedValue(MESES_BANCO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText("Mês pelo banco × Tiny"),
    ).toBeInTheDocument();
    for (const t of [
      "Entradas de clientes",
      "Receita no Tiny",
      "Resultado pelo banco",
      "Resultado no Tiny (sem CMV)",
      "Diferença",
      "Saídas operacionais",
      "Despesa no Tiny",
      "Impostos",
      "Impostos no Tiny",
    ]) {
      expect(screen.getAllByText(t).length).toBeGreaterThan(0);
    }
    const linhaNov = screen.getByText("Nov/2026").closest("tr")!;
    expect(linhaNov).toHaveTextContent(moeda(-300000));
    expect(linhaNov).toHaveTextContent(moeda(-280000));
    expect(linhaNov).toHaveTextContent(moeda(-40000));
    expect(linhaNov).toHaveTextContent("—");
    expect(screen.getAllByText("mês incompleto")).toHaveLength(1);
    expect(screen.getAllByText("papel provisório")).toHaveLength(1);
    expect(
      screen.getAllByText(
        "Saídas: 1% pelo Tiny · 81% por palpite · 9% sem classificação",
      ).length,
    ).toBeGreaterThan(0);
    expect(
      screen.getByText(/O banco mostra o dinheiro que entrou/),
    ).toBeInTheDocument();
  });

  it("falha do mes pelo banco vira Alert e os outros blocos seguem", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    fetchMesPeloBanco.mockRejectedValue(new Error("rede"));
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Não foi possível carregar o mês pelo banco. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText(moeda(287000))).toBeInTheDocument();
  });

  it("o botão Ver no extrato de cada linha entrega o alerta", async () => {
    const aoVer = vi.fn();
    render(<AbaCaixa onVerNoExtrato={aoVer} />);
    await screen.findByText("Explicação inteira do alerta a1");
    const botoes = screen.getAllByRole("button", { name: /Ver no extrato/ });
    expect(botoes).toHaveLength(3);
    expect(botoes[1]).toHaveAccessibleName(/Ver no extrato: .* em 05\/12/);
    fireEvent.click(botoes[1]);
    expect(aoVer).toHaveBeenCalledWith(
      expect.objectContaining({ alerta_id: "a2", banco: "Santander" }),
    );
  });
});

describe("Lançamento no Tiny", () => {
  beforeEach(() => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
  });

  it("por mês e natureza: sem conta no Tiny, % e mediana de dias", async () => {
    fetchLancamentoNoTiny.mockResolvedValue(LANCAMENTO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("Lançamento no Tiny")).toBeInTheDocument();
    const linhas = screen.getAllByRole("row");
    // cabeçalho + 3 linhas (as outras tabelas estão vazias ou recolhidas)
    expect(linhas).toHaveLength(4);
    const fornecedor = linhas[1];
    expect(fornecedor).toHaveTextContent("Nov/2026");
    expect(fornecedor).toHaveTextContent("Fornecedor");
    expect(fornecedor.textContent!.replace(/\s/g, " ")).toContain(moeda(25000));
    expect(fornecedor).toHaveTextContent("25,0%");
    expect(fornecedor).toHaveTextContent("12,5 dias");
    const cartao = linhas[2];
    expect(cartao).toHaveTextContent("Cartão");
    expect(cartao.textContent!.replace(/\s/g, " ")).toContain(moeda(60132.87));
    expect(cartao).toHaveTextContent("100,0%");
    expect(cartao).toHaveTextContent("—");
    expect(linhas[3]).toHaveTextContent("Out/2026");
    expect(linhas[3]).toHaveTextContent("1 dia");
    expect(
      screen.getByText(/mesmo corte da lista "Lançar no Tiny"/),
    ).toBeInTheDocument();
    expect(screen.getByText(/desde 01\/10\/2026/)).toBeInTheDocument();
  });

  it("gráfico avisa o mês fora do corte, o parcial e o IOF dentro de imposto", async () => {
    fetchLancamentoNoTiny.mockResolvedValue(LANCAMENTO);
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("Lançamento no Tiny")).toBeInTheDocument();
    expect(
      screen.getByText(/Set\/26 fica fora do corte da lista/),
    ).toBeInTheDocument();
    expect(screen.getByText(/Dez\/26 ainda está em curso/)).toBeInTheDocument();
    expect(screen.getByText(/IOF fica dentro de "imposto"/)).toBeInTheDocument();
  });

  it("sem dado: mensagem no lugar da tabela", async () => {
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(await screen.findByText("Lançamento no Tiny")).toBeInTheDocument();
    expect(
      screen.getByText("Ainda não há lançamento no Tiny para medir."),
    ).toBeInTheDocument();
  });

  it("falha vira Alert e os outros blocos seguem", async () => {
    fetchLancamentoNoTiny.mockRejectedValue(new Error("rede"));
    render(<AbaCaixa onVerNoExtrato={vi.fn()} />);
    expect(
      await screen.findByText(
        "Não foi possível carregar o lançamento no Tiny. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
    expect(await screen.findByText(moeda(287000))).toBeInTheDocument();
  });
});
