import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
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
import { formatarMoeda } from "./financeiro";

const fetchRealizado = vi.hoisted(() => vi.fn());
vi.mock("../../services/caixa", () => ({ fetchRealizado }));

// A visão de competência busca o próprio dado; aqui ela só precisa existir.
const fetchBalancete = vi.hoisted(() => vi.fn());
vi.mock("../../services/resultado", () => ({ fetchBalancete }));

const respostaZerada = (ano: number) => ({
  ano,
  vendas: Array(12).fill(0),
  servicos: Array(12).fill(0),
  saidas: [],
  parcelado_para_depois: 0,
  ajustes: [],
  dbt_em: null,
});

beforeEach(() => {
  fetchBalancete.mockImplementation((ano: number) =>
    Promise.resolve(respostaZerada(ano)),
  );
});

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

const moeda = (v: number) => formatarMoeda(v).replace(/\s/g, " ");

/** As células de texto da linha com esse rótulo: [rótulo, jan..dez, total]. */
function celulasDa(rotulo: string): string[] {
  const linha = screen.getByText(rotulo).closest("tr") as HTMLElement;
  return within(linha)
    .getAllByRole("cell")
    .map((c) => (c.textContent ?? "").replace(/\s/g, " "));
}

const FIXTURE = {
  linhas: [
    linha("2026-01-01", "entrada", "recebimento_de_clientes", 1000),
    linha("2026-02-01", "entrada", "recebimento_de_clientes", 500),
    linha("2026-01-01", "saida", "pessoal", 300),
    linha("2026-12-01", "saida", "linha_nova", 50, false),
  ],
  dbt_em: null,
};

function montar(onAno = vi.fn()) {
  return render(<AbaBalancete ano={2026} onAno={onAno} />);
}

describe("Balancete pelo banco", () => {
  beforeEach(() => {
    fetchRealizado.mockReset();
  });

  it("começa em Competência e não busca nada no banco", async () => {
    montar();
    expect(screen.getByLabelText("Competência")).toBeChecked();
    expect(await screen.findByText("Balancete — 2026")).toBeInTheDocument();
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

  it("soma cada linha, cada mês e cada seção", async () => {
    fetchRealizado.mockResolvedValue(FIXTURE);
    montar();
    fireEvent.click(screen.getByLabelText("Pelo banco"));
    await screen.findByText("Recebimento de clientes");

    const receb = celulasDa("Recebimento de clientes");
    expect(receb[1]).toBe(moeda(1000)); // jan
    expect(receb[2]).toBe(moeda(500)); // fev
    expect(receb[3]).toBe(moeda(0)); // mar
    expect(receb[13]).toBe(moeda(1500)); // total da linha

    const pessoal = celulasDa("Pessoal");
    expect(pessoal[1]).toBe(moeda(300));
    expect(pessoal[13]).toBe(moeda(300));
    expect(celulasDa("linha nova")[12]).toBe(moeda(50)); // dez
    expect(celulasDa("linha nova")[13]).toBe(moeda(50));

    const totEntradas = celulasDa("Total de entradas");
    expect(totEntradas[1]).toBe(moeda(1000));
    expect(totEntradas[2]).toBe(moeda(500));
    expect(totEntradas[13]).toBe(moeda(1500));

    const totSaidas = celulasDa("Total de saídas");
    expect(totSaidas[1]).toBe(moeda(300));
    expect(totSaidas[12]).toBe(moeda(50));
    expect(totSaidas[13]).toBe(moeda(350));
  });

  it("ordena as linhas de cada lado pelo maior total", async () => {
    fetchRealizado.mockResolvedValue({
      linhas: [
        linha("2026-01-01", "saida", "sede", 10),
        linha("2026-01-01", "saida", "pessoal", 300),
        linha("2026-02-01", "saida", "materiais", 100),
      ],
      dbt_em: null,
    });
    montar();
    fireEvent.click(screen.getByLabelText("Pelo banco"));
    await screen.findByText("Pessoal");
    const ordem = ["Pessoal", "Materiais", "Sede"].map((r) =>
      screen.getAllByRole("row").indexOf(screen.getByText(r).closest("tr")!),
    );
    expect(ordem).toEqual([...ordem].sort((a, b) => a - b));
  });

  it("troca de ano busca de novo e ignora resposta atrasada do ano antigo", async () => {
    let resolverAntigo: (v: unknown) => void = () => {};
    fetchRealizado.mockImplementation((ano: number) =>
      ano === 2026
        ? new Promise((r) => (resolverAntigo = r))
        : Promise.resolve({
            linhas: [linha("2025-03-01", "entrada", "cartao", 777)],
            dbt_em: null,
          }),
    );
    const { rerender } = render(<AbaBalancete ano={2026} onAno={vi.fn()} />);
    fireEvent.click(screen.getByLabelText("Pelo banco"));
    expect(fetchRealizado).toHaveBeenCalledWith(2026);

    rerender(<AbaBalancete ano={2025} onAno={vi.fn()} />);
    expect(await screen.findByText("Cartão")).toBeInTheDocument();
    expect(fetchRealizado).toHaveBeenCalledWith(2025);

    resolverAntigo(FIXTURE);
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.getByText("Cartão")).toBeInTheDocument();
    expect(screen.queryByText("Pessoal")).not.toBeInTheDocument();
    expect(celulasDa("Cartão")[13]).toBe(moeda(777));
  });
});
