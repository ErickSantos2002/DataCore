import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("recharts", () => {
  const caixa = ({ children }: { children?: React.ReactNode }) => (
    <div>{children}</div>
  );
  const semDesenho = () => null;
  return {
    ResponsiveContainer: caixa,
    BarChart: caixa,
    Bar: semDesenho,
    CartesianGrid: semDesenho,
    XAxis: semDesenho,
    YAxis: semDesenho,
    Tooltip: semDesenho,
    Legend: semDesenho,
  };
});

import { AbaBalancete } from "./AbaBalancete";
import { montarBalancete } from "./financeiro";

const fetchRealizado = vi.hoisted(() => vi.fn());
vi.mock("../../services/caixa", () => ({ fetchRealizado }));

const linha = (
  mes: string,
  lado: string,
  linha_dre: string,
  valor: number,
  mes_completo = true,
) => ({
  mes,
  lado,
  linha_dre,
  valor,
  movimentos: 3,
  mes_completo,
});

function montar(onAno = vi.fn()) {
  const balancete = montarBalancete({}, {}, [], 2026);
  return render(
    <AbaBalancete ano={2026} onAno={onAno} balancete={balancete} />,
  );
}

describe("Balancete pelo banco", () => {
  beforeEach(() => {
    fetchRealizado.mockReset();
  });

  it("começa em Competência e não busca nada", () => {
    montar();
    expect(screen.getByLabelText("Competência")).toBeChecked();
    expect(screen.getByText("Balancete — 2026")).toBeInTheDocument();
    expect(fetchRealizado).not.toHaveBeenCalled();
  });

  it("mostra entradas, saídas, rótulos, totais e mês parcial", async () => {
    fetchRealizado.mockResolvedValue({
      linhas: [
        linha("2026-01-01", "entrada", "recebimento_de_clientes", 1000),
        linha("2026-02-01", "entrada", "recebimento_de_clientes", 500),
        linha("2026-01-01", "saida", "pessoal", 300),
        linha("2026-12-01", "saida", "linha_nova", 50, false),
      ],
      dbt_em: null,
    });
    montar();
    fireEvent.click(screen.getByLabelText("Pelo banco"));
    expect(
      await screen.findByText("Recebimento de clientes"),
    ).toBeInTheDocument();
    expect(fetchRealizado).toHaveBeenCalledWith(2026);
    expect(screen.getByText("Entradas")).toBeInTheDocument();
    expect(screen.getByText("Saídas")).toBeInTheDocument();
    expect(screen.getByText("Pessoal")).toBeInTheDocument();
    expect(screen.getByText("linha nova")).toBeInTheDocument();
    expect(screen.getByText("Total de entradas")).toBeInTheDocument();
    expect(screen.getByText("Total de saídas")).toBeInTheDocument();
    expect(screen.getByText("Dez/26 (parcial)")).toBeInTheDocument();
    expect(screen.getByText("Jan/26")).toBeInTheDocument();
  });

  it("avisa quando o ano não tem extrato", async () => {
    fetchRealizado.mockResolvedValue({ linhas: [], dbt_em: null });
    montar();
    fireEvent.click(screen.getByLabelText("Pelo banco"));
    expect(
      await screen.findByText("Sem extrato bancário neste ano."),
    ).toBeInTheDocument();
  });

  it("avisa quando a busca falha", async () => {
    fetchRealizado.mockRejectedValue(new Error("rede"));
    montar();
    fireEvent.click(screen.getByLabelText("Pelo banco"));
    await waitFor(() =>
      expect(
        screen.getByText(
          "Não foi possível carregar o balancete pelo banco. Tente de novo em instantes.",
        ),
      ).toBeInTheDocument(),
    );
  });
});
