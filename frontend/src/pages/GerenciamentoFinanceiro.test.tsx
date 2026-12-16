import type { ReactNode } from "react";
import { fireEvent, render, screen, within } from "@testing-library/react";
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import GerenciamentoFinanceiro from "./GerenciamentoFinanceiro";
import { anoCorrente } from "./financeiro/financeiro";
import type { RespostaDoBalancete } from "../services/resultado";

/**
 * Teste de caracterização da tela de Gerenciamento Financeiro.
 *
 * Fixa o comportamento que existia ANTES da migração para o design system.
 * É a primeira tela da Fase 3 com **abas**, e o que ela faz de próprio —
 * agregar vendas e serviços por ano e mês, contar transação, calcular
 * variação ano contra ano e montar o balancete a partir do prefixo da
 * categoria da conta a pagar — não está escrito em nenhum outro lugar.
 *
 * Tudo é observado pela tela renderizada. As duas abas que são componente à
 * parte (`CentroCustoTab` e `MetaTab`) têm teste próprio e aqui entram como
 * dublê que **escreve as props recebidas na tela**: o que se afirma não é o
 * dublê, é a conta que a página fez para preencher a prop — em especial o
 * faturamento do ano anterior, que nasce aqui e é consumido lá.
 */

/**
 * O faturamento chega somado pela API, em linhas de mês.
 *
 * O dublê roda a `seriesDaApi` DE VERDADE sobre essas linhas: o que se afirma
 * nos testes abaixo é a conta da tela sobre a resposta da API, e não um
 * objeto de séries escrito à mão que passaria mesmo se a distribuição por
 * ano e mês estivesse errada.
 */
const estadoFaturamento = vi.hoisted(() => ({
  linhas: [] as {
    ano: number;
    mes: number;
    produto: number;
    servico: number;
    quantidade_produto: number;
    quantidade_servico: number;
  }[],
  carregando: false,
  erro: null as string | null,
}));
vi.mock("./financeiro/useFaturamento", async () => {
  const { seriesDaApi } = await vi.importActual<
    typeof import("./financeiro/financeiro")
  >("./financeiro/financeiro");
  return {
    useFaturamento: () => ({
      ...seriesDaApi(estadoFaturamento.linhas),
      carregando: estadoFaturamento.carregando,
      erro: estadoFaturamento.erro,
      recarregar: vi.fn(),
    }),
  };
});

/**
 * O Balancete busca o próprio dado (`useBalancete`) e a página não lê mais as
 * contas a pagar. `estadoPagar` fica só para provar isso: com as contas
 * "carregando", a aba abre do mesmo jeito.
 */
const estadoPagar = vi.hoisted(() => ({
  contas: [] as Record<string, unknown>[],
  carregando: false,
  erro: null as string | null,
}));
vi.mock("../context/ContasPagarContext", () => ({
  useContasPagar: () => estadoPagar,
}));

/**
 * O dublê roda a `balanceteDaApi` DE VERDADE sobre a resposta da rota: o que
 * se afirma é o que a tela desenha a partir do JSON, e não um `Balancete`
 * escrito à mão. A rota devolve só o ano pedido.
 */
const estadoBalancete = vi.hoisted(() => ({
  respostas: {} as Record<number, RespostaDoBalancete>,
  carregando: false,
  erro: null as string | null,
}));
vi.mock("./financeiro/useBalancete", async () => {
  const { balanceteDaApi } = await vi.importActual<
    typeof import("./financeiro/financeiro")
  >("./financeiro/financeiro");
  return {
    useBalancete: (ano: number) => ({
      dado:
        estadoBalancete.carregando || estadoBalancete.erro
          ? null
          : balanceteDaApi(
              estadoBalancete.respostas[ano] ?? respostaDoBalancete(ano),
            ),
      carregando: estadoBalancete.carregando,
      erro: estadoBalancete.erro,
    }),
  };
});

// A tela chama `useContasReceber()` e descarta o retorno — o provider existe
// só para a busca acontecer. Sem o dublê o hook estoura por falta de provider.
const estadoReceber = vi.hoisted(() => ({
  contas: [] as Record<string, unknown>[],
  carregando: false,
  erro: null as string | null,
}));
vi.mock("../context/ContasReceberContext", () => ({
  useContasReceber: () => estadoReceber,
}));

vi.mock("./financeiro/AbaCentroCusto", () => ({
  default: ({
    anoCentro,
    setAnoCentro,
  }: {
    anoCentro: number;
    setAnoCentro: (a: number) => void;
  }) => (
    <div>
      <p>centro de custo · ano {anoCentro}</p>
      <button type="button" onClick={() => setAnoCentro(2023)}>
        trocar ano do centro
      </button>
    </div>
  ),
}));

vi.mock("./financeiro/AbaBancos", () => ({
  default: ({
    filtroInicial,
  }: {
    filtroInicial?: Record<string, string | undefined>;
  }) => <p>bancos · filtro {JSON.stringify(filtroInicial ?? null)}</p>,
}));

const alertasDoCaixa = vi.hoisted(() => ({ lista: [] as unknown[] }));
vi.mock("./financeiro/AbaCaixa", () => ({
  default: ({ onVerNoExtrato }: { onVerNoExtrato: (a: unknown) => void }) => (
    <div>
      <p>caixa</p>
      {alertasDoCaixa.lista.map((a, i) => (
        <button key={i} type="button" onClick={() => onVerNoExtrato(a)}>
          ver alerta {i}
        </button>
      ))}
    </div>
  ),
}));

vi.mock("./financeiro/AbaCustos", () => ({
  default: () => <p>custos e dívida</p>,
}));

vi.mock("./financeiro/AbaResultado", () => ({
  default: ({ ano }: { ano: number }) => <p>resultado · ano {ano}</p>,
}));

vi.mock("./financeiro/AbaNotasEntrada", () => ({
  default: () => <p>notas de entrada</p>,
}));

vi.mock("./financeiro/AbaComissao", () => ({
  default: () => <p>calculadora de comissão</p>,
}));

vi.mock("./financeiro/AbaMeta", () => ({
  default: ({
    faturamentoAnoAnterior,
    anoAnterior,
  }: {
    faturamentoAnoAnterior?: number;
    anoAnterior?: number;
  }) => (
    <p>
      meta · ano {String(anoAnterior)} · faturamento{" "}
      {String(faturamentoAnoAnterior)}
    </p>
  ),
}));

/**
 * Dublê do recharts.
 *
 * Em jsdom o `ResponsiveContainer` mede 0x0 e o recharts de verdade não
 * desenha nada — não dá para ler o que o gráfico recebeu. O dublê troca cada
 * gráfico por uma lista com um item por ponto, escrito como `chave=valor` na
 * ordem em que a tela montou o objeto. Assim o teste fixa o que interessa
 * (o que agrupa, o que acumula, quais séries entram) sem depender de pixel.
 * Mesmo idioma de `ContasReceber.test.tsx`.
 */
type DadoGrafico = Record<string, unknown>;
type PropsGrafico = {
  data?: DadoGrafico[];
  dataKey?: string | number;
  children?: ReactNode;
};
vi.mock("recharts", () => {
  const semDesenho = () => null;
  const Lista = ({ data = [] }: PropsGrafico) => (
    <ul>
      {data.map((dado, i) => (
        <li key={i}>
          {Object.entries(dado)
            .map(([chave, valor]) => `${chave}=${String(valor)}`)
            .join(" ")}
        </li>
      ))}
    </ul>
  );
  const Grafico = ({ data, children }: PropsGrafico) => (
    <div>
      <Lista data={data} />
      {children}
    </div>
  );
  return {
    ResponsiveContainer: ({ children }: PropsGrafico) => <div>{children}</div>,
    BarChart: Grafico,
    LineChart: Grafico,
    // Os quatro gráficos de variação recebem o MESMO array e se distinguem
    // só pelo `dataKey`. Sem anunciá-lo aqui não daria para provar que cada
    // cartão plota o par de anos que o título dele promete.
    Bar: ({ dataKey, children }: PropsGrafico) => (
      <div>
        <span>série {String(dataKey)}</span>
        {children}
      </div>
    ),
    Line: ({ dataKey }: PropsGrafico) => <span>série {String(dataKey)}</span>,
    XAxis: semDesenho,
    YAxis: semDesenho,
    CartesianGrid: semDesenho,
    Tooltip: semDesenho,
    Legend: semDesenho,
    ReferenceLine: semDesenho,
    Cell: semDesenho,
  };
});

/**
 * Sonda do roteador: escreve na tela o `search` atual e oferece um "voltar".
 *
 * A aba mora na URL; o que se afirma é a URL que a pessoa veria (e poderia
 * mandar a alguém), e se trocar de aba empilha histórico ou não.
 */
function Sonda() {
  const local = useLocation();
  const navegar = useNavigate();
  return (
    <div>
      <p data-testid="url">{local.pathname + local.search}</p>
      <button type="button" onClick={() => navegar(-1)}>
        voltar do navegador
      </button>
    </div>
  );
}

/**
 * Monta a página como o roteador monta: dentro de `/financeiro`, com a URL
 * dada. `antes` é o histórico anterior — de onde a pessoa veio.
 */
function renderizar(url = "/financeiro", antes: string[] = []) {
  return render(
    <MemoryRouter initialEntries={[...antes, url]}>
      <Routes>
        <Route
          path="/financeiro"
          element={
            <>
              <GerenciamentoFinanceiro />
              <Sonda />
            </>
          }
        />
        <Route path="*" element={<Sonda />} />
      </Routes>
    </MemoryRouter>,
  );
}

function urlAtual(): string {
  return screen.getByTestId("url").textContent ?? "";
}

/** Texto com o espaço duro do `Intl` normalizado para espaço comum. */
function texto(el: Element | null | undefined): string {
  return (el?.textContent ?? "").replace(/\s+/g, " ").trim();
}

/** O cartão de um título — o bloco que contém o gráfico ou a tabela dele. */
function cartao(titulo: string | RegExp): HTMLElement {
  return screen.getByText(titulo).parentElement as HTMLElement;
}

/** Os pontos de um gráfico, um por item da lista do dublê. */
function pontos(titulo: string | RegExp): string[] {
  return within(cartao(titulo))
    .getAllByRole("listitem")
    .map((li) => texto(li));
}

/** As células de uma linha de tabela achada pelo rótulo da primeira coluna. */
function linha(titulo: string | RegExp, rotulo: string): string[] {
  const linhas = within(cartao(titulo)).getAllByRole("row");
  const achada = linhas.find((l) => texto(l.firstElementChild) === rotulo);
  if (!achada) throw new Error(`linha "${rotulo}" não encontrada`);
  return within(achada)
    .getAllByRole("cell")
    .map((c) => texto(c));
}

/** A última célula de uma linha — a coluna de total do ano. */
function total(celulas: string[]): string {
  return celulas[celulas.length - 1];
}

/**
 * O cartão de KPI de um ano.
 *
 * O número do ano aparece em três lugares (o botão que liga o ano, o cartão e
 * o cabeçalho da tabela); o cartão é o único cujo bloco fala em transações.
 */
function kpi(ano: number): string {
  const cartao = screen
    .getAllByText(String(ano))
    .map((el) => el.parentElement)
    .find((pai) => (pai?.textContent ?? "").includes("transações"));
  if (!cartao) throw new Error(`cartão do ano ${ano} não encontrado`);
  return texto(cartao);
}

/**
 * Um KPI do topo do Balancete.
 *
 * "Saldo do Período" é rótulo do KPI e também da última linha da tabela; o
 * escopo do cartão do seletor de ano separa os dois sem depender de tag.
 */
function kpiBalancete(rotulo: string): string {
  const cartaoAno = screen.getByText("Ano:").parentElement as HTMLElement;
  return texto(within(cartaoAno).getByText(rotulo).parentElement);
}

/**
 * Um controle clicável pelo nome, seja ele `button` ou `tab`.
 *
 * O seletor é tolerante de propósito: a migração troca os botões de aba
 * feitos à mão pelo primitivo `Tabs`, que renderiza `role="tab"`. O que o
 * teste afirma é que existe um controle com aquele nome e que clicá-lo troca
 * o conteúdo — não com que papel ARIA ele nasceu.
 */
function controle(nome: string | RegExp): HTMLElement {
  const botoes = screen.queryAllByRole("button", { name: nome });
  if (botoes.length > 0) return botoes[0];
  return screen.getByRole("tab", { name: nome });
}

function abrirAba(nome: string) {
  fireEvent.click(controle(nome));
}

/** Uma linha de `/faturamento/mensal`, com os campos que faltam zerados. */
function mesDaApi(
  ano: number,
  mes: number,
  campos: {
    produto?: number;
    servico?: number;
    quantidade_produto?: number;
    quantidade_servico?: number;
  },
) {
  return {
    ano,
    mes,
    produto: 0,
    servico: 0,
    quantidade_produto: 0,
    quantidade_servico: 0,
    ...campos,
  };
}

/**
 * Base fechada, com número redondo, usada na maior parte do arquivo.
 *
 * Vendas: jan/25 150.000 (duas notas) · fev/25 200.000 · jan/26 300.000, mais
 * uma linha de 2021 que está FORA da janela de anos da tela.
 * Serviços: jan/25 50.000 · mar/26 20.000.
 *
 * → 2025 combinado 400.000 em 4 transações · 2026 combinado 320.000 em 2.
 */
function baseFechada() {
  estadoFaturamento.linhas = [
    mesDaApi(2025, 1, {
      produto: 150_000,
      quantidade_produto: 2,
      servico: 50_000,
      quantidade_servico: 1,
    }),
    mesDaApi(2025, 2, { produto: 200_000, quantidade_produto: 1 }),
    mesDaApi(2026, 1, { produto: 300_000, quantidade_produto: 1 }),
    mesDaApi(2026, 3, { servico: 20_000, quantidade_servico: 1 }),
    // Fora da janela: a API só devolve o que se pede, mas quem pedir 2021 não
    // pode vê-lo somado dentro de 2022.
    mesDaApi(2021, 1, { produto: 999_999, quantidade_produto: 1 }),
  ];
}

/** Doze meses com os valores nos meses dados (1 = janeiro). */
function doze(...meses: [number, number][]): number[] {
  const valores = Array(12).fill(0);
  for (const [mes, valor] of meses) valores[mes - 1] = valor;
  return valores;
}

/** A resposta da rota para um ano sem nada. */
function respostaDoBalancete(
  ano: number,
  campos: Partial<RespostaDoBalancete> = {},
): RespostaDoBalancete {
  return {
    ano,
    vendas: doze(),
    servicos: doze(),
    saidas: [],
    parcelado_para_depois: 0,
    ajustes: [],
    dbt_em: null,
    ...campos,
  };
}

/**
 * O balancete de 2026 e o de 2025, como a rota os devolve.
 *
 * Março fecha empatado com a entrada de serviço do mês: 20.000 de cada lado,
 * o que dá o mês de saldo exatamente zero. E o grupo "2" é o que separa
 * ordenação numérica de alfabética: como texto, "10" viria antes de "2". O
 * grupo `sem` vem por último, como a API o manda.
 */
function balanceteDoGold() {
  estadoBalancete.respostas = {
    2026: respostaDoBalancete(2026, {
      vendas: doze([1, 300_000]),
      servicos: doze([3, 20_000]),
      saidas: [
        { grupo: "1", valores: doze([1, 1000]) },
        { grupo: "2", valores: doze([3, 20_000]) },
        { grupo: "10", valores: doze([1, 2000]) },
        { grupo: "sem", valores: doze([2, 500]) },
      ],
    }),
    2025: respostaDoBalancete(2025, {
      vendas: doze([2, 400_000]),
      saidas: [{ grupo: "1", valores: doze([1, 9999]) }],
    }),
  };
}

beforeEach(() => {
  // A tela lê `new Date().getFullYear()` para decidir qual é o ano anterior.
  // Sem relógio fixo, o teste do faturamento do ano passado passaria a
  // depender do dia em que roda.
  vi.useFakeTimers();
  vi.setSystemTime(new Date("2026-09-01T12:00:00"));
  estadoFaturamento.linhas = [];
  estadoFaturamento.carregando = false;
  estadoPagar.contas = [];
  estadoPagar.carregando = false;
  estadoFaturamento.erro = null;
  estadoPagar.erro = null;
  estadoReceber.erro = null;
  estadoBalancete.respostas = {};
  estadoBalancete.carregando = false;
  estadoBalancete.erro = null;
});

afterEach(() => {
  vi.useRealTimers();
});

describe("Financeiro — carregando, aba por aba", () => {
  // Até 15/12/2026 a página inteira esperava o faturamento e as contas a
  // pagar — que trazem TODAS as contas pelo contexto — antes de abrir
  // qualquer aba. Quem só queria olhar o Caixa ou o extrato esperava por
  // dado que aquelas abas nunca leem. Agora só segura quem usa.

  it.each([
    ["Visão Geral", "visao-geral", () => (estadoFaturamento.carregando = true)],
    ["Meta", "meta", () => (estadoFaturamento.carregando = true)],
    ["Balancete", "balancete", () => (estadoBalancete.carregando = true)],
  ])(
    "a aba %s (?aba=%s) mostra o carregamento enquanto o dado dela não chega",
    (_rotulo, slug, ligar) => {
      ligar();
      baseFechada();
      renderizar(`/financeiro?aba=${slug}`);

      expect(
        screen.getByText(/Carregando dados financeiros/),
      ).toBeInTheDocument();
      expect(screen.queryByText("Comparativo Mensal")).not.toBeInTheDocument();
      expect(screen.queryByText(/^Balancete —/)).not.toBeInTheDocument();
      expect(screen.queryByText(/^meta ·/)).not.toBeInTheDocument();
      // A barra de abas já está lá: dá para ir para outra enquanto espera.
      expect(screen.getByRole("tab", { name: "Caixa" })).toBeInTheDocument();
    },
  );

  it.each([
    ["Bancos", "bancos", /^bancos ·/],
    ["Caixa", "caixa", /^caixa$/],
    ["Custos e dívida", "custos", /^custos e dívida$/],
    ["Notas de Entrada", "notas-de-entrada", /^notas de entrada$/],
    ["Centro de Custo", "centro-de-custo", /^centro de custo ·/],
  ])(
    "a aba %s abre na hora, sem esperar faturamento nem contas a pagar",
    (_rotulo, slug, conteudo) => {
      estadoFaturamento.carregando = true;
      estadoPagar.carregando = true;
      renderizar(`/financeiro?aba=${slug}`);

      expect(screen.getByText(conteudo)).toBeInTheDocument();
      expect(
        screen.queryByText(/Carregando dados financeiros/),
      ).not.toBeInTheDocument();
    },
  );

  it("a aba Resultado abre na hora, sem esperar faturamento nem contas a pagar", () => {
    estadoFaturamento.carregando = true;
    estadoPagar.carregando = true;
    renderizar("/financeiro?aba=resultado");

    expect(screen.getByText("resultado · ano 2026")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Resultado" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
    expect(
      screen.queryByText(/Carregando dados financeiros/),
    ).not.toBeInTheDocument();
  });

  it("a barra tem Resultado logo depois de Balancete", () => {
    baseFechada();
    renderizar();

    const nomes = screen.getAllByRole("tab").map((t) => t.textContent);
    expect(nomes.indexOf("Resultado")).toBe(nomes.indexOf("Balancete") + 1);
  });

  it("o Balancete abre mesmo com as contas a pagar e o faturamento carregando", () => {
    // Ele busca o próprio dado: nem a lista de contas a pagar (que a página
    // nem lê mais) nem o faturamento seguram a aba.
    balanceteDoGold();
    estadoPagar.carregando = true;
    estadoFaturamento.carregando = true;
    renderizar("/financeiro?aba=balancete");

    expect(screen.getByText("Balancete — 2026")).toBeInTheDocument();
    expect(
      screen.queryByText(/Carregando dados financeiros/),
    ).not.toBeInTheDocument();
  });

  it("a Visão Geral não espera as contas a pagar, que ela não lê", () => {
    baseFechada();
    estadoPagar.carregando = true;
    renderizar();

    expect(screen.getByText("Comparativo Mensal")).toBeInTheDocument();
  });
});

describe("Financeiro — a aba mora na URL", () => {
  it("abre direto na aba que vem na URL", () => {
    baseFechada();
    renderizar("/financeiro?aba=balancete");

    expect(screen.getByText("Balancete — 2026")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Balancete" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it.each([
    ["/financeiro"],
    ["/financeiro?aba=nao-existe"],
    ["/financeiro?aba=conciliacao"],
  ])("sem aba válida em %s, cai na Visão Geral", (url) => {
    baseFechada();
    renderizar(url);

    expect(screen.getByText("Comparativo Mensal")).toBeInTheDocument();
    expect(screen.getByRole("tab", { name: "Visão Geral" })).toHaveAttribute(
      "aria-selected",
      "true",
    );
  });

  it("trocar de aba escreve a aba na URL", () => {
    baseFechada();
    renderizar();

    abrirAba("Caixa");
    expect(urlAtual()).toBe("/financeiro?aba=caixa");

    abrirAba("Notas de Entrada");
    expect(urlAtual()).toBe("/financeiro?aba=notas-de-entrada");
  });

  it("trocar de aba não empilha histórico: voltar sai da página", () => {
    // Cada clique na barra empilhando uma entrada faria o "voltar" do
    // navegador passear por todas as abas visitadas antes de sair dali.
    baseFechada();
    renderizar("/financeiro", ["/inicio"]);

    abrirAba("Caixa");
    abrirAba("Bancos");
    abrirAba("Meta");
    fireEvent.click(screen.getByText("voltar do navegador"));

    expect(urlAtual()).toBe("/inicio");
  });
});

describe("Financeiro — falha de carga", () => {
  it("avisa qual busca falhou, em vez de abrir zerada em silêncio", () => {
    // Sem o aviso, a API caída dá uma tela igualzinha à de um mês sem
    // faturamento: cinco anos com "Sem dados" e nenhuma pista de que o
    // número não existe porque a rede caiu.
    baseFechada();
    estadoFaturamento.erro = "Não foi possível carregar o faturamento.";
    renderizar();

    expect(
      screen.getByText("Não foi possível carregar o faturamento."),
    ).toBeInTheDocument();
  });

  it("o aviso acompanha a pessoa para qualquer aba", () => {
    // O dado que faltou alimenta mais de uma aba; o aviso preso à Visão Geral
    // sumiria justamente para quem foi olhar o Balancete.
    baseFechada();
    estadoFaturamento.erro = "Não foi possível carregar o faturamento.";
    renderizar();

    abrirAba("Balancete");

    expect(
      screen.getByText("Não foi possível carregar o faturamento."),
    ).toBeInTheDocument();
  });

  it("sem falha nenhuma, nenhum aviso", () => {
    baseFechada();
    renderizar();

    expect(
      screen.queryByText(/Não foi possível carregar/),
    ).not.toBeInTheDocument();
  });
});

describe("Financeiro — as quatro abas", () => {
  it("abre na Visão Geral", () => {
    baseFechada();
    renderizar();

    expect(screen.getByText("Comparativo Mensal")).toBeInTheDocument();
    expect(screen.queryByText(/^Balancete —/)).not.toBeInTheDocument();
  });

  it("não tem mais a aba Conciliação, que virou a página /conciliacao", () => {
    // Saiu em 15/12/2026 para o papel financeiro conseguir abrir.
    baseFechada();
    renderizar();

    expect(screen.getByRole("tab", { name: "Bancos" })).toBeInTheDocument();
    expect(
      screen.queryByRole("tab", { name: "Conciliação" }),
    ).not.toBeInTheDocument();
  });

  it("cada aba mostra o seu conteúdo e esconde o das outras", () => {
    baseFechada();
    renderizar();

    abrirAba("Balancete");
    expect(screen.getByText("Balancete — 2026")).toBeInTheDocument();
    expect(screen.queryByText("Comparativo Mensal")).not.toBeInTheDocument();

    abrirAba("Centro de Custo");
    expect(screen.getByText(/centro de custo/)).toBeInTheDocument();
    expect(screen.queryByText("Balancete — 2026")).not.toBeInTheDocument();

    abrirAba("Meta");
    expect(screen.getByText(/^meta ·/)).toBeInTheDocument();
    expect(screen.queryByText(/centro de custo/)).not.toBeInTheDocument();

    abrirAba("Visão Geral");
    expect(screen.getByText("Comparativo Mensal")).toBeInTheDocument();
  });

  it("o subtítulo lista os anos até o corrente", () => {
    baseFechada();
    renderizar();
    expect(
      screen.getByText(new RegExp(`2022 · .*${anoCorrente()} —`)),
    ).toBeInTheDocument();
  });

  it("o ano do Centro de Custo é da página e sobrevive à troca de aba", () => {
    // O estado mora aqui de propósito: sair para o Balancete e voltar não
    // pode devolver a aba de custo ao ano padrão.
    baseFechada();
    renderizar();

    abrirAba("Centro de Custo");
    // nasce no ano corrente, não num ano fixo
    expect(
      screen.getByText(`centro de custo · ano ${anoCorrente()}`),
    ).toBeInTheDocument();
    fireEvent.click(
      screen.getByRole("button", { name: "trocar ano do centro" }),
    );
    expect(screen.getByText("centro de custo · ano 2023")).toBeInTheDocument();

    abrirAba("Balancete");
    abrirAba("Centro de Custo");

    expect(screen.getByText("centro de custo · ano 2023")).toBeInTheDocument();
  });
});

describe("Financeiro — KPIs por ano", () => {
  it("soma vendas e serviços do ano e conta as transações", () => {
    baseFechada();
    renderizar();

    // 2025: 350.000 de venda + 50.000 de serviço, em 3 notas + 1 serviço.
    expect(kpi(2025)).toContain("R$ 400.000,00");
    expect(kpi(2025)).toContain("4 transações");
  });

  it("ano fora da janela da tela não entra em ano nenhum", () => {
    // A nota de 2021 existe na base e não pode vazar para 2022.
    baseFechada();
    renderizar();

    expect(kpi(2022)).toContain("Sem dados");
    expect(kpi(2022)).toContain("0 transações");
  });

  it("ano sem faturamento diz que não tem dado em vez de mostrar zero", () => {
    baseFechada();
    renderizar();

    expect(kpi(2023)).toContain("Sem dados");
  });

  it("o crescimento compara com o ano anterior da própria lista", () => {
    baseFechada();
    renderizar();

    // 320.000 contra 400.000 = −20%.
    expect(kpi(2026)).toContain("-20.0% vs 2025");
  });

  it("sem ano anterior com faturamento, o crescimento não é exibido", () => {
    baseFechada();
    renderizar();

    expect(kpi(2025)).not.toContain("vs 2024");
  });

  it("o filtro de tipo muda total e contagem", () => {
    baseFechada();
    renderizar();

    fireEvent.click(controle("Vendas"));
    expect(kpi(2025)).toContain("R$ 350.000,00");
    expect(kpi(2025)).toContain("3 transações");

    fireEvent.click(controle("Serviços"));
    expect(kpi(2025)).toContain("R$ 50.000,00");
    expect(kpi(2025)).toContain("1 transações");

    fireEvent.click(controle("Combinado"));
    expect(kpi(2025)).toContain("R$ 400.000,00");
  });
});

describe("Financeiro — anos ativos e os gráficos", () => {
  it("o comparativo mensal traz só os anos ligados", () => {
    baseFechada();
    renderizar();

    // Todos os cinco anos ligados por padrão.
    // O ano é chave numérica e por isso o `Object.entries` o traz antes do
    // `mes`, que é chave de texto — é a ordem que o dublê imprime.
    expect(pontos("Comparativo Mensal")[0]).toBe(
      "2022=0 2023=0 2024=0 2025=200000 2026=300000 mes=Jan",
    );

    fireEvent.click(screen.getByRole("button", { name: "2022" }));

    expect(pontos("Comparativo Mensal")[0]).toBe(
      "2023=0 2024=0 2025=200000 2026=300000 mes=Jan",
    );
  });

  it("não deixa desligar o último ano ligado", () => {
    // Sem o guarda a tela fica com gráfico vazio e sem como voltar.
    baseFechada();
    renderizar();
    for (const ano of ["2022", "2023", "2024", "2025"]) {
      fireEvent.click(screen.getByRole("button", { name: ano }));
    }
    expect(pontos("Comparativo Mensal")[0]).toBe("2026=300000 mes=Jan");

    fireEvent.click(screen.getByRole("button", { name: "2026" }));

    expect(pontos("Comparativo Mensal")[0]).toBe("2026=300000 mes=Jan");
  });

  it("clicar de novo num ano desligado o traz de volta", () => {
    baseFechada();
    renderizar();
    fireEvent.click(screen.getByRole("button", { name: "2022" }));

    fireEvent.click(screen.getByRole("button", { name: "2022" }));

    expect(pontos("Comparativo Mensal")[0]).toContain("2022=0");
  });

  it("o acumulado do ano soma mês a mês, sem zerar em fevereiro", () => {
    baseFechada();
    renderizar();

    const ytd = pontos("Acumulado no Ano (YTD)");
    expect(ytd[0]).toContain("2025=200000");
    // Jan 200.000 + Fev 200.000 = 400.000, e o valor se mantém até dezembro.
    expect(ytd[1]).toContain("2025=400000");
    expect(ytd[11]).toContain("2025=400000");
  });

  it("cada cartão de variação plota o par de anos que o título promete", () => {
    // Os quatro cartões recebem o mesmo array; o que os separa é a série.
    // Trocar um par aqui mostraria o crescimento errado com o título certo.
    baseFechada();
    renderizar();

    expect(texto(cartao("2023 vs 2022"))).toContain("série var20232022");
    expect(texto(cartao("2026 vs 2025"))).toContain("série var20262025");
  });

  it("a variação mensal é nula quando o ano base não teve faturamento", () => {
    baseFechada();
    renderizar();

    const variacao = pontos("2026 vs 2025");
    // Jan: 200.000 → 300.000 = +50%. Fev: 200.000 → 0 = −100%.
    expect(variacao[0]).toContain("var20262025=50");
    expect(variacao[1]).toContain("var20262025=-100");
    // Mar: base zerada — dividir por zero seria Infinity, então é nulo.
    expect(variacao[2]).toContain("var20262025=null");
  });
});

describe("Financeiro — tabela mensal comparativa", () => {
  it("cada mês traz os cinco anos e as quatro variações", () => {
    baseFechada();
    renderizar();

    expect(linha("Tabela Mensal Comparativa", "Jan")).toEqual([
      "Jan",
      "—",
      "—",
      "—",
      "R$ 200.000,00",
      "R$ 300.000,00",
      "—",
      "—",
      "—",
      "+50.0%",
    ]);
  });

  it("mês sem faturamento nenhum aparece com travessão, não com zero", () => {
    baseFechada();
    renderizar();

    expect(linha("Tabela Mensal Comparativa", "Abr")).toEqual([
      "Abr",
      "—",
      "—",
      "—",
      "—",
      "—",
      "—",
      "—",
      "—",
      "—",
    ]);
  });

  it("a linha de total usa os totais do ano, não a média das variações", () => {
    // A média das variações mensais de 2026 vs 2025 daria outro número; o que
    // vale é (320.000 − 400.000) ÷ 400.000.
    baseFechada();
    renderizar();

    expect(linha("Tabela Mensal Comparativa", "Total")).toEqual([
      "Total",
      "—",
      "—",
      "—",
      "R$ 400.000,00",
      "R$ 320.000,00",
      "—",
      "—",
      "—",
      "-20.0%",
    ]);
  });

  it("o filtro de tipo também muda a tabela", () => {
    baseFechada();
    renderizar();

    fireEvent.click(controle("Serviços"));

    expect(linha("Tabela Mensal Comparativa", "Jan")[4]).toBe("R$ 50.000,00");
    expect(linha("Tabela Mensal Comparativa", "Mar")[5]).toBe("R$ 20.000,00");
  });
});

describe("Financeiro — balancete", () => {
  beforeEach(() => {
    baseFechada();
    balanceteDoGold();
  });

  it("as entradas são as vendas e os serviços do ano escolhido", () => {
    renderizar();
    abrirAba("Balancete");

    // A primeira célula é o rótulo da linha; janeiro é a segunda.
    const vendas = linha("Balancete — 2026", "RECEITAS - VENDAS");
    expect(vendas[1]).toBe("R$ 300.000,00"); // Jan
    expect(total(vendas)).toBe("R$ 300.000,00"); // total do ano
    const servicos = linha("Balancete — 2026", "RECEITAS - SERVIÇO");
    expect(servicos[3]).toBe("R$ 20.000,00"); // Mar
  });

  it("as saídas são agrupadas pelo número que abre a categoria", () => {
    renderizar();
    abrirAba("Balancete");

    expect(
      total(linha("Balancete — 2026", "1 - CUSTOS E DESPESAS FIXAS - EQUIPE")),
    ).toBe("R$ 1.000,00");
    expect(total(linha("Balancete — 2026", "10 - OUTROS CUSTOS"))).toBe(
      "R$ 2.000,00",
    );
  });

  it("os grupos de saída são ordenados por número, não por texto", () => {
    // Ordenado como texto, "10" viria antes de "1".
    renderizar();
    abrirAba("Balancete");

    const rotulos = within(cartao("Balancete — 2026"))
      .getAllByRole("row")
      .map((l) => texto(l.firstElementChild))
      .filter((r) => /^\d+ - /.test(r));
    expect(rotulos).toEqual([
      "1 - CUSTOS E DESPESAS FIXAS - EQUIPE",
      "2 - CUSTOS E DESPESAS FIXAS - SEDE",
      "10 - OUTROS CUSTOS",
    ]);
  });

  // Era o defeito 2 da tela: conta cuja categoria não começa por número caía
  // num grupo `outros` filtrado da listagem, mas continuava somando no total
  // — o balancete fechava com um valor que nenhuma linha visível explicava.
  // Tirá-las do total não era opção: são saída de dinheiro de verdade, e
  // escondê-las tornaria o SALDO errado, que é o número que a diretoria lê.
  // Então a linha passou a existir, com rótulo que diz por que ela é exceção.
  it("conta sem categoria numérica vira linha, e o total fecha com as linhas", () => {
    renderizar();
    abrirAba("Balancete");

    const semCategoria = linha("Balancete — 2026", "SEM CATEGORIA");
    expect(semCategoria[2]).toBe("R$ 500,00"); // fevereiro
    expect(total(semCategoria)).toBe("R$ 500,00");

    // A soma das linhas visíveis agora bate com o total.
    const visiveis = [
      "1 - CUSTOS E DESPESAS FIXAS - EQUIPE",
      "2 - CUSTOS E DESPESAS FIXAS - SEDE",
      "10 - OUTROS CUSTOS",
      "SEM CATEGORIA",
    ].map((rotulo) => total(linha("Balancete — 2026", rotulo)));
    expect(visiveis).toEqual([
      "R$ 1.000,00",
      "R$ 20.000,00",
      "R$ 2.000,00",
      "R$ 500,00",
    ]);
    expect(total(linha("Balancete — 2026", "Total de saídas"))).toBe(
      "R$ 23.500,00",
    );
  });

  it("a linha sem categoria fica por último, depois dos grupos numerados", () => {
    // Ela não tem número, então não tem lugar na ordem do plano de contas —
    // e é a exceção, não uma categoria entre as outras.
    renderizar();
    abrirAba("Balancete");

    const rotulos = within(cartao("Balancete — 2026"))
      .getAllByRole("row")
      .map((l) => texto(l.firstElementChild))
      .filter((r) => /^\d+ - |^SEM CATEGORIA$/.test(r));

    expect(rotulos[rotulos.length - 1]).toBe("SEM CATEGORIA");
  });

  it("a tela mostra só o ano que a API devolveu", () => {
    // Qual conta entra em qual ano é regra do gold. A rota devolve o ano
    // pedido, e o que é de 2025 (9.999,00) não aparece em 2026.
    renderizar();
    abrirAba("Balancete");

    expect(kpiBalancete("Total Saídas")).toContain("R$ 23.500,00");
  });

  it("o saldo do período é entradas menos saídas, mês a mês e no ano", () => {
    renderizar();
    abrirAba("Balancete");

    const saldo = linha("Balancete — 2026", "Saldo do Período");
    expect(saldo[1]).toBe("R$ 297.000,00"); // Jan: 300.000 − 3.000
    expect(saldo[2]).toBe("-R$ 500,00"); // Fev: 0 − 500
    expect(total(saldo)).toBe("R$ 296.500,00"); // 320.000 − 23.500
  });

  it("mês sem entrada nem saída fica com travessão, não com saldo zero", () => {
    renderizar();
    abrirAba("Balancete");

    expect(linha("Balancete — 2026", "Saldo do Período")[4]).toBe("—"); // Abr
  });

  it("mês que fecha empatado mostra travessão, igual a mês sem movimento", () => {
    // Comportamento preservado: `formatBRL` devolve travessão para zero, então
    // março (20.000 de entrada e 20.000 de saída) fica visualmente idêntico a
    // abril, que não teve movimento nenhum. O guarda `temDados` do código só
    // muda a COR do travessão, não o texto — quem migrar a tela precisa saber
    // que a distinção que parece existir ali não chega ao texto.
    renderizar();
    abrirAba("Balancete");

    const saldo = linha("Balancete — 2026", "Saldo do Período");
    expect(saldo[3]).toBe("—"); // Mar: 20.000 − 20.000
    expect(saldo[4]).toBe("—"); // Abr: sem movimento
  });

  it("os KPIs do topo repetem os totais do ano", () => {
    renderizar();
    abrirAba("Balancete");

    expect(kpiBalancete("Total Entradas")).toContain("R$ 320.000,00");
    expect(kpiBalancete("Total Saídas")).toContain("R$ 23.500,00");
    expect(kpiBalancete("Saldo do Período")).toContain("R$ 296.500,00");
  });

  it("trocar o ano do balancete troca entradas e saídas", () => {
    renderizar();
    abrirAba("Balancete");

    fireEvent.click(screen.getByRole("button", { name: "2025" }));

    expect(screen.getByText("Balancete — 2025")).toBeInTheDocument();
    expect(kpiBalancete("Total Entradas")).toContain("R$ 400.000,00");
    expect(kpiBalancete("Total Saídas")).toContain("R$ 9.999,00");
  });

  it("o gráfico do balancete recebe entrada e saída de cada mês", () => {
    renderizar();
    abrirAba("Balancete");

    const dados = pontos("Entradas vs Saídas — 2026");
    expect(dados[0]).toBe("mes=Jan Entradas=300000 Saídas=3000");
    expect(dados[1]).toBe("mes=Fev Entradas=0 Saídas=500");
    expect(dados[2]).toBe("mes=Mar Entradas=20000 Saídas=20000");
  });

  it("o que foi lançado para vencer depois aparece à parte, com o valor da API", () => {
    // Out/2026: o financeiro lançou de uma vez parcelas do Itaú até 2030. Quem
    // põe cada parcela no mês do vencimento é o gold; a tela só avisa quanto
    // ficou para os anos seguintes.
    estadoBalancete.respostas[2026] = respostaDoBalancete(2026, {
      saidas: [{ grupo: "9", valores: doze([12, 1000]) }],
      parcelado_para_depois: 2000,
    });
    renderizar();
    abrirAba("Balancete");

    expect(kpiBalancete("Total Saídas")).toContain("R$ 1.000,00");
    expect(
      screen.getByText(/Parcelamentos entram no mês de cada vencimento/),
    ).toHaveTextContent("R$ 2.000,00");
  });

  it("sem parcela para depois, a frase não cita valor", () => {
    renderizar();
    abrirAba("Balancete");

    expect(
      screen.getByText(/Parcelamentos entram no mês de cada vencimento/),
    ).not.toHaveTextContent("R$");
  });
});

describe("Financeiro — balancete, o que o gold ajustou", () => {
  beforeEach(() => {
    baseFechada();
  });

  function comAjustes(ajustes: RespostaDoBalancete["ajustes"]) {
    estadoBalancete.respostas[2026] = respostaDoBalancete(2026, { ajustes });
    renderizar();
    abrirAba("Balancete");
  }

  it("diz o que o Financeiro mandou desconsiderar", () => {
    comAjustes([{ tipo: "desconsiderada", contas: 1, valor: 60_000 }]);

    expect(
      screen.getByText(
        "R$ 60.000,00 desconsiderados por decisão do Financeiro.",
      ),
    ).toBeInTheDocument();
  });

  it("diz o que foi reclassificado para outro grupo", () => {
    comAjustes([{ tipo: "outro_grupo", contas: 2, valor: 12_345.6 }]);

    expect(
      screen.getByText(
        "R$ 12.345,60 de contas reclassificadas para outro grupo pelo Financeiro (as guias da folha, também no mês da apuração).",
      ),
    ).toBeInTheDocument();
  });

  it("diz o que foi contado no mês da apuração", () => {
    comAjustes([{ tipo: "mes_da_apuracao", contas: 1, valor: 33_400 }]);

    expect(
      screen.getByText("R$ 33.400,00 de guias contadas no mês da apuração."),
    ).toBeInTheDocument();
  });

  it("ajuste zerado não aparece", () => {
    comAjustes([
      { tipo: "desconsiderada", contas: 0, valor: 0 },
      { tipo: "outro_grupo", contas: 0, valor: 0 },
      { tipo: "mes_da_apuracao", contas: 0, valor: 0 },
    ]);

    expect(screen.queryByText(/desconsiderados/)).not.toBeInTheDocument();
    expect(screen.queryByText(/reclassificadas/)).not.toBeInTheDocument();
    expect(screen.queryByText(/mês da apuração/)).not.toBeInTheDocument();
  });

  it("mostra quando o dbt atualizou", () => {
    estadoBalancete.respostas[2026] = respostaDoBalancete(2026, {
      dbt_em: "2026-12-16T15:30:00Z",
    });
    renderizar();
    abrirAba("Balancete");

    expect(screen.getByText(/Atualizado pelo dbt em/)).toBeInTheDocument();
  });

  it("a falha da rota vira um aviso vermelho, e não um balancete zerado", () => {
    estadoBalancete.erro = "Não foi possível carregar o balancete.";
    renderizar();
    abrirAba("Balancete");

    expect(
      screen.getByText("Não foi possível carregar o balancete."),
    ).toBeInTheDocument();
    expect(screen.queryByText(/^Balancete —/)).not.toBeInTheDocument();
  });
});

describe("Financeiro — o que a página entrega para a aba Meta", () => {
  it("passa o faturamento do ano anterior somando vendas e serviços", () => {
    baseFechada();
    renderizar();
    abrirAba("Meta");

    // Relógio em 2026 → ano anterior 2025 → 350.000 + 50.000.
    expect(screen.getByText(/^meta ·/).textContent).toContain(
      "ano 2025 · faturamento 400000",
    );
  });

  it("o filtro de tipo da Visão Geral não mexe no que a Meta recebe", () => {
    // A base do PL é o faturamento inteiro; se o filtro vazasse para cá, o
    // bônus da empresa mudaria conforme o botão que alguém deixou clicado.
    baseFechada();
    renderizar();
    fireEvent.click(controle("Vendas"));

    abrirAba("Meta");

    expect(screen.getByText(/^meta ·/).textContent).toContain(
      "faturamento 400000",
    );
  });

  it("sem faturamento no ano anterior, entrega zero", () => {
    estadoFaturamento.linhas = [
      mesDaApi(2026, 1, { produto: 300_000, quantidade_produto: 1 }),
    ];
    renderizar();
    abrirAba("Meta");

    expect(screen.getByText(/^meta ·/).textContent).toContain("faturamento 0");
  });
});

describe("Financeiro — Ver no extrato", () => {
  it("troca para Bancos com data, contraparte e banco do alerta", () => {
    alertasDoCaixa.lista = [
      {
        data: "2026-11-30",
        contraparte_nome: "Fornecedora Exemplo",
        banco: "Itaú",
      },
    ];
    renderizar();
    fireEvent.click(screen.getByRole("tab", { name: "Caixa" }));
    fireEvent.click(screen.getByText("ver alerta 0"));
    expect(
      screen.getByText(
        'bancos · filtro {"de":"2026-11-30","ate":"2026-11-30","busca":"Fornecedora Exemplo","banco":"Itaú"}',
      ),
    ).toBeInTheDocument();
  });

  it("voltar a Bancos pela barra de abas abre o extrato sem o filtro do alerta", () => {
    alertasDoCaixa.lista = [
      {
        data: "2026-11-30",
        contraparte_nome: "Fornecedora Exemplo",
        banco: null,
      },
    ];
    renderizar();
    fireEvent.click(screen.getByRole("tab", { name: "Caixa" }));
    fireEvent.click(screen.getByText("ver alerta 0"));
    fireEvent.click(screen.getByRole("tab", { name: "Caixa" }));
    fireEvent.click(screen.getByRole("tab", { name: "Bancos" }));
    expect(screen.getByText("bancos · filtro null")).toBeInTheDocument();
  });

  it("o filtro vai para a URL, e a URL sozinha abre o extrato filtrado", () => {
    alertasDoCaixa.lista = [
      {
        data: "2026-11-30",
        contraparte_nome: "Fornecedora Exemplo",
        banco: "Itaú",
      },
    ];
    renderizar("/financeiro?aba=caixa");
    fireEvent.click(screen.getByText("ver alerta 0"));

    const url = urlAtual();
    expect(url.startsWith("/financeiro?")).toBe(true);
    const parametros = new URLSearchParams(url.slice(url.indexOf("?")));
    expect(Object.fromEntries(parametros)).toEqual({
      aba: "bancos",
      de: "2026-11-30",
      ate: "2026-11-30",
      busca: "Fornecedora Exemplo",
      banco: "Itaú",
    });
  });

  it("abre o extrato filtrado direto de um link", () => {
    renderizar(
      "/financeiro?aba=bancos&de=2026-11-01&ate=2026-11-30&busca=Fornecedora",
    );

    expect(
      screen.getByText(
        'bancos · filtro {"de":"2026-11-01","ate":"2026-11-30","busca":"Fornecedora"}',
      ),
    ).toBeInTheDocument();
  });

  it("voltar do navegador depois do Ver no extrato devolve ao Caixa", () => {
    // Ao contrário da troca pela barra, ir do alerta ao extrato é navegação
    // de verdade: a pessoa espera que o "voltar" a leve de volta ao alerta.
    alertasDoCaixa.lista = [
      { data: "2026-11-30", contraparte_nome: null, banco: null },
    ];
    renderizar("/financeiro?aba=caixa", ["/inicio"]);
    fireEvent.click(screen.getByText("ver alerta 0"));
    expect(screen.getByText(/^bancos ·/)).toBeInTheDocument();

    fireEvent.click(screen.getByText("voltar do navegador"));

    expect(urlAtual()).toBe("/financeiro?aba=caixa");
    expect(screen.getByText("ver alerta 0")).toBeInTheDocument();
  });

  it("contraparte nula fica sem busca", () => {
    alertasDoCaixa.lista = [
      { data: "2026-11-30", contraparte_nome: null, banco: null },
    ];
    renderizar();
    fireEvent.click(screen.getByRole("tab", { name: "Caixa" }));
    fireEvent.click(screen.getByText("ver alerta 0"));
    expect(
      screen.getByText(
        'bancos · filtro {"de":"2026-11-30","ate":"2026-11-30"}',
      ),
    ).toBeInTheDocument();
  });
});
