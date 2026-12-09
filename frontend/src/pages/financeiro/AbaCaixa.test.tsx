import type React from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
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
  };
});

import AbaCaixa from "./AbaCaixa";
import { formatarMoeda } from "./financeiro";

const fetchProjecaoDoCaixa = vi.hoisted(() => vi.fn());
const fetchAlertasDeSaida = vi.hoisted(() => vi.fn());
vi.mock("../../services/caixa", () => ({
  fetchProjecaoDoCaixa,
  fetchAlertasDeSaida,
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

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(HOJE);
  fetchProjecaoDoCaixa.mockReset();
  fetchAlertasDeSaida.mockReset();
  fetchAlertasDeSaida.mockResolvedValue({ alertas: [], dbt_em: null });
});

describe("AbaCaixa", () => {
  it("com saldo: saldo, mínimo, aviso e bancos não lidos hoje", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    render(<AbaCaixa />);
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
    render(<AbaCaixa />);
    expect(
      await screen.findByText("Santander sem leitura recente"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Sem o saldo de hoje não dá para dizer se o caixa fura o mínimo; o gráfico mostra quanto entra e sai somado nas próximas semanas.",
      ),
    ).toBeInTheDocument();
    expect(screen.queryByText(/abaixo do mínimo/)).not.toBeInTheDocument();
  });

  it("erro de rede vira Alert", async () => {
    fetchProjecaoDoCaixa.mockRejectedValue(new Error("rede"));
    render(<AbaCaixa />);
    expect(
      await screen.findByText(
        "Não foi possível carregar o caixa. Tente de novo em instantes.",
      ),
    ).toBeInTheDocument();
  });

  it("cabeçalho com a hora do dbt em Brasília", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    render(<AbaCaixa />);
    expect(
      await screen.findByText("Dados montados às 11:05 de 09/12"),
    ).toBeInTheDocument();
  });

  it("dbt_em nulo: sem cabeçalho", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue({ ...PROJECAO, dbt_em: null });
    render(<AbaCaixa />);
    await screen.findByText(moeda(287000));
    expect(screen.queryByText(/Dados montados/)).not.toBeInTheDocument();
  });

  it("tabela das semanas recolhida por padrão", async () => {
    fetchProjecaoDoCaixa.mockResolvedValue(PROJECAO);
    render(<AbaCaixa />);
    await screen.findByText(moeda(287000));
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /semanas/i }));
    await waitFor(() => expect(screen.getByRole("table")).toBeInTheDocument());
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });
});
