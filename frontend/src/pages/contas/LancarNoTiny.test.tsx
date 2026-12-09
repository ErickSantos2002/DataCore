import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LancarNoTiny } from "./LancarNoTiny";
import type {
  ItemParaLancar,
  LancarNoTiny as Dados,
} from "../../services/lancarNoTiny";

/*
 * O bloco "Lançar no Tiny" da Contas a Pagar, observado pela tela. Só o serviço é dublê:
 * cada chamada guarda os parâmetros, para o teste ver o que a tela pediu.
 * Dados fictícios.
 */
const servico = vi.hoisted(() => ({
  resposta: null as unknown,
  chamadas: [] as Record<string, unknown>[],
}));

vi.mock("../../services/lancarNoTiny", () => ({
  fetchLancarNoTiny: (params: Record<string, unknown>) => {
    servico.chamadas.push(params);
    if (servico.resposta === "pendente") return new Promise(() => {});
    return servico.resposta instanceof Error
      ? Promise.reject(servico.resposta)
      : Promise.resolve(servico.resposta);
  },
}));

const texto = (elemento: Element | null | undefined) =>
  (elemento?.textContent ?? "").replace(/\s+/g, " ").trim();

function item(
  campos: Partial<ItemParaLancar> & { transacao_id: string },
): ItemParaLancar {
  return {
    data: "2026-11-10",
    dias_parado: 29,
    valor: 12000,
    banco: "Banco Ficticio",
    contraparte: "FORNECEDOR FICTICIO",
    documento: "33333333000133",
    descricao: "PIX ENVIADO",
    natureza: "fornecedor",
    categoria_sugerida: null,
    categoria_sugerida_peso: null,
    prioridade: "alta",
    titulo_provavel: null,
    ...campos,
  };
}

function dados(campos: Partial<Dados> = {}): Dados {
  return {
    lancar: [
      item({
        transacao_id: "t1",
        categoria_sugerida: "3.7 - Prestador PJ",
        categoria_sugerida_peso: 80,
      }),
      item({
        transacao_id: "t2",
        data: "2026-11-20",
        dias_parado: 19,
        valor: 800,
        contraparte: "ORGAO ARRECADADOR FICTICIO",
        documento: null,
        descricao: "DARF",
        natureza: "imposto",
        prioridade: "media",
      }),
    ],
    talvez_lancadas: [],
    totais: [
      { prioridade: "alta", quantidade: 1, valor: 12000 },
      { prioridade: "media", quantidade: 1, valor: 800 },
    ],
    conciliacao_rodada_em: "2026-12-08T16:15:00Z",
    bancos_parados: [],
    ...campos,
  };
}

async function montar(resposta: Dados = dados()) {
  servico.resposta = resposta;
  render(<LancarNoTiny />);
  await screen.findByText(/sem conta no Tiny/);
}

/** As linhas de dado de uma tabela (sem o cabeçalho). */
function linhas(tabela: HTMLElement): string[] {
  return within(tabela)
    .getAllByRole("row")
    .filter((linha) => within(linha).queryAllByRole("cell").length > 0)
    .map(texto);
}

beforeEach(() => {
  servico.chamadas = [];
  servico.resposta = null;
});

describe("Lançar no Tiny", () => {
  it("mostra contagem, total e linhas de lançar", async () => {
    await montar();

    const bloco = screen.getByRole("region", { name: "Lançar no Tiny" });
    // O total sai dos `totais` das prioridades pedidas: 12.000 + 800.
    expect(texto(bloco)).toContain("2 saídas · R$ 12,8 mil sem conta no Tiny");
    // 16:15 em UTC é 13:15 em Brasília, nos dois fusos da suíte.
    expect(texto(bloco)).toContain("atualizado na conciliação de 08/12 13:15");
    expect(texto(bloco)).toContain("Alta (1 · R$ 12 mil)");
    expect(texto(bloco)).toContain("Média (1 · R$ 800)");

    const [tabela] = within(bloco).getAllByRole("table");
    const [primeira, segunda] = linhas(tabela);
    expect(primeira).toContain("10/11");
    expect(primeira).toContain("29d");
    expect(primeira).toContain("R$ 12.000,00");
    expect(primeira).toContain("FORNECEDOR FICTICIO");
    expect(primeira).toContain("PIX ENVIADO");
    expect(segunda).toContain("20/11");
    expect(segunda).toContain("Imposto");
    expect(servico.chamadas).toEqual([{ prioridade: ["alta", "media"] }]);
  });

  it("mostra sugestão de categoria com peso", async () => {
    await montar();

    expect(
      screen.getByText("Sugestão: 3.7 Prestador PJ (80%)"),
    ).toBeInTheDocument();
  });

  it("separa talvez já lançado com a conta provável", async () => {
    await montar(
      dados({
        talvez_lancadas: [
          item({
            transacao_id: "t9",
            data: "2026-11-25",
            valor: 1499.99,
            contraparte: "EMPRESA TESTE",
            titulo_provavel: {
              id: 123456,
              valor: 1499.99,
              vencimento: "2026-11-25",
              fornecedor: "Empresa Teste",
            },
          }),
        ],
      }),
    );

    const secao = screen.getByRole("region", { name: /Talvez já lançado/ });
    expect(texto(within(secao).getByRole("heading"))).toBe(
      "Talvez já lançado — confira antes de lançar (1)",
    );
    const [linha] = linhas(within(secao).getByRole("table"));
    expect(linha).toContain("EMPRESA TESTE");
    expect(linha).toContain("→ conta 123456 de R$ 1.499,99, venc. 25/11");
    // O que talvez já está lançado não entra na lista de lançar.
    const [tabelaDeLancar] = screen.getAllByRole("table");
    expect(linhas(tabelaDeLancar).join(" ")).not.toContain("EMPRESA TESTE");
  });

  it("incluir baixa busca de novo com prioridade baixa", async () => {
    await montar();

    servico.resposta = dados({
      totais: [
        { prioridade: "alta", quantidade: 1, valor: 12000 },
        { prioridade: "media", quantidade: 1, valor: 800 },
        { prioridade: "baixa", quantidade: 0, valor: 0 },
      ],
    });
    fireEvent.click(screen.getByRole("checkbox", { name: "incluir baixa" }));

    expect(await screen.findByText(/Baixa \(0 · R\$\s0\)/)).toBeInTheDocument();
    expect(servico.chamadas[servico.chamadas.length - 1]).toEqual({
      prioridade: ["alta", "media", "baixa"],
    });
  });

  it("buscar de novo mostra que está atualizando, com a lista anterior à mostra", async () => {
    await montar();
    expect(screen.queryByText("Atualizando…")).not.toBeInTheDocument();

    servico.resposta = "pendente";
    fireEvent.click(screen.getByRole("checkbox", { name: "incluir baixa" }));

    expect(await screen.findByText("Atualizando…")).toBeInTheDocument();
    expect(screen.getByText("FORNECEDOR FICTICIO")).toBeInTheDocument();
  });

  it("escolher a semana busca de novo com a semana", async () => {
    await montar();

    const seletor = screen.getByRole("combobox", { name: "Semana" });
    const segunda = within(seletor).getAllByRole(
      "option",
    )[1] as HTMLOptionElement;
    fireEvent.change(seletor, { target: { value: segunda.value } });
    await screen.findByText(/sem conta no Tiny/);

    expect(segunda.value).toMatch(/^\d{4}-\d{2}-\d{2}$/);
    expect(servico.chamadas[servico.chamadas.length - 1]).toEqual({
      prioridade: ["alta", "media"],
      semana: segunda.value,
    });
  });

  it("mostra aviso de banco parado", async () => {
    await montar(
      dados({
        bancos_parados: [
          { banco: "Banco Ficticio", atualizado_em: "2026-12-07T09:00:00Z" },
          { banco: "Outro Banco", atualizado_em: null },
        ],
      }),
    );

    const avisos = screen.getAllByRole("alert").map(texto);
    expect(avisos).toEqual([
      "Banco Ficticio sem dados desde 07/12 — saídas dele podem estar faltando.",
      "Outro Banco sem dados — saídas dele podem estar faltando.",
    ]);
  });

  it("mostra nada para lançar", async () => {
    await montar(
      dados({
        lancar: [],
        talvez_lancadas: [],
        totais: [
          { prioridade: "alta", quantidade: 0, valor: 0 },
          { prioridade: "media", quantidade: 0, valor: 0 },
        ],
      }),
    );

    expect(screen.getByText("Nada para lançar.")).toBeInTheDocument();
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    expect(
      texto(screen.getByRole("region", { name: "Lançar no Tiny" })),
    ).toContain("0 saídas");
  });

  it("recolhe e abre a lista pelo título", async () => {
    await montar();

    const botao = screen.getByRole("button", { name: "Lançar no Tiny" });
    expect(botao).toHaveAttribute("aria-expanded", "true");
    fireEvent.click(botao);
    expect(botao).toHaveAttribute("aria-expanded", "false");
    expect(screen.queryByRole("table")).not.toBeInTheDocument();
    fireEvent.click(botao);
    expect(screen.getAllByRole("table")).toHaveLength(1);
  });

  it("falha na busca avisa em bloco", async () => {
    const erroNoConsole = vi
      .spyOn(console, "error")
      .mockImplementation(() => {});
    servico.resposta = new Error("500");
    render(<LancarNoTiny />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar o que falta lançar no Tiny.",
    );
    erroNoConsole.mockRestore();
  });
});
