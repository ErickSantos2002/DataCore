import type { ReactNode } from "react";
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { UsoDaCobranca as Uso } from "../../services/inadimplencia";
import { UsoDaCobranca } from "./UsoDaCobranca";

const falso = vi.hoisted(() => ({ atual: null as null | ReturnType<typeof import("./servidorFalso").criarServidorDeInadimplencia> }));

vi.mock("../../services/inadimplencia", async () => {
  const { criarServidorDeInadimplencia } = await import("./servidorFalso");
  falso.atual = criarServidorDeInadimplencia();
  return falso.atual.servico;
});

/** Dublê do recharts: em jsdom o gráfico mede 0x0; aqui cada ponto vira um item de lista. */
vi.mock("recharts", () => {
  const semDesenho = () => null;
  type Dado = Record<string, unknown>;
  type Props = { data?: Dado[]; children?: ReactNode };
  return {
    ResponsiveContainer: ({ children }: Props) => <div>{children}</div>,
    BarChart: ({ data = [], children }: Props) => (
      <div>
        <ul>{data.map((d, i) => <li key={i}>{String(d.rotulo)} contatos={String(d.contatos)}</li>)}</ul>
        {children}
      </div>
    ),
    Bar: semDesenho, Cell: semDesenho, XAxis: semDesenho, YAxis: semDesenho,
    Tooltip: semDesenho, CartesianGrid: semDesenho, Legend: semDesenho,
  };
});

const USO: Uso = {
  hoje: { abertas: 40, nunca_contatadas: 12, sem_contato_7_dias: 25 },
  semanas: [
    { semana: "2026-12-07", parcial: false, contatos: 30, empresas_contatadas: 18, promessas: 5 },
    { semana: "2026-12-14", parcial: true, contatos: 9, empresas_contatadas: 7, promessas: 2 },
  ],
};

beforeEach(() => { Object.assign(falso.atual!.estado, { uso: USO, usoFalha: false, modo: "ok" }); });
afterEach(cleanup);

describe("UsoDaCobranca", () => {
  it("mostra os três números de hoje", async () => {
    render(<UsoDaCobranca ativo />);
    expect(await screen.findByText("Cobranças abertas sem nenhum contato")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText("de 40 abertas")).toBeInTheDocument();
    expect(screen.getByText("Sem contato há mais de 7 dias")).toBeInTheDocument();
    expect(screen.getByText("25")).toBeInTheDocument();
    expect(screen.getByText("Contatos nesta semana")).toBeInTheDocument();
    expect(screen.getByText("9")).toBeInTheDocument();
  });

  it("subtítulo diz que não segue os filtros", async () => {
    render(<UsoDaCobranca ativo />);
    expect(await screen.findByText(/não segue os filtros acima/)).toBeInTheDocument();
  });

  it("semana parcial marcada até agora", async () => {
    render(<UsoDaCobranca ativo />);
    expect(await screen.findByText(/14\/12 \(até agora\)/)).toBeInTheDocument();
    expect(screen.getByText(/07\/12 contatos=30/)).toBeInTheDocument();
  });

  it("erro da API vira Alert", async () => {
    falso.atual!.estado.usoFalha = true;
    vi.spyOn(console, "error").mockImplementation(() => {});
    render(<UsoDaCobranca ativo />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Não foi possível carregar o uso da fila de cobrança.");
  });

  it("sem semanas mostra ChartEmpty", async () => {
    falso.atual!.estado.uso = { hoje: USO.hoje, semanas: [] };
    render(<UsoDaCobranca ativo />);
    expect(await screen.findByText("Sem semanas para mostrar.")).toBeInTheDocument();
  });
});
