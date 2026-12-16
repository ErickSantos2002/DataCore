import { fireEvent, render, screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RecebidoSemConta } from "./RecebidoSemConta";
import type {
  ItemRecebido,
  RecebidoSemConta as Dados,
} from "../../services/recebidoSemConta";

/*
 * O bloco "Recebido sem conta no Tiny" da Contas a Receber, observado pela tela. Só o
 * serviço é dublê: cada chamada guarda os parâmetros. Dados fictícios.
 */
const servico = vi.hoisted(() => ({
  resposta: null as unknown,
  chamadas: [] as Record<string, unknown>[],
}));

vi.mock("../../services/recebidoSemConta", () => ({
  fetchRecebidoSemConta: (params: Record<string, unknown>) => {
    servico.chamadas.push(params);
    return servico.resposta instanceof Error
      ? Promise.reject(servico.resposta)
      : Promise.resolve(servico.resposta);
  },
}));

const texto = (elemento: Element | null | undefined) =>
  (elemento?.textContent ?? "").replace(/\s+/g, " ").trim();

function item(
  campos: Partial<ItemRecebido> & { transacao_id: string },
): ItemRecebido {
  return {
    data: "2026-11-10",
    dias_parado: 29,
    valor: 12000,
    banco: "Banco Ficticio",
    contraparte: "CLIENTE FICTICIO",
    documento: "11111111000111",
    descricao: "PIX RECEBIDO",
    natureza: "cliente",
    categoria_sugerida: null,
    categoria_sugerida_peso: null,
    prioridade: "alta",
    titulo_provavel: null,
    ...campos,
  };
}

function dados(campos: Partial<Dados> = {}): Dados {
  return {
    receber: [
      item({
        transacao_id: "r1",
        categoria_sugerida: "12.1 - Calibração",
        categoria_sugerida_peso: 80,
      }),
      item({
        transacao_id: "r2",
        data: "2026-11-20",
        valor: 800,
        contraparte: "OUTRO CLIENTE FICTICIO",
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

async function montar(resposta: Dados | Error = dados()) {
  servico.resposta = resposta;
  render(<RecebidoSemConta />);
  await screen.findByRole("region", { name: "Recebido sem conta no Tiny" });
}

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

describe("Recebido sem conta no Tiny", () => {
  it("mostra contagem, total e as linhas", async () => {
    await montar();

    const bloco = screen.getByRole("region", {
      name: "Recebido sem conta no Tiny",
    });
    expect(
      await screen.findByText(/2 entradas · R\$ 12,8 mil/),
    ).toBeInTheDocument();
    const [tabela] = within(bloco).getAllByRole("table");
    const [primeira] = linhas(tabela);
    expect(primeira).toContain("10/11");
    expect(primeira).toContain("R$ 12.000,00");
    expect(primeira).toContain("Banco Ficticio");
    expect(primeira).toContain("CLIENTE FICTICIO");
    expect(primeira).toContain("11111111000111");
    expect(servico.chamadas).toEqual([{ prioridade: ["alta", "media"] }]);
  });

  it("mostra há quantos dias está parado e a descrição do extrato", async () => {
    await montar();

    const bloco = screen.getByRole("region", {
      name: "Recebido sem conta no Tiny",
    });
    const [tabela] = within(bloco).getAllByRole("table");
    expect(
      within(tabela).getByRole("columnheader", { name: "Parado" }),
    ).toBeInTheDocument();
    expect(
      within(tabela).getByRole("columnheader", { name: "Descrição" }),
    ).toBeInTheDocument();
    const [primeira] = linhas(tabela);
    expect(primeira).toContain("29d");
    expect(primeira).toContain("PIX RECEBIDO");
  });

  it("mostra a sugestão, ou a natureza Cliente sem ela", async () => {
    await montar();

    expect(
      screen.getByText("Sugestão: 12.1 Calibração (80%)"),
    ).toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Cliente" })).toBeInTheDocument();
  });

  it("incluir baixa busca de novo com prioridade baixa", async () => {
    await montar();

    fireEvent.click(screen.getByRole("checkbox", { name: "incluir baixa" }));

    await vi.waitFor(() =>
      expect(servico.chamadas[servico.chamadas.length - 1]).toEqual({
        prioridade: ["alta", "media", "baixa"],
      }),
    );
  });

  it("talvez já lançadas só aparece com item, e mostra o título provável", async () => {
    await montar();
    expect(screen.queryByText(/Talvez já lançadas/)).not.toBeInTheDocument();
  });

  it("lista o título provável com cliente, valor e vencimento", async () => {
    await montar(
      dados({
        talvez_lancadas: [
          item({
            transacao_id: "r9",
            valor: 1499.99,
            titulo_provavel: {
              id: 123456,
              valor: 1499.99,
              vencimento: "2026-11-25",
              cliente: "CLIENTE FICTICIO",
            },
          }),
        ],
      }),
    );

    const secao = screen.getByRole("region", { name: /Talvez já lançadas/ });
    const [linha] = linhas(within(secao).getByRole("table"));
    expect(linha).toContain("CLIENTE FICTICIO");
    expect(linha).toContain("R$ 1.499,99");
    expect(linha).toContain("25/11");
    const [tabelaPrincipal] = screen.getAllByRole("table");
    expect(linhas(tabelaPrincipal)).toHaveLength(2);
  });

  it("vazio diz que não há entrada sem conta", async () => {
    await montar(
      dados({
        receber: [],
        totais: [
          { prioridade: "alta", quantidade: 0, valor: 0 },
          { prioridade: "media", quantidade: 0, valor: 0 },
        ],
      }),
    );

    expect(
      screen.getByText("Nenhuma entrada de cliente sem conta no Tiny."),
    ).toBeInTheDocument();
  });

  it("erro na busca avisa em bloco", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    servico.resposta = new Error("500");
    render(<RecebidoSemConta />);

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Não foi possível carregar as entradas sem conta no Tiny.",
    );
  });

  it("banco parado vira aviso", async () => {
    await montar(
      dados({
        bancos_parados: [
          { banco: "Banco Ficticio", atualizado_em: "2026-12-07T09:00:00Z" },
        ],
      }),
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Banco Ficticio sem dados desde 07/12 — entradas dele podem estar faltando.",
    );
  });
});
