import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { RegrasVigentesAPI } from "../services/comissao";
import CalculadoraComissao from "./CalculadoraComissao";
import { REGRAS_PADRAO } from "./financeiro/regrasDeComissao";

/**
 * A página da calculadora com as duas abas — Cálculo e Regras.
 *
 * O que importa aqui é a ligação entre as duas: gravar uma regra tem de mudar
 * o cálculo na hora, e ir conferir uma regra não pode apagar o fechamento que
 * a pessoa estava ajustando. A conta em si está nos testes de cada módulo.
 */

const api = vi.hoisted(() => ({
  dados: vi.fn(),
  regras: vi.fn(),
  salvar: vi.fn(),
  historico: vi.fn(),
}));
vi.mock("../services/comissao", () => ({
  fetchDadosDaComissao: api.dados,
  fetchRegrasDeComissao: api.regras,
  salvarRegrasDeComissao: api.salvar,
  fetchHistoricoDasRegras: api.historico,
}));

function vigentes(regras = REGRAS_PADRAO): RegrasVigentesAPI {
  return { regras, alterado_em: null, alterado_por: null, padrao: true };
}

function digitar(rotulo: string, valor: string) {
  fireEvent.change(screen.getByLabelText(rotulo), { target: { value: valor } });
}

function texto(el: Element | null | undefined): string {
  return (el?.textContent ?? "").replace(/\s+/g, " ").trim();
}

async function abrir() {
  render(<CalculadoraComissao />);
  await screen.findByText("Comissão de vendas");
  await waitFor(() =>
    expect(screen.queryByText(/Buscando o mês/)).not.toBeInTheDocument(),
  );
}

function irPara(aba: "Cálculo" | "Regras") {
  fireEvent.click(screen.getByRole("tab", { name: aba }));
}

beforeEach(() => {
  for (const f of Object.values(api)) f.mockReset();
  api.dados.mockResolvedValue({
    ano: 2026,
    mes: 11,
    faturamento_vendas: 0,
    faturamento_servicos: 0,
    vendedores: [],
    vendedores_conhecidos: ["Ana"],
    equipe_servicos: [],
  });
  api.regras.mockResolvedValue(vigentes());
  api.historico.mockResolvedValue([]);
});

describe("Calculadora de Comissão — página", () => {
  it("o cálculo usa as regras gravadas", async () => {
    const regras = structuredClone(REGRAS_PADRAO);
    regras.vendas.rateio_percentual = 0.02;
    regras.vendas.rateio_minimo_equipe = 300_000;
    api.regras.mockResolvedValue({
      ...vigentes(regras),
      padrao: false,
      alterado_em: "2026-12-04T12:00:00Z",
      alterado_por: "fin",
    });
    await abrir();

    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "400.000",
    );
    fireEvent.click(screen.getByRole("button", { name: /Adicionar vendedor/ }));
    digitar("Nome do vendedor 1", "Ana");
    digitar("Inbound do vendedor 1", "100.000");

    // 400.000 × 2% ÷ 1, e sem o aviso de "abaixo do mínimo" (agora 300 mil).
    expect(
      texto(screen.getByText(/Rateio por vendedor/).parentElement),
    ).toContain("R$ 8.000,00");
    expect(screen.queryByText(/Sem rateio/)).not.toBeInTheDocument();
  });

  it("ir à aba Regras e voltar não apaga o fechamento", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: /Adicionar vendedor/ }));
    digitar("Inbound do vendedor 1", "123.456");

    irPara("Regras");
    expect(screen.getByText("Regras da comissão")).toBeVisible();
    irPara("Cálculo");

    expect(screen.getByLabelText("Inbound do vendedor 1")).toHaveValue(
      "123.456",
    );
  });

  it("gravar uma regra manda a fração para a API e muda o cálculo na hora", async () => {
    await abrir();
    fireEvent.click(screen.getByRole("button", { name: /Adicionar vendedor/ }));
    digitar("Outbound do vendedor 1", "100.000");
    const linha = () =>
      texto(screen.getByLabelText("Nome do vendedor 1").closest("tr"));
    expect(linha()).toContain("R$ 1.500,00"); // 1,5% padrão

    irPara("Regras");
    expect(
      screen.getByRole("button", { name: "Gravar regras" }),
    ).toBeDisabled();
    const novas = structuredClone(REGRAS_PADRAO);
    novas.vendas.aliquota_outbound = 0.02;
    api.salvar.mockResolvedValue({
      regras: novas,
      alterado_em: "2026-12-04T12:00:00Z",
      alterado_por: "fin",
      padrao: false,
    });
    digitar("Alíquota de outbound (fixa)", "2");
    fireEvent.click(screen.getByRole("button", { name: "Gravar regras" }));

    await screen.findByText("Regras gravadas");
    expect(api.salvar.mock.calls[0][0].vendas.aliquota_outbound).toBe(0.02);
    expect(screen.getByText(/Última alteração em/)).toBeInTheDocument();

    irPara("Cálculo");
    expect(linha()).toContain("R$ 2.000,00"); // 2% de 100.000
  });

  it("regra incoerente não deixa gravar e diz o que corrigir", async () => {
    await abrir();
    irPara("Regras");

    digitar("Alíquota de inbound: faixa 1, a partir de", "10.000");

    expect(screen.getByText("Corrija antes de gravar")).toBeInTheDocument();
    expect(
      screen.getByText(/inbound: a primeira faixa precisa começar em zero/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Gravar regras" }),
    ).toBeDisabled();
  });

  it("falha ao gravar avisa e mantém o que foi digitado", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    api.salvar.mockRejectedValue(new Error("403"));
    await abrir();
    irPara("Regras");

    digitar("Percentual do rateio", "2");
    fireEvent.click(screen.getByRole("button", { name: "Gravar regras" }));

    await screen.findByText("As regras não foram gravadas");
    expect(screen.getByLabelText("Percentual do rateio")).toHaveValue("2");
  });

  it("descartar volta às regras vigentes", async () => {
    await abrir();
    irPara("Regras");
    digitar("Percentual do rateio", "3");

    fireEvent.click(
      screen.getByRole("button", { name: "Descartar alterações" }),
    );

    expect(screen.getByLabelText("Percentual do rateio")).toHaveValue("1");
  });

  it("sem as regras gravadas, calcula com as padrão e avisa", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    api.regras.mockRejectedValue(new Error("fora do ar"));
    await abrir();

    expect(screen.getByText("Regras não carregaram")).toBeInTheDocument();
    expect(
      screen.getByText(/O cálculo está usando as regras padrão/),
    ).toBeInTheDocument();
  });

  it("o histórico diz quem alterou", async () => {
    api.historico.mockResolvedValue([
      {
        regras: REGRAS_PADRAO,
        alterado_em: "2026-12-04T12:00:00Z",
        alterado_por: "fin",
      },
    ]);
    await abrir();
    irPara("Regras");

    expect(await screen.findByText("fin")).toBeInTheDocument();
  });
});
