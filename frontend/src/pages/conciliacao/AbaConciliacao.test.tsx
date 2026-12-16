import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import AbaConciliacao from "./AbaConciliacao";

const fetchResumoConciliacao = vi.hoisted(() => vi.fn());
const fetchPendencias = vi.hoisted(() => vi.fn());
const fetchSocio = vi.hoisted(() => vi.fn());
const fetchBaixarNoTiny = vi.hoisted(() =>
  vi.fn().mockResolvedValue({
    itens: [],
    total: { quantidade: 0, valor: 0 },
    sem_conta: [],
  }),
);
const fetchPedidoDeBaixa = vi.hoisted(() => vi.fn().mockResolvedValue(null));
const fetchBaixasDoDataCore = vi.hoisted(() => vi.fn());
const fetchQualidadeDaConciliacao = vi.hoisted(() => vi.fn());
vi.mock("../../services/conciliacao", () => ({
  fetchQualidadeDaConciliacao,
  fetchBaixasDoDataCore,
  fetchBaixarNoTiny,
  fetchPedidoDeBaixa,
  pedirBaixaNoTiny: vi.fn(),
  fetchResumoConciliacao,
  fetchPendencias,
  fetchSocio,
}));

const par = (quantidade: number, valor: number) => ({ quantidade, valor });

const RESUMO = {
  bancos: ["Banco A", "Banco B"],
  rodada: {
    iniciada_em: "2026-12-07T16:15:00Z",
    janela_inicio: "2026-12-01",
    qualidade: {
      receber: {
        movimentos: 10,
        valor: 1000,
        casados: 8,
        valor_casado: 800,
        por_criterio: {
          R1: { qtd: 5, valor: 500 },
          R3: { qtd: 3, valor: 300 },
        },
      },
      pagar: {
        movimentos: 4,
        valor: 400,
        casados: 3,
        valor_casado: 100,
        por_criterio: { P2: { qtd: 3, valor: 100 } },
      },
    },
  },
  pendencias: {
    recebido_aberto: par(2, 1500),
    pago_aberto: par(1, 500),
    faturado_nao_recebido: par(7, 7777),
    receber_em_aberto: par(9, 9277),
    nota_sem_titulo: par(4, 4444),
    entrada_sem_titulo: par(3, 3030),
    saida_sem_titulo: par(2, 2020),
    baixado_sem_movimento: par(0, 0),
    faturado_nao_recebido_vencido: par(1, 700),
    nfse_sem_rps: par(2, 300),
  },
};

const PENDENCIAS = {
  itens: [
    {
      titulo: {
        id: 1,
        lado: "receber",
        nome: "Cliente Alfa",
        documento: "11222333000181",
        numero: "123",
        vencimento: "2026-12-05",
        valor: 1500,
        situacao: "aberto",
      },
      movimento: {
        transacao_id: "t1",
        data: "2026-12-06",
        banco: "Santander",
        descricao: "PIX recebido",
        contraparte: "Alfa Ltda",
        valor: 1500,
      },
      forca: "provavel",
      criterio: "R3",
      vencido: null,
    },
  ],
  total: 1,
  pagina: 1,
  tamanho: 50,
};

const SOCIO = {
  total: 800,
  itens: [
    {
      transacao_id: "s1",
      data: "2026-12-02",
      banco: "Itaú",
      descricao: "PIX enviado",
      contraparte: "Sócio Beta",
      valor: -800,
    },
  ],
};

beforeEach(() => {
  vi.clearAllMocks();
  fetchResumoConciliacao.mockResolvedValue(RESUMO);
  fetchPendencias.mockResolvedValue(PENDENCIAS);
  fetchSocio.mockResolvedValue(SOCIO);
  fetchQualidadeDaConciliacao.mockResolvedValue({ rodadas: [], baixas: [] });
  fetchBaixasDoDataCore.mockResolvedValue({
    itens: [],
    total: 0,
    a_resolver: 0,
    pagina: 1,
    tamanho: 50,
  });
});

const PALPITE = {
  natureza: "Fornecedor",
  categoria_sugerida: "Material de escritório",
  categoria_sugerida_peso: 80,
  prioridade: "alta",
  recorrente: true,
  na_lista_do_financeiro: true,
};

function pendenciaSemTitulo(palpite: object, extra: object = {}) {
  return {
    itens: [
      {
        titulo: null,
        movimento: {
          transacao_id: "m1",
          data: "2026-12-03",
          banco: "Banco A",
          descricao: "PIX enviado",
          contraparte: "Papelaria Gama",
          valor: -250,
        },
        forca: null,
        criterio: null,
        vencido: null,
        palpite,
        ...extra,
      },
    ],
    total: 1,
    pagina: 1,
    tamanho: 50,
  };
}

async function abrirSaidaSemTitulo() {
  render(<AbaConciliacao diretoria />);
  fireEvent.change(await screen.findByLabelText("Tipo de pendência"), {
    target: { value: "saida_sem_titulo" },
  });
  await waitFor(() =>
    expect(fetchPendencias).toHaveBeenLastCalledWith(
      expect.objectContaining({ tipo: "saida_sem_titulo" }),
    ),
  );
}

describe("AbaConciliacao — régua e palpite do sem título", () => {
  it("o card sem título diz a régua e a hora do dbt", async () => {
    fetchResumoConciliacao.mockResolvedValue({
      ...RESUMO,
      gold_em: "2026-12-16T15:30:00Z",
    });
    render(<AbaConciliacao diretoria />);
    expect(
      await screen.findByText(/Sem conta firme no Tiny, últimos 180 dias/),
    ).toHaveTextContent("dado do dbt de 16/12/2026, 12:30");
  });

  it("sem gold_em omite a parte do dbt", async () => {
    render(<AbaConciliacao diretoria />);
    const regua = await screen.findByText(/Sem conta firme no Tiny/);
    expect(regua).not.toHaveTextContent("dbt");
  });

  it.each([
    [3, "Do total, 3 estão na lista Lançar no Tiny do Financeiro."],
    [1, "Do total, 1 está na lista Lançar no Tiny do Financeiro."],
  ])("a lista de saídas diz quantas estão na lista do Financeiro (%i)", async (n, texto) => {
    fetchResumoConciliacao.mockResolvedValue({
      ...RESUMO,
      pendencias: {
        ...RESUMO.pendencias,
        saida_sem_titulo_na_lista_do_financeiro: par(n, 900),
      },
    });
    fetchPendencias.mockResolvedValue(pendenciaSemTitulo(PALPITE));
    await abrirSaidaSemTitulo();
    expect(await screen.findByText(texto)).toBeInTheDocument();
  });

  it("sem nenhuma na lista do Financeiro, a linha some", async () => {
    fetchResumoConciliacao.mockResolvedValue({
      ...RESUMO,
      pendencias: {
        ...RESUMO.pendencias,
        saida_sem_titulo_na_lista_do_financeiro: par(0, 0),
      },
    });
    fetchPendencias.mockResolvedValue(pendenciaSemTitulo(PALPITE));
    await abrirSaidaSemTitulo();
    await screen.findByText(/Fornecedor/);
    expect(screen.queryByText(/Do total/)).not.toBeInTheDocument();
  });

  it("a linha mostra o palpite", async () => {
    fetchPendencias.mockResolvedValue(pendenciaSemTitulo(PALPITE));
    await abrirSaidaSemTitulo();
    expect(await screen.findByText(/Fornecedor/)).toHaveTextContent(
      "Fornecedor · Material de escritório (80%) · prioridade alta",
    );
    expect(screen.getByText("recorrente")).toBeInTheDocument();
    expect(screen.getByText("na lista do Financeiro")).toBeInTheDocument();
  });

  it("os selos somem quando o palpite diz false", async () => {
    fetchPendencias.mockResolvedValue(
      pendenciaSemTitulo({
        ...PALPITE,
        categoria_sugerida: null,
        categoria_sugerida_peso: null,
        recorrente: false,
        na_lista_do_financeiro: false,
      }),
    );
    await abrirSaidaSemTitulo();
    expect(await screen.findByText(/Fornecedor/)).toHaveTextContent(
      "Fornecedor · prioridade alta",
    );
    expect(screen.queryByText("recorrente")).not.toBeInTheDocument();
    expect(
      screen.queryByText("na lista do Financeiro"),
    ).not.toBeInTheDocument();
  });

  it("a linha provável mostra o título provável", async () => {
    fetchPendencias.mockResolvedValue(
      pendenciaSemTitulo(PALPITE, {
        forca: "provavel",
        criterio: "P2",
        titulo: {
          id: 9,
          lado: "pagar",
          nome: "Papelaria Gama Ltda",
          documento: null,
          numero: "77",
          vencimento: "2026-12-03",
          valor: 250,
          situacao: "aberto",
        },
      }),
    );
    await abrirSaidaSemTitulo();
    expect(await screen.findByText("Papelaria Gama Ltda")).toBeInTheDocument();
    expect(screen.getByText("conferir")).toBeInTheDocument();
  });

  it("provável com título nulo ainda mostra o movimento", async () => {
    fetchPendencias.mockResolvedValue(
      pendenciaSemTitulo(PALPITE, { forca: "provavel", criterio: "P2" }),
    );
    await abrirSaidaSemTitulo();
    expect(await screen.findByText(/Papelaria Gama/)).toBeInTheDocument();
    expect(screen.getByText("conferir")).toBeInTheDocument();
  });
});

describe("AbaConciliacao — diretoria", () => {
  it("mostra a data e a hora da rodada, os percentuais e os 4 cards", async () => {
    render(<AbaConciliacao diretoria />);
    expect(
      await screen.findByText(/Conciliado em 07\/12\/2026,? 13:15/),
    ).toBeInTheDocument();
    expect(screen.getByText(/80% do dinheiro que entrou/)).toBeInTheDocument();
    expect(screen.getByText(/25% do que saiu/)).toBeInTheDocument();
    expect(screen.getByText("Baixar no Tiny")).toBeInTheDocument();
    expect(screen.getByText("R$ 2.000,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 7.777,00")).toBeInTheDocument();
    expect(screen.getByText("R$ 4.444,00")).toBeInTheDocument();
    expect(screen.getByText("Movimento sem título")).toBeInTheDocument();
    expect(screen.getByText("R$ 5.050,00")).toBeInTheDocument();
    expect(
      screen.getByText(/2 NFS-e sem RPS fora da lista/),
    ).toBeInTheDocument();
  });

  it("o filtro de banco lista os bancos do resumo", async () => {
    render(<AbaConciliacao diretoria />);
    const select = await screen.findByLabelText("Banco");
    await waitFor(() =>
      expect(
        within(select)
          .getAllByRole("option")
          .map((o) => o.textContent),
      ).toEqual(["Todos os bancos", "Banco A", "Banco B"]),
    );
    expect(within(select).queryByText("Santander")).not.toBeInTheDocument();
  });

  it("sem rodada mostra 'Ainda não conciliado.'", async () => {
    fetchResumoConciliacao.mockResolvedValue({
      bancos: [],
      rodada: null,
      pendencias: Object.fromEntries(
        Object.keys(RESUMO.pendencias).map((k) => [k, par(0, 0)]),
      ),
    });
    render(<AbaConciliacao diretoria />);
    expect(
      await screen.findByText("Ainda não conciliado."),
    ).toBeInTheDocument();
  });

  it("começa em 'Recebido, aberto no Tiny' e troca de tipo chama fetchPendencias com o tipo", async () => {
    render(<AbaConciliacao diretoria />);
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenCalledWith(
        expect.objectContaining({ tipo: "recebido_aberto", pagina: 1 }),
      ),
    );
    fireEvent.change(screen.getByLabelText("Tipo de pendência"), {
      target: { value: "nota_sem_titulo" },
    });
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenLastCalledWith(
        expect.objectContaining({ tipo: "nota_sem_titulo", pagina: 1 }),
      ),
    );
  });

  it("destaca o casamento provável e mostra o critério com a legenda", async () => {
    render(<AbaConciliacao diretoria />);
    expect(await screen.findByText("conferir")).toBeInTheDocument();
    expect(screen.getByText("Cliente Alfa")).toBeInTheDocument();
    expect(screen.getByTitle("boleto sem CNPJ (provável)")).toHaveTextContent(
      "R3",
    );
  });

  it("pinta a linha do provável e deixa a do forte sem cor", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [
        {
          ...PENDENCIAS.itens[0],
          forca: "forte",
          criterio: "R1",
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            id: 2,
            nome: "Cliente Forte",
          },
        },
        PENDENCIAS.itens[0],
      ],
    });
    render(<AbaConciliacao diretoria />);
    expect((await screen.findByText("Cliente Alfa")).closest("tr")).toHaveClass(
      "bg-tint-success",
    );
    expect(screen.getByText("Cliente Forte").closest("tr")).not.toHaveClass(
      "bg-tint-success",
    );
  });

  it("no a receber em aberto pinta tudo que já bateu no banco, forte também", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [
        {
          ...PENDENCIAS.itens[0],
          forca: null,
          criterio: null,
          movimento: null,
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            id: 3,
            nome: "Cliente Sem Banco",
          },
        },
        {
          ...PENDENCIAS.itens[0],
          forca: "forte",
          criterio: "R1",
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            id: 2,
            nome: "Cliente Forte",
          },
        },
        PENDENCIAS.itens[0],
      ],
    });
    render(<AbaConciliacao diretoria />);
    fireEvent.change(await screen.findByLabelText("Tipo de pendência"), {
      target: { value: "receber_em_aberto" },
    });
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenLastCalledWith(
        expect.objectContaining({ tipo: "receber_em_aberto", pagina: 1 }),
      ),
    );
    expect(
      screen.getByRole("option", { name: "A receber em aberto (9)" }),
    ).toBeInTheDocument();
    expect(
      (await screen.findByText("Cliente Forte")).closest("tr"),
    ).toHaveClass("bg-tint-success");
    expect(screen.getByText("Cliente Alfa").closest("tr")).toHaveClass(
      "bg-tint-success",
    );
    expect(screen.getByText("Cliente Sem Banco").closest("tr")).not.toHaveClass(
      "bg-tint-success",
    );
    expect(screen.getByLabelText("Banco")).toBeDisabled();
  });

  it("casamento forte tem o selo 'forte' e o critério, nunca 'certo'", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [{ ...PENDENCIAS.itens[0], forca: "forte", criterio: "R1R" }],
    });
    render(<AbaConciliacao diretoria />);
    expect(await screen.findByText("forte")).toBeInTheDocument();
    expect(screen.queryByText("certo")).not.toBeInTheDocument();
    expect(screen.getByTitle("filial pela raiz do CNPJ")).toHaveTextContent(
      "R1R",
    );
  });

  it("baixado sem movimento mostra a liquidação", async () => {
    fetchPendencias.mockResolvedValue({
      ...PENDENCIAS,
      itens: [
        {
          titulo: {
            ...PENDENCIAS.itens[0].titulo,
            situacao: "pago",
            liquidacao: "2026-11-26",
          },
          movimento: null,
          forca: null,
          criterio: null,
          vencido: null,
        },
      ],
    });
    render(<AbaConciliacao diretoria />);
    expect(
      await screen.findByText(/liquidado 26\/11\/2026/),
    ).toBeInTheDocument();
  });

  it("desabilita o banco nos tipos sem movimento", async () => {
    render(<AbaConciliacao diretoria />);
    const banco = screen.getByLabelText("Banco");
    expect(banco).not.toBeDisabled();
    fireEvent.change(banco, { target: { value: "Itaú" } });
    fireEvent.change(screen.getByLabelText("Tipo de pendência"), {
      target: { value: "faturado_nao_recebido" },
    });
    expect(screen.getByLabelText("Banco")).toBeDisabled();
    await waitFor(() =>
      expect(fetchPendencias.mock.lastCall?.[0]).toMatchObject({
        tipo: "faturado_nao_recebido",
      }),
    );
    expect(fetchPendencias.mock.lastCall?.[0].banco).toBeUndefined();
  });

  it("apagar o texto da busca limpa o filtro sem Enter", async () => {
    render(<AbaConciliacao diretoria />);
    const campo = screen.getByLabelText("Buscar pendência");
    fireEvent.change(campo, { target: { value: "alfa" } });
    fireEvent.submit(campo);
    await waitFor(() =>
      expect(fetchPendencias).toHaveBeenLastCalledWith(
        expect.objectContaining({ busca: "alfa" }),
      ),
    );
    const chamadas = fetchPendencias.mock.calls.length;
    fireEvent.change(campo, { target: { value: "" } });
    await waitFor(() =>
      expect(fetchPendencias.mock.calls.length).toBeGreaterThan(chamadas),
    );
    expect(fetchPendencias.mock.lastCall?.[0].busca).toBeUndefined();
  });

  it("mostra o total das retiradas do sócio", async () => {
    render(<AbaConciliacao diretoria />);
    expect(await screen.findByText("Retiradas do sócio")).toBeInTheDocument();
    expect((await screen.findAllByText("R$ 800,00")).length).toBeGreaterThan(0);
    expect(await screen.findByText(/Sócio Beta/)).toBeInTheDocument();
  });

  it("o card de qualidade traz a série por semana: casamento e resultado das baixas", async () => {
    fetchQualidadeDaConciliacao.mockResolvedValue({
      rodadas: [
        {
          iniciada_em: "2026-12-08T16:15:00Z",
          receber: {
            casados: 9,
            movimentos: 10,
            valor: 1000,
            valor_casado: 870,
          },
          pagar: { casados: 4, movimentos: 5, valor: 500, valor_casado: 300 },
        },
      ],
      baixas: [
        {
          semana: "2026-12-07",
          baixado: 12,
          ja_pago_no_tiny: 1,
          divergente: 2,
          erro: 3,
        },
      ],
    });
    render(<AbaConciliacao diretoria />);
    const tabela = await screen.findByRole("table", {
      name: "Qualidade por semana",
    });
    const linha = (await within(tabela).findByText("07/12")).closest(
      "tr",
    ) as HTMLElement;
    expect(
      within(linha)
        .getAllByRole("cell")
        .map((c) => c.textContent),
    ).toEqual(["07/12", "87%", "60%", "12", "1", "2", "3"]);
    expect(fetchQualidadeDaConciliacao).toHaveBeenCalledWith(12);
  });

  it("explica os critérios da tabela de qualidade", async () => {
    render(<AbaConciliacao diretoria />);
    expect(
      (await screen.findAllByText("mesmo CNPJ, valor e data")).length,
    ).toBe(2);
    expect(
      screen.getByText("valor e data, sem CNPJ (provável)"),
    ).toBeInTheDocument();
  });

  it("busca a baixa no Tiny e as retiradas do sócio, e oferece os oito tipos", async () => {
    render(<AbaConciliacao diretoria />);
    await waitFor(() => expect(fetchSocio).toHaveBeenCalled());
    await waitFor(() => expect(fetchBaixarNoTiny).toHaveBeenCalled());
    await screen.findByText("R$ 5.050,00");
    const opcoes = within(screen.getByLabelText("Tipo de pendência"))
      .getAllByRole("option")
      .map((o) => (o as HTMLOptionElement).value)
      .filter(Boolean);
    expect(opcoes).toContain("entrada_sem_titulo");
    expect(opcoes).toContain("saida_sem_titulo");
    expect(opcoes).toHaveLength(8);
  });

  it("mostra o bloco 'Baixados pelo DataCore' com as colunas da diretoria", async () => {
    render(<AbaConciliacao diretoria />);
    expect(
      await screen.findByText("Baixados pelo DataCore"),
    ).toBeInTheDocument();
    await waitFor(() => expect(fetchBaixasDoDataCore).toHaveBeenCalled());
    expect(
      screen.getByRole("columnheader", { name: "Pedido por" }),
    ).toBeInTheDocument();
  });

  it("mostra Alert quando a API falha", async () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    fetchResumoConciliacao.mockRejectedValue(new Error("falhou"));
    render(<AbaConciliacao diretoria />);
    expect(
      await screen.findByText("A conciliação não carregou"),
    ).toBeInTheDocument();
  });
});

/**
 * Fora da diretoria (papel financeiro, ou admin fora dos ids 1, 3 e 4): a API já
 * manda o resumo cortado — `rodada` só com a data e sem os tipos de movimento
 * sem título. A tela esconde o resto e nem chama as rotas que dariam 403.
 * Spec: docs/superpowers/specs/2026-12-15-conciliacao-pagina-propria-design.md
 */
const RESUMO_CORTADO = {
  bancos: ["Banco A", "Banco B"],
  rodada: { iniciada_em: "2026-12-07T16:15:00Z" },
  pendencias: {
    recebido_aberto: par(2, 1500),
    pago_aberto: par(1, 500),
    faturado_nao_recebido: par(7, 7777),
    receber_em_aberto: par(9, 9277),
    nota_sem_titulo: par(4, 4444),
    baixado_sem_movimento: par(0, 0),
    faturado_nao_recebido_vencido: par(1, 700),
    nfse_sem_rps: par(2, 300),
  },
};

describe("AbaConciliacao — fora da diretoria", () => {
  beforeEach(() => {
    fetchResumoConciliacao.mockResolvedValue(RESUMO_CORTADO);
  });

  it("mostra só a data da conciliação, sem os percentuais", async () => {
    render(<AbaConciliacao diretoria={false} />);
    const linha = await screen.findByText(/Conciliado em 07\/12\/2026,? 13:15/);
    expect(linha.textContent).not.toMatch(/%/);
    expect(
      screen.queryByText(/do dinheiro que entrou/),
    ).not.toBeInTheDocument();
  });

  it("mostra os três cards operacionais e não o Movimento sem título", async () => {
    render(<AbaConciliacao diretoria={false} />);
    expect(await screen.findByText("R$ 2.000,00")).toBeInTheDocument();
    expect(screen.getByText("Faturado e não recebido")).toBeInTheDocument();
    expect(screen.getByText("Nota sem título")).toBeInTheDocument();
    expect(screen.queryByText("Movimento sem título")).not.toBeInTheDocument();
  });

  it("o tipo de pendência só oferece os seis tipos operacionais", async () => {
    render(<AbaConciliacao diretoria={false} />);
    await screen.findByText("R$ 2.000,00");
    const opcoes = within(screen.getByLabelText("Tipo de pendência"))
      .getAllByRole("option")
      .map((o) => (o as HTMLOptionElement).value)
      .filter(Boolean);
    expect(opcoes).toEqual([
      "recebido_aberto",
      "pago_aberto",
      "faturado_nao_recebido",
      "receber_em_aberto",
      "nota_sem_titulo",
      "baixado_sem_movimento",
    ]);
  });

  it("não mostra nem busca a baixa no Tiny, as retiradas do sócio e a qualidade", async () => {
    render(<AbaConciliacao diretoria={false} />);
    await screen.findByText("R$ 2.000,00");
    await waitFor(() => expect(fetchPendencias).toHaveBeenCalled());
    expect(fetchSocio).not.toHaveBeenCalled();
    expect(fetchQualidadeDaConciliacao).not.toHaveBeenCalled();
    expect(fetchBaixarNoTiny).not.toHaveBeenCalled();
    expect(fetchPedidoDeBaixa).not.toHaveBeenCalled();
    expect(screen.queryByText("Retiradas do sócio")).not.toBeInTheDocument();
    expect(
      screen.queryByText("Qualidade do casamento"),
    ).not.toBeInTheDocument();
    expect(
      screen.queryByText("mesmo CNPJ, valor e data"),
    ).not.toBeInTheDocument();
    // "Baixar no Tiny" fica só como rótulo do card, não como o bloco da baixa
    expect(screen.getAllByText("Baixar no Tiny")).toHaveLength(1);
  });

  it("vê o histórico 'Baixados pelo DataCore', sem as colunas da diretoria", async () => {
    render(<AbaConciliacao diretoria={false} />);
    expect(
      await screen.findByText("Baixados pelo DataCore"),
    ).toBeInTheDocument();
    await waitFor(() => expect(fetchBaixasDoDataCore).toHaveBeenCalled());
    expect(
      screen.queryByRole("columnheader", { name: "Pedido por" }),
    ).not.toBeInTheDocument();
  });
});
