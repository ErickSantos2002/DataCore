import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { DadosDaComissaoAPI } from "../../services/comissao";
import AbaComissao from "./AbaComissao";

/**
 * A aba de calculadora de comissão.
 *
 * É a única aba do Financeiro em que a pessoa DIGITA número que vira
 * pagamento — o Financeiro fecha o mês aqui e o valor sai para a folha. Por
 * isso o teste cobre a tela inteira, e não só a conta: o campo que não
 * atualiza, a linha que some com o vendedor errado ou o rateio que não
 * recalcula ao remover alguém pagam a pessoa errada tão bem quanto uma
 * alíquota trocada.
 *
 * A regra em si está testada em `comissaoDeVendas.test.ts` e
 * `comissaoDeServico.test.ts`; aqui o que se afirma é a ligação entre o que
 * se digita e o que se lê.
 */

/**
 * O mês que a API devolve. Por padrão vem vazio — sem vendas, sem faturamento
 * —, para os testes da conta continuarem digitando tudo à mão; os testes do
 * preenchimento trocam por um mês com dados. Nomes fictícios: o repo é público.
 */
function mesVazio(): DadosDaComissaoAPI {
  return {
    ano: 2026,
    mes: 11,
    faturamento_vendas: 0,
    faturamento_servicos: 0,
    vendedores: [],
    vendedores_conhecidos: [
      "Ana",
      "Beto",
      "Bruno",
      "Vendedor A",
      "Vendedor B",
      "Vendedor C",
      "Vendedor D",
      "Vendedor E",
    ],
    equipe_servicos: [
      { id: 1, nome: "Bia" },
      { id: 2, nome: "Zeca" },
    ],
  };
}
const api = vi.hoisted(() => ({
  buscar: vi.fn(),
}));
vi.mock("../../services/comissao", () => ({
  fetchDadosDaComissao: api.buscar,
}));

/** Abre a tela e espera a busca do mês terminar — senão ela apaga o digitado. */
async function abrir() {
  render(<AbaComissao />);
  await waitFor(() =>
    expect(screen.queryByText(/Buscando o mês/)).not.toBeInTheDocument(),
  );
}

/** O que a exportação de fato mandou para o `xlsx`, sem tocar em disco. */
const planilha = vi.hoisted(() => ({
  abas: [] as { nome: string; linhas: Record<string, unknown>[] }[],
  arquivo: "",
}));
vi.mock("xlsx", () => ({
  utils: {
    json_to_sheet: (linhas: Record<string, unknown>[]) => ({ linhas }),
    book_new: () => ({ livro: true }),
    book_append_sheet: (
      _livro: unknown,
      folha: { linhas: Record<string, unknown>[] },
      nome: string,
    ) => {
      planilha.abas.push({ nome, linhas: folha.linhas });
    },
  },
  writeFile: (_livro: unknown, nome: string) => {
    planilha.arquivo = nome;
  },
}));

/** Texto com o espaço duro do `Intl` normalizado para espaço comum. */
function texto(el: Element | null | undefined): string {
  return (el?.textContent ?? "").replace(/\s+/g, " ").trim();
}

/** A linha da tabela em que mora o vendedor de número `numero`. */
function linhaDoVendedor(numero: number): HTMLElement {
  const campo = screen.getByLabelText(`Nome do vendedor ${numero}`);
  const linha = campo.closest("tr");
  if (!linha) throw new Error(`linha do vendedor ${numero} não encontrada`);
  return linha;
}

/** A linha da tabela de serviço em que mora a pessoa de número `numero`. */
function linhaDaPessoa(numero: number): HTMLElement {
  const campo = screen.getByLabelText(`Nome da pessoa ${numero}`);
  const linha = campo.closest("tr");
  if (!linha) throw new Error(`linha da pessoa ${numero} não encontrada`);
  return linha;
}

function digitar(rotulo: string, valor: string) {
  fireEvent.change(screen.getByLabelText(rotulo), { target: { value: valor } });
}

/** Acrescenta um vendedor e preenche o que foi passado. */
function adicionarVendedor(
  numero: number,
  campos: {
    nome: string;
    inbound?: string;
    recompra?: string;
    outbound?: string;
  },
) {
  fireEvent.click(screen.getByRole("button", { name: /Adicionar vendedor/ }));
  digitar(`Nome do vendedor ${numero}`, campos.nome);
  if (campos.inbound) digitar(`Inbound do vendedor ${numero}`, campos.inbound);
  if (campos.recompra)
    digitar(`Recompra do vendedor ${numero}`, campos.recompra);
  if (campos.outbound)
    digitar(`Outbound do vendedor ${numero}`, campos.outbound);
}

/**
 * Um fechamento de cinco vendedores, com os números sintéticos e redondos do
 * `comissaoDeVendas.test.ts`: um vendendo nos dois canais, dois acima do
 * piso, um abaixo e um que não vendeu.
 */
function preencherFechamento() {
  digitar(
    "Faturamento total da equipe de vendas (base do rateio)",
    "1.000.000",
  );
  adicionarVendedor(1, {
    nome: "Vendedor A",
    inbound: "150.000",
    outbound: "70.000",
  });
  adicionarVendedor(2, { nome: "Vendedor B", inbound: "280.000" });
  adicionarVendedor(3, { nome: "Vendedor C", inbound: "250.000" });
  adicionarVendedor(4, { nome: "Vendedor D", inbound: "85.000" });
  adicionarVendedor(5, { nome: "Vendedor E" });
}

beforeEach(() => {
  planilha.abas = [];
  planilha.arquivo = "";
  api.buscar.mockReset();
  api.buscar.mockResolvedValue(mesVazio());
});

describe("Calculadora de Comissão — a tabela de vendedores", () => {
  it("abre vazia, dizendo o que fazer", async () => {
    await abrir();

    expect(
      screen.getByText(/Nenhum vendedor no fechamento/),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: /Adicionar vendedor/ }),
    ).toBeInTheDocument();
  });

  it("adicionar vendedor abre uma linha em branco", async () => {
    await abrir();

    fireEvent.click(screen.getByRole("button", { name: /Adicionar vendedor/ }));

    expect(screen.getByLabelText("Nome do vendedor 1")).toHaveValue("");
    expect(
      screen.queryByText(/Nenhum vendedor no fechamento/),
    ).not.toBeInTheDocument();
  });

  it("o que se digita vira comissão na mesma linha", async () => {
    await abrir();

    adicionarVendedor(1, { nome: "Ana", inbound: "700.000" });

    // 700.000 → faixa de 1% → 7.000 de comissão + 750 de bônus.
    const linha = texto(linhaDoVendedor(1));
    expect(linha).toContain("R$ 700.000,00");
    expect(linha).toContain("R$ 7.000,00");
    expect(linha).toContain("R$ 750,00");
    expect(linha).toContain("R$ 7.750,00");
  });

  it("a alíquota aplicada aparece na linha", async () => {
    // Sem ela, quem confere o fechamento não tem como saber por que dois
    // vendedores com faturamento parecido receberam percentuais diferentes.
    await abrir();

    adicionarVendedor(1, { nome: "Ana", inbound: "700.000" });

    expect(texto(linhaDoVendedor(1))).toContain("1%");
  });

  it("somar os três canais muda a faixa da linha inteira", async () => {
    await abrir();

    adicionarVendedor(1, { nome: "Ana", inbound: "300.000" });
    expect(texto(linhaDoVendedor(1))).toContain("0,75%");

    digitar("Outbound do vendedor 1", "300.000");

    expect(texto(linhaDoVendedor(1))).toContain("1%");
  });

  it("remover um vendedor tira a linha e recalcula o rateio dos outros", async () => {
    await abrir();
    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "1.000.000",
    );
    adicionarVendedor(1, { nome: "Ana", inbound: "100.000" });
    adicionarVendedor(2, { nome: "Bruno", inbound: "100.000" });
    // 1% de 1.000.000 dividido por dois.
    expect(texto(linhaDoVendedor(1))).toContain("R$ 5.000,00");

    fireEvent.click(
      screen.getByRole("button", { name: "Remover o vendedor 2" }),
    );

    expect(
      screen.queryByLabelText("Nome do vendedor 2"),
    ).not.toBeInTheDocument();
    // Agora o rateio inteiro é de um só.
    expect(texto(linhaDoVendedor(1))).toContain("R$ 10.000,00");
  });
});

describe("Calculadora de Comissão — o rateio de 1%", () => {
  it("mostra quanto cabe a cada vendedor", async () => {
    await abrir();
    adicionarVendedor(1, { nome: "Ana", inbound: "100.000" });
    adicionarVendedor(2, { nome: "Bruno", inbound: "100.000" });

    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "1.000.000",
    );

    expect(screen.getByText(/Rateio por vendedor/)).toBeInTheDocument();
    expect(
      texto(screen.getByText(/Rateio por vendedor/).parentElement),
    ).toContain("R$ 5.000,00");
  });

  it("avisa que não há rateio quando a empresa fatura menos de 500 mil", async () => {
    await abrir();
    adicionarVendedor(1, { nome: "Ana", inbound: "10.000" });

    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "400.000",
    );

    expect(
      texto(screen.getByText(/Rateio por vendedor/).parentElement),
    ).toContain("R$ 0,00");
    expect(screen.getByText(/abaixo de R\$\s500\.000,00/)).toBeInTheDocument();
  });

  it("marca quem está recebendo pelo piso, e não pela venda", async () => {
    // O Financeiro precisa enxergar isso de relance: é a diferença entre
    // "vendeu bem" e "não vendeu e o mínimo garantido cobriu".
    await abrir();
    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "1.000.000",
    );
    adicionarVendedor(1, { nome: "Ana", inbound: "700.000" });
    adicionarVendedor(2, { nome: "Bruno", inbound: "150.000" });

    expect(texto(linhaDoVendedor(2))).toContain("mínimo garantido");
    expect(texto(linhaDoVendedor(1))).not.toContain("mínimo garantido");
  });

  it("quem fatura menos de 75 mil fica fora do rateio, e a parte dele não é repassada", async () => {
    await abrir();
    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "1.000.000",
    );
    adicionarVendedor(1, { nome: "Ana", inbound: "700.000" });
    adicionarVendedor(2, { nome: "Beto", inbound: "50.000" });

    // Beto recebe só a comissão: 50.000 × 0,75%.
    expect(texto(linhaDoVendedor(2))).toContain("R$ 375,00");
    expect(texto(linhaDoVendedor(2))).toContain("fora do rateio");
    // O piso continua sendo 1% ÷ 2 = 5.000; Ana fica com a comissão, 7.750.
    expect(texto(linhaDoVendedor(1))).toContain("R$ 7.750,00");
    const rateio = texto(screen.getByText(/Rateio por vendedor/).parentElement);
    expect(rateio).toContain("R$ 5.000,00");
    // Ana alcançou o mínimo, mas a comissão dela passa do piso: o rateio não
    // é pago a ninguém, e a tela não pode dizer que é.
    expect(rateio).toContain("1 de 2 alcançou R$ 75.000,00");
    expect(rateio).toContain("ninguém recebe pelo rateio");
  });
});

describe("Calculadora de Comissão — quem recebe pelo rateio", () => {
  it("conta quem leva o piso, e não só quem alcançou o mínimo", async () => {
    await abrir();
    digitar(
      "Faturamento total da equipe de vendas (base do rateio)",
      "1.000.000",
    );
    // Piso: 1% ÷ 2 = 5.000. Ana (100 mil) ganharia 750 de comissão e leva o
    // piso; Beto fica abaixo de 75 mil.
    adicionarVendedor(1, { nome: "Ana", inbound: "100.000" });
    adicionarVendedor(2, { nome: "Beto", inbound: "50.000" });

    const rateio = texto(screen.getByText(/Rateio por vendedor/).parentElement);
    expect(rateio).toContain("1 de 2 alcançou");
    expect(rateio).toContain("1 recebe pelo rateio");
  });
});

describe("Calculadora de Comissão — incentivos inativos", () => {
  it("a tela avisa que os dois existem e estão desligados", async () => {
    await abrir();

    expect(
      screen.getByText("Dois incentivos ainda inativos"),
    ).toBeInTheDocument();
    // O corpo do aviso quebra em vários nós por causa dos destaques; o que
    // interessa é o texto inteiro do parágrafo.
    const aviso = texto(screen.getByText(/fazem parte/));
    expect(aviso).toContain("Inbound Plus");
    expect(aviso).toContain("Recompra Ativa");
    expect(aviso).toContain("inativos");
  });

  it("os campos aparecem, mas não aceitam digitação", async () => {
    await abrir();
    adicionarVendedor(1, { nome: "Ana", inbound: "100.000" });

    expect(screen.getByLabelText("Inbound Plus do vendedor 1")).toBeDisabled();
    expect(
      screen.getByLabelText("Recompras ativas do vendedor 1"),
    ).toBeDisabled();
  });
});

describe("Calculadora de Comissão — comissão de serviço", () => {
  it("o faturamento de serviços vira a base e o valor de cada pessoa", async () => {
    await abrir();

    digitar("Faturamento de serviços", "300.000");

    // 300.000 × 1% + 1.000 = 4.000 de base.
    expect(
      texto(screen.getByText(/Valor de referência/).parentElement),
    ).toContain("R$ 4.000,00");
    // O papel vem sem nome: quem o ocupou no mês se escolhe aqui.
    expect(screen.getByLabelText("Nome da pessoa 1")).toHaveValue("");
    expect(texto(linhaDaPessoa(1))).toContain("R$ 4.000,00"); // 100%
    expect(texto(linhaDaPessoa(2))).toContain("R$ 3.000,00"); // 75%
  });

  it("diz o degrau em que o faturamento caiu", async () => {
    await abrir();

    digitar("Faturamento de serviços", "300.000");

    expect(screen.getByText(/1% \+ R\$ 1\.000,00/)).toBeInTheDocument();
  });

  it("mudar o percentual de uma pessoa muda só o valor dela", async () => {
    await abrir();
    digitar("Faturamento de serviços", "200.000");

    digitar("Percentual da pessoa 2", "60");

    // Base 3.000: o primeiro papel segue com 100%, o segundo passa a 60%.
    expect(texto(linhaDaPessoa(1))).toContain("R$ 3.000,00");
    expect(texto(linhaDaPessoa(2))).toContain("R$ 1.800,00");
  });

  it("o total pago não é a base — os percentuais somam mais de 100%", async () => {
    await abrir();

    digitar("Faturamento de serviços", "200.000");

    // Base 3.000; 100% + 75% + 50% = 6.750.
    expect(texto(screen.getByText(/Total de serviço/).parentElement)).toContain(
      "R$ 6.750,00",
    );
  });
});

describe("Calculadora de Comissão — um fechamento inteiro", () => {
  it("leva o que se digita até o total a pagar do mês", async () => {
    await abrir();

    preencherFechamento();

    // Piso de 1.000.000 × 1% ÷ 5 = 2.000.
    expect(texto(linhaDoVendedor(1))).toContain("R$ 2.425,00"); // dois canais
    expect(texto(linhaDoVendedor(2))).toContain("R$ 2.350,00");
    expect(texto(linhaDoVendedor(3))).toContain("R$ 2.125,00");
    expect(texto(linhaDoVendedor(4))).toContain("R$ 2.000,00"); // piso
    // E não vendeu: fora do rateio, e a parte dele não vai para ninguém.
    expect(texto(linhaDoVendedor(5))).toContain("fora do rateio");
    expect(texto(screen.getByText(/Total a pagar/).parentElement)).toContain(
      "R$ 8.900,00",
    );
  });
});

describe("Calculadora de Comissão — exportação", () => {
  it("sem vendedor fica desabilitado, e habilita com o primeiro", async () => {
    // Sem linha nenhuma sairia planilha só com o cabeçalho — a regra das telas.
    await abrir();
    const exportar = screen.getByRole("button", { name: /Exportar/ });

    expect(exportar).toBeDisabled();

    adicionarVendedor(1, { nome: "Vendedor A" });
    expect(exportar).toBeEnabled();
  });

  it("leva as duas tabelas para a planilha", async () => {
    await abrir();
    preencherFechamento();
    digitar("Faturamento de serviços", "300.000");

    fireEvent.click(screen.getByRole("button", { name: /Exportar/ }));

    expect(planilha.abas.map((aba) => aba.nome)).toEqual(["Vendas", "Serviço"]);
    expect(planilha.abas[0].linhas).toHaveLength(5);
    expect(planilha.abas[0].linhas[0]).toMatchObject({
      Vendedor: "Vendedor A",
      Recebe: 2425,
    });
    expect(planilha.abas[1].linhas[0]).toMatchObject({ "% do papel": 1 });
    expect(planilha.arquivo).toMatch(
      /^comissao-\d{4}-\d{2}-\d{4}-\d{2}-\d{2}\.xlsx$/,
    );
  });

  it("exporta o número, não o texto formatado", async () => {
    // Planilha com "R$ 7.750,00" em texto não soma no Excel — e a primeira
    // coisa que alguém faz com o arquivo é somar a coluna.
    await abrir();
    adicionarVendedor(1, { nome: "Ana", inbound: "700.000" });

    fireEvent.click(screen.getByRole("button", { name: /Exportar/ }));

    expect(typeof planilha.abas[0].linhas[0].Comissão).toBe("number");
  });
});

describe("Calculadora de Comissão — preenchimento automático do mês", () => {
  function mesComVendas(): DadosDaComissaoAPI {
    return {
      ...mesVazio(),
      faturamento_vendas: 800_000,
      faturamento_servicos: 150_000,
      vendedores: [
        {
          nome: "Ana",
          inbound: 100_000,
          recompra: 5_000,
          outbound: 0,
          sem_canal: 2_500,
          notas_sem_canal: 1,
        },
        {
          nome: "Bruno",
          inbound: 0,
          recompra: 0,
          outbound: 30_000,
          sem_canal: 0,
          notas_sem_canal: 0,
        },
      ],
    };
  }

  it("abre no mês anterior, já com vendedores, canais e faturamentos", async () => {
    api.buscar.mockResolvedValue(mesComVendas());
    await abrir();

    const hoje = new Date();
    const anterior = new Date(hoje.getFullYear(), hoje.getMonth() - 1, 1);
    expect(api.buscar).toHaveBeenCalledWith(
      anterior.getFullYear(),
      anterior.getMonth() + 1,
    );
    expect(screen.getByLabelText("Nome do vendedor 1")).toHaveValue("Ana");
    expect(screen.getByLabelText("Inbound do vendedor 1")).toHaveValue(
      "100.000,00",
    );
    expect(screen.getByLabelText("Recompra do vendedor 1")).toHaveValue(
      "5.000,00",
    );
    expect(screen.getByLabelText("Outbound do vendedor 2")).toHaveValue(
      "30.000,00",
    );
    expect(
      screen.getByLabelText(
        "Faturamento total da equipe de vendas (base do rateio)",
      ),
    ).toHaveValue("800.000,00");
    expect(screen.getByLabelText("Faturamento de serviços")).toHaveValue(
      "150.000,00",
    );
  });

  it("mostra à parte o que ainda está sem canal, fora da conta", async () => {
    api.buscar.mockResolvedValue(mesComVendas());
    await abrir();

    const aviso = texto(
      screen.getByText("Notas sem canal marcado").parentElement,
    );
    expect(aviso).toContain("R$ 2.500,00");
    expect(aviso).toContain("1 nota");
    expect(texto(screen.getByLabelText("Sem canal do vendedor 1"))).toContain(
      "R$ 2.500,00",
    );
    // O total da Ana é só o que tem canal: 100.000 + 5.000.
    expect(texto(linhaDoVendedor(1))).toContain("R$ 105.000,00");
  });

  it("sem nota sem canal, não há aviso", async () => {
    await abrir();
    expect(
      screen.queryByText("Notas sem canal marcado"),
    ).not.toBeInTheDocument();
  });

  it("o que veio preenchido continua editável", async () => {
    api.buscar.mockResolvedValue(mesComVendas());
    await abrir();

    digitar("Inbound do vendedor 1", "102.500");

    expect(texto(linhaDoVendedor(1))).toContain("R$ 107.500,00");
  });

  it("trocar o mês busca de novo e troca o fechamento de vendas", async () => {
    api.buscar.mockResolvedValue(mesComVendas());
    await abrir();
    api.buscar.mockResolvedValue(mesVazio());

    const seletor = screen.getByLabelText("Mês das vendas");
    const outro = within(seletor).getAllByRole(
      "option",
    )[3] as HTMLOptionElement;
    fireEvent.change(seletor, { target: { value: outro.value } });
    await waitFor(() =>
      expect(
        screen.getByText(/Nenhum vendedor no fechamento/),
      ).toBeInTheDocument(),
    );

    const [ano, mes] = outro.value.split("-").map(Number);
    expect(api.buscar).toHaveBeenLastCalledWith(ano, mes);
    // O serviço não mudou de mês: segue com o faturamento que tinha.
    expect(screen.getByLabelText("Faturamento de serviços")).toHaveValue(
      "150.000,00",
    );
  });

  it("escolher o nome numa linha nova puxa o que ele vendeu no mês", async () => {
    api.buscar.mockResolvedValue(mesComVendas());
    await abrir();

    fireEvent.click(screen.getByRole("button", { name: /Adicionar vendedor/ }));
    digitar("Nome do vendedor 3", "Bruno");

    expect(screen.getByLabelText("Outbound do vendedor 3")).toHaveValue(
      "30.000,00",
    );
  });

  it("o seletor de pessoa do serviço oferece a equipe", async () => {
    await abrir();

    const opcoes = within(screen.getByLabelText("Nome da pessoa 1"))
      .getAllByRole("option")
      .map((o) => o.textContent);
    expect(opcoes).toEqual(["Escolha a pessoa", "Bia", "Zeca"]);
  });

  it("se a busca falha, avisa e deixa digitar", async () => {
    api.buscar.mockRejectedValue(new Error("fora do ar"));
    vi.spyOn(console, "error").mockImplementation(() => {});
    await abrir();

    expect(
      screen.getByText("Valores do mês não carregaram"),
    ).toBeInTheDocument();
    adicionarVendedor(1, { nome: "Ana", inbound: "700.000" });
    expect(texto(linhaDoVendedor(1))).toContain("R$ 7.750,00");
  });
});
