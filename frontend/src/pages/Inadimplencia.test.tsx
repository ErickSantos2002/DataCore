import type { ReactNode } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import Inadimplencia from "./Inadimplencia";
import { textoDoTooltip } from "./inadimplencia/AbaIndicadores";
import { ToastProvider } from "../components/ToastProvider";
import { AuthContext } from "../context/AuthContext";
import { diaLocal } from "../lib/datas";
import type { DetalheDaEmpresa, EmpresaDaLista, FilaDoDia, Indicadores, ItemDaFila, PagosNoBanco, ResumoDeInadimplencia, TituloDaCobranca, TituloPagoNoBanco } from "../services/inadimplencia";
import { STATUS } from "./inadimplencia/inadimplencia";

const falso = vi.hoisted(() => ({ atual: null as null | ReturnType<typeof import("./inadimplencia/servidorFalso").criarServidorDeInadimplencia> }));

vi.mock("../services/inadimplencia", async () => {
  const { criarServidorDeInadimplencia } = await import("./inadimplencia/servidorFalso");
  falso.atual = criarServidorDeInadimplencia();
  return falso.atual.servico;
});

const planilha = vi.hoisted(() => ({ linhas: [] as unknown[] }));
vi.mock("../lib/planilha", () => ({
  baixarPlanilha: (abas: { linhas: unknown[] }[]) => { planilha.linhas = abas[0].linhas; },
}));

/** Dublê do recharts: em jsdom o gráfico mede 0x0 e não desenha; aqui cada ponto vira um item de lista. */
vi.mock("recharts", () => {
  const semDesenho = () => null;
  type Dado = Record<string, unknown>;
  type Props = { data?: Dado[]; children?: ReactNode };
  return {
    ResponsiveContainer: ({ children }: Props) => <div>{children}</div>,
    BarChart: ({ data = [], children }: Props) => (
      <div>
        <ul>{data.map((d, i) => <li key={i}>{Object.entries(d).map(([k, v]) => `${k}=${String(v)}`).join(" ")}</li>)}</ul>
        {children}
      </div>
    ),
    Bar: semDesenho, Cell: semDesenho, XAxis: semDesenho, YAxis: semDesenho,
    Tooltip: semDesenho, CartesianGrid: semDesenho, ReferenceLine: semDesenho,
  };
});

function Molde({ children }: { children: ReactNode }) {
  return (
    <AuthContext.Provider value={{ user: { id: 1, username: "ana", role: "financeiro" }, token: "t",
      loading: false, login: vi.fn(), entrarComToken: vi.fn(), logout: vi.fn(), error: null }}>
      <ToastProvider>{children}</ToastProvider>
    </AuthContext.Provider>
  );
}

const RESUMO: ResumoDeInadimplencia = {
  total_a_receber: 10000, total_vencido: 4000, em_atraso: 1000, inadimplente: 3000,
  inadimplencia_carteira: 0.3, recuperado: 0.8, titulos_vencidos: 12, titulos_inadimplentes: 8,
  empresas_inadimplentes: 3,
  faixas: [
    { faixa: "atraso", titulos: 4, empresas: 2, valor: 1000 },
    { faixa: "31_60", titulos: 3, empresas: 2, valor: 1500 },
    { faixa: "61_90", titulos: 1, empresas: 1, valor: 500 },
    { faixa: "90_mais", titulos: 4, empresas: 1, valor: 1000 },
  ],
  sem_contato: 2, promessas_7_dias: 1, promessas_quebradas: 0, em_negociacao: 0,
};

function empresa(campos: Partial<EmpresaDaLista> & { empresa: string; nome: string }): EmpresaDaLista {
  return { documento: "11.111.111/0001-11", grupo: "11111111", cnpjs_no_grupo: 1, titulos: 1, valor_devido: 100,
           valor_inadimplente: 100, valor_possivel_pagamento: 0, maior_atraso: 40, status: "sem_contato", proxima_data: null,
           ultimo_contato: null, ...campos };
}

const EMPRESAS = [
  empresa({ empresa: "11111111", nome: "Alfa Ltda", valor_devido: 2000, maior_atraso: 95, status: "promessa", proxima_data: "2026-10-15", ultimo_contato: "2026-10-01T10:00:00Z" }),
  empresa({ empresa: "22222222", nome: "Beta SA", documento: "22.222.222/0001-22", grupo: "22222222", cnpjs_no_grupo: 3, titulos: 5, valor_devido: 1500, maior_atraso: 45 }),
];

/** O último pedido de lista que o servidor falso recebeu (sem `.at`, a lib do projeto é anterior ao ES2022). */
function ultimoPedido() {
  const p = falso.atual!.estado.pedidos;
  return p[p.length - 1];
}

async function assentar() { await act(async () => { await Promise.resolve(); }); }

async function montar() {
  render(<Inadimplencia />, { wrapper: Molde });
  await assentar();
  await assentar();
}

beforeEach(() => {
  const e = falso.atual!.estado;
  Object.assign(e, { modo: "ok", resumo: RESUMO, empresas: EMPRESAS, pedidos: [], eventos: [], pagos: PAGOS_VAZIO, pagosFalham: false,
                     fila: FILA_VAZIA, filaFalha: false, pedidosFila: 0,
                     observacoes: [], erroDeGravacao: null, pedidosResumo: [], pedidosIndicadores: [],
                     anexosEnviados: [], anexosApagados: [], anexosBaixados: [], erroDeAnexo: null });
});

const PAGOS_VAZIO: PagosNoBanco = { titulos: [], quantidade: 0, valor: 0, conciliacao: { atualizada: true, rodada_em: null, bancos_parados: [] }, tiny_lido_em: null };

function pago(c: Partial<TituloPagoNoBanco> & { id: number }): TituloPagoNoBanco {
  return { cliente: "Gama Ltda", documento: "33.333.333/0001-33", numero: "008900/01",
           historico: "Ref. a NF nº 8900, Gama Ltda - Filial", nota: "NF 8900", vencimento: "2026-11-20", valor: 9800,
           pago_em: "2026-11-30", banco: "Itaú", criterio: null, contraparte: null, descricao: null,
           valor_movimento: null, fora_da_baixa_automatica: null, ...c };
}

const FILA_VAZIA: FilaDoDia = { dia: "2026-12-09", itens: [], total_candidatos: 0 };

function naFila(c: Partial<ItemDaFila> & { empresa: string; nome: string }): ItemDaFila {
  return { documento: "11.111.111/0001-11", grupo: "11111111", cnpjs_no_grupo: 1, motivo: "sem_contato", explicacao: "R$ 8.200 inadimplentes em 2 títulos",
           valor_vencido: 8200, valor_inadimplente: 8200, titulos: 2, maior_atraso: 60, status: "sem_contato",
           promessa_data: null, ultimo_contato: null, fone: "(11) 0000-0000", email: "financeiro@exemplo.com", ...c };
}

describe("Inadimplência — fila de cobrança do dia", () => {
  const FILA: FilaDoDia = { dia: "2026-12-09", total_candidatos: 148, itens: [
    naFila({ empresa: "11111111", nome: "Alfa Ltda", motivo: "promessa_quebrada",
             explicacao: "promessa para 05/12 venceu sem pagamento; R$ 2.000 vencidos em 1 título" }),
    naFila({ empresa: "22222222", nome: "Beta SA", documento: "22.222.222/0001-22", grupo: "22222222", cnpjs_no_grupo: 3, fone: null, email: null }),
  ] };

  it("é o primeiro bloco da aba: motivo, frase, contagem e contato clicável", async () => {
    falso.atual!.estado.fila = FILA;
    await montar();
    const fila = screen.getByRole("region", { name: "Cobrar hoje" });
    expect(fila.compareDocumentPosition(screen.getByText("Total vencido não pago")) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(fila).getByText("2 de 148")).toBeInTheDocument();
    expect(within(fila).getByText("Promessa quebrada")).toBeInTheDocument();
    expect(within(fila).getByText("Sem contato")).toBeInTheDocument();
    expect(within(fila).getByText(/promessa para 05\/12 venceu/)).toBeInTheDocument();
    expect(within(fila).getByRole("link", { name: "(11) 0000-0000" })).toHaveAttribute("href", "tel:1100000000");
    expect(within(fila).getByRole("link", { name: "financeiro@exemplo.com" })).toHaveAttribute("href", "mailto:financeiro@exemplo.com");
    expect(within(fila).getByText("22.222.222/0001-22")).toBeInTheDocument();
    // o grupo aparece como texto, sem link
    expect(within(fila).getByText("grupo: 3 CNPJs devendo")).toBeInTheDocument();
    expect(within(fila).queryByRole("button", { name: /grupo/ })).not.toBeInTheDocument();
  });

  it("registrar contato abre a empresa; gravar recarrega a fila", async () => {
    falso.atual!.estado.fila = FILA;
    falso.atual!.estado.detalhes = { "11111111": DETALHE };
    await montar();
    const antes = falso.atual!.estado.pedidosFila;
    fireEvent.click(screen.getByRole("button", { name: "Registrar contato com Alfa Ltda" }));
    await assentar(); await assentar();
    const modal = screen.getByRole("dialog");
    fireEvent.click(within(modal).getByRole("button", { name: "Registrar contato" }));
    fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
    fireEvent.change(within(modal).getByLabelText("Anotação"), { target: { value: "Pagam sexta" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar(); await assentar();
    expect(falso.atual!.estado.eventos[0].empresa).toBe("11111111");
    expect(falso.atual!.estado.pedidosFila).toBeGreaterThan(antes);
  });

  it("fila vazia diz que não há ninguém para cobrar hoje", async () => {
    await montar();
    expect(within(screen.getByRole("region", { name: "Cobrar hoje" })).getByText("Ninguém para cobrar hoje.")).toBeInTheDocument();
  });

  it("falha da fila avisa sem derrubar o resto da aba", async () => {
    falso.atual!.estado.filaFalha = true;
    await montar();
    expect(screen.getByText("Não foi possível carregar a fila de cobrança.")).toBeInTheDocument();
    expect(screen.getByText("Total vencido não pago")).toBeInTheDocument();
  });
});

describe("Inadimplência — pagos no banco", () => {
  // O corte de 90 dias olha o relógio: fixa o dia para o título de 30/11 não envelhecer com o calendário.
  beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(new Date(2026, 11, 9, 12, 0)); });
  afterEach(() => { vi.useRealTimers(); });

  it("a lista está sempre à mostra, sem card: cabeçalho com quantidade e valor, linhas com os dados", async () => {
    falso.atual!.estado.pagos = { ...PAGOS_VAZIO, titulos: [pago({ id: 7 })], quantidade: 1, valor: 9800 };
    await montar();
    expect(screen.queryByRole("button", { name: "Ver: Pago no banco, falta baixar no Tiny" })).toBeNull();
    const lista = screen.getByRole("region", { name: "Pago no banco, falta baixar no Tiny" });
    expect(lista).toHaveTextContent("1 título");
    expect(lista).toHaveTextContent("9.800,00");
    for (const texto of ["Gama Ltda", "008900/01", "20/11/2026", "30/11/2026", "Itaú"]) {
      expect(within(lista).getByText(texto)).toBeInTheDocument();
    }
    expect(within(lista).queryByText("Critério")).toBeNull();
  });

  it("a lista mostra CNPJ, nota e histórico", async () => {
    falso.atual!.estado.pagos = { ...PAGOS_VAZIO, titulos: [pago({ id: 7 })], quantidade: 1, valor: 9800 };
    await montar();
    const lista = screen.getByRole("region", { name: "Pago no banco, falta baixar no Tiny" });
    for (const texto of ["33.333.333/0001-33", "NF 8900", "Ref. a NF nº 8900, Gama Ltda - Filial"]) {
      expect(within(lista).getByText(texto)).toBeInTheDocument();
    }
  });

  it("diretoria vê critério e contraparte quando a API manda", async () => {
    falso.atual!.estado.pagos = { ...PAGOS_VAZIO, quantidade: 1, valor: 9800,
      titulos: [pago({ id: 7, criterio: "R1", contraparte: "GAMA LTDA", descricao: "TED RECEBIDA", valor_movimento: 9800 })] };
    await montar();
    const lista = screen.getByRole("region", { name: "Pago no banco, falta baixar no Tiny" });
    expect(within(lista).getByText("Critério")).toBeInTheDocument();
    expect(within(lista).getByText("R1")).toBeInTheDocument();
    expect(within(lista).getByText("GAMA LTDA")).toBeInTheDocument();
  });

  it("conciliação desatualizada avisa: texto curto para o financeiro, com data para a diretoria", async () => {
    falso.atual!.estado.pagos = { ...PAGOS_VAZIO, conciliacao: { atualizada: false, rodada_em: null, bancos_parados: [] } };
    await montar();
    expect(screen.getByText("Dados do banco desatualizados")).toBeInTheDocument();
    cleanup();
    falso.atual!.estado.pagos = { ...PAGOS_VAZIO, conciliacao: { atualizada: false, rodada_em: "2026-12-01T16:15:00Z", bancos_parados: [] } };
    await montar();
    expect(screen.getByText("Conciliação desatualizada desde 01/12")).toBeInTheDocument();
  });

  it("falha da rota avisa no lugar do card, sem derrubar o resto da aba", async () => {
    falso.atual!.estado.pagosFalham = true;
    await montar();
    expect(screen.getByText("Não foi possível carregar os pagos no banco.")).toBeInTheDocument();
    expect(screen.getByText("Inadimplente (mais de 30 dias)")).toBeInTheDocument();
  });

  it("conciliação em dia não avisa nada", async () => {
    await montar();
    expect(screen.queryByText(/desatualizad/)).toBeNull();
  });
});

describe("Inadimplência — aba Cobrança", () => {
  it("mostra os cards do resumo", async () => {
    await montar();
    expect(screen.getByText("Inadimplente (mais de 30 dias)")).toBeInTheDocument();
    expect(screen.getByText("30,0%")).toBeInTheDocument();
    expect(screen.getByText("80,0%")).toBeInTheDocument();
  });

  it("a lista mostra nome, CNPJ, status e próxima data, como a tabela de Contas", async () => {
    await montar();
    const linhas = within(screen.getByRole("table")).getAllByRole("row").slice(1);
    expect(linhas).toHaveLength(2);
    expect(within(linhas[0]).getByText("Alfa Ltda")).toBeInTheDocument();
    expect(within(linhas[0]).getByText("11.111.111/0001-11")).toBeInTheDocument();
    expect(within(linhas[0]).getByText("Promessa de pagamento")).toBeInTheDocument();
    expect(within(linhas[0]).getByText("15/10/2026")).toBeInTheDocument();
    expect(within(linhas[1]).getByText("22.222.222/0001-22")).toBeInTheDocument();
    expect(within(linhas[1]).getByText("nunca")).toBeInTheDocument();
  });

  it("clicar numa faixa filtra a lista por ela", async () => {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: /61–90 dias/ }));
    await assentar();
    expect(ultimoPedido()?.faixa).toBe("61_90");
  });

  it("buscar volta para a página 1 e manda a busca", async () => {
    await montar();
    fireEvent.change(screen.getByLabelText("Pesquisar empresas"), { target: { value: "beta" } });
    await assentar();
    const ultimo = ultimoPedido();
    expect(ultimo.busca).toBe("beta");
    expect(ultimo.offset).toBe(0);
  });

  it("ordenar pelo cabeçalho pede a ordenação ao servidor", async () => {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: /Maior atraso/ }));
    await assentar();
    expect(ultimoPedido()?.ordenar_por).toBe("maior_atraso");
  });

  it("exportar leva todas as empresas do filtro", async () => {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: /Exportar/ }));
    await assentar();
    expect(planilha.linhas).toHaveLength(2);
  });

  it("digitar na busca mantém a lista anterior na tela enquanto carrega", async () => {
    await montar();
    expect(screen.getByRole("button", { name: "Alfa Ltda" })).toBeInTheDocument();
    falso.atual!.estado.modo = "pendente";
    fireEvent.change(screen.getByLabelText("Pesquisar empresas"), { target: { value: "be" } });
    await assentar();
    expect(screen.getByRole("button", { name: "Alfa Ltda" })).toBeInTheDocument();
    expect(screen.queryByText("Nenhuma empresa encontrada.")).toBeNull();
  });

  it("card de status clicável mostra o anel de foco do teclado", async () => {
    await montar();
    for (const rotulo of ["Sem contato", "Promessas nos próximos 7 dias", "Promessas quebradas", "Em negociação"]) {
      expect(screen.getByRole("button", { name: `Filtrar: ${rotulo}` }).className).toContain("focus-visible:ring-2");
    }
  });

  it("card de status liga também as empresas só em atraso", async () => {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: "Filtrar: Sem contato" }));
    await assentar();
    expect(ultimoPedido()).toMatchObject({ status: ["sem_contato"], incluir_atraso: true });
  });

  it("card de promessas filtra promessa e ordena pela data prometida, a mais próxima primeiro", async () => {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: "Filtrar: Promessas nos próximos 7 dias" }));
    await assentar();
    expect(ultimoPedido()).toMatchObject({
      status: ["promessa"], incluir_atraso: true, ordenar_por: "proxima_data", direcao: "asc",
    });
  });

  it("o filtro de Status não oferece Pago (a lista só tem ciclos abertos)", async () => {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: /^Status/, expanded: false }));
    const grupo = screen.getByRole("group", { name: "Status" });
    expect(within(grupo).getByRole("checkbox", { name: "Promessa de pagamento" })).toBeInTheDocument();
    expect(within(grupo).queryByRole("checkbox", { name: "Pago" })).toBeNull();
  });

  it("falha de carregamento avisa em bloco", async () => {
    falso.atual!.estado.modo = "falha";
    await montar();
    expect(screen.getByRole("alert")).toHaveTextContent("Não foi possível carregar");
  });
});

function ultimoPedidoDoResumo() {
  const p = falso.atual!.estado.pedidosResumo;
  return p[p.length - 1];
}

function escolher(rotulo: string, valor: string) {
  fireEvent.change(screen.getByLabelText(rotulo), { target: { value: valor } });
}

describe("Inadimplência — filtros da aba Cobrança", () => {
  it("a barra tem os filtros de data e de contato, com os padrões da spec", async () => {
    await montar();
    expect(screen.getByLabelText("Filtrar data por")).toHaveValue("vencimento");
    const opcoes = within(screen.getByLabelText("Filtrar data por")).getAllByRole("option").map((o) => o.textContent);
    expect(opcoes).toEqual(["Vencimento", "Emissão", "Promessa", "Último contato"]);
    expect(screen.getByLabelText("Período Rápido")).toHaveValue("todos");
    expect(screen.getByLabelText("Faixa de atraso")).toHaveValue("");
    expect(screen.getByLabelText("Sem contato há mais de")).toHaveValue("");
    expect(ultimoPedido().data_tipo).toBeUndefined();
    expect(ultimoPedido().data_inicio).toBeUndefined();
  });

  it("tipo de data e datas vão para a lista e para o resumo; mexer na data vira Personalizado", async () => {
    await montar();
    escolher("Filtrar data por", "emissao");
    escolher("Data Início", "2026-09-01");
    escolher("Data Fim", "2026-09-30");
    await assentar();
    expect(screen.getByLabelText("Período Rápido")).toHaveValue("custom");
    const esperado = { data_tipo: "emissao", data_inicio: "2026-09-01", data_fim: "2026-09-30" };
    expect(ultimoPedido()).toMatchObject(esperado);
    expect(ultimoPedidoDoResumo()).toMatchObject(esperado);
  });

  it("sem data nenhuma o tipo de data não vai (nada a recortar)", async () => {
    await montar();
    escolher("Filtrar data por", "promessa");
    await assentar();
    expect(ultimoPedido().data_tipo).toBeUndefined();
  });

  it("Próximos 7 dias vai de hoje até hoje + 7", async () => {
    await montar();
    escolher("Período Rápido", "proximos7");
    await assentar();
    const hoje = new Date();
    const mais7 = new Date(hoje.getFullYear(), hoje.getMonth(), hoje.getDate() + 7);
    expect(screen.getByLabelText("Data Início")).toHaveValue(diaLocal(hoje));
    expect(ultimoPedido()).toMatchObject({ data_tipo: "vencimento", data_inicio: diaLocal(hoje), data_fim: diaLocal(mais7) });
  });

  it("sem contato há mais de manda 7, 15, 30 ou nunca", async () => {
    await montar();
    const opcoes = within(screen.getByLabelText("Sem contato há mais de")).getAllByRole("option").map((o) => o.textContent);
    expect(opcoes).toEqual(["Qualquer", "7 dias", "15 dias", "30 dias", "Nunca contatado"]);
    for (const v of ["7", "15", "30", "nunca"]) {
      escolher("Sem contato há mais de", v);
      await assentar();
      expect(ultimoPedido().sem_contato).toBe(v);
      expect(ultimoPedidoDoResumo().sem_contato).toBe(v);
    }
    escolher("Sem contato há mais de", "");
    await assentar();
    expect(ultimoPedido().sem_contato).toBeUndefined();
  });

  it("o select de faixa e a barra colorida são o mesmo estado", async () => {
    await montar();
    escolher("Faixa de atraso", "61_90");
    await assentar();
    expect(ultimoPedido().faixa).toBe("61_90");
    expect(ultimoPedidoDoResumo().faixa).toBe("61_90");
    expect(screen.getByRole("button", { name: /61–90 dias/ })).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: /Mais de 90 dias/ }));
    await assentar();
    expect(screen.getByLabelText("Faixa de atraso")).toHaveValue("90_mais");
    fireEvent.click(screen.getByRole("button", { name: /Mais de 90 dias/ }));
    await assentar();
    expect(screen.getByLabelText("Faixa de atraso")).toHaveValue("");
    expect(ultimoPedido().faixa).toBeUndefined();
  });

  it("o resumo recebe status e faixa mas não a busca", async () => {
    await montar();
    fireEvent.change(screen.getByLabelText("Pesquisar empresas"), { target: { value: "beta" } });
    await assentar();
    expect(ultimoPedidoDoResumo()).not.toHaveProperty("busca");
    fireEvent.click(screen.getByRole("button", { name: "Filtrar: Promessas quebradas" }));
    await assentar();
    expect(ultimoPedidoDoResumo()).toMatchObject({ status: ["quebrada"] });
    expect(ultimoPedidoDoResumo()).not.toHaveProperty("incluir_atraso");
  });

  it("mudar qualquer filtro volta para a página 1", async () => {
    falso.atual!.estado.empresas = Array.from({ length: 40 }, (_, i) =>
      empresa({ empresa: String(10000000 + i), nome: `Empresa ${i}` }));
    await montar();
    const controles: [string, string][] = [
      // Datas que nunca são início nem fim de mês: o "mês atual" escolhido logo antes
      // não pode coincidir com elas, senão o campo não muda e o teste depende do dia.
      ["Filtrar data por", "emissao"], ["Período Rápido", "mesAtual"], ["Data Início", "2026-01-02"],
      ["Data Fim", "2026-06-15"], ["Faixa de atraso", "31_60"], ["Sem contato há mais de", "15"],
    ];
    for (const [rotulo, valor] of controles) {
      fireEvent.click(screen.getByRole("button", { name: "Próxima página" }));
      await assentar();
      expect(ultimoPedido().offset).toBeGreaterThan(0);
      escolher(rotulo, valor);
      await assentar();
      expect(ultimoPedido().offset, rotulo).toBe(0);
    }
  });

  it("a nota do Recuperado aparece só com filtro de data ativo", async () => {
    await montar();
    expect(screen.queryByText(/histórico todo, não segue o filtro/)).toBeNull();
    escolher("Data Início", "2026-09-01");
    await assentar();
    expect(screen.getByText(/histórico todo, não segue o filtro/)).toBeInTheDocument();
  });

  it("trocar filtro não troca a tela por um spinner (a barra de filtros fica)", async () => {
    await montar();
    falso.atual!.estado.modo = "pendente";
    escolher("Sem contato há mais de", "7");
    await assentar();
    expect(screen.getByLabelText("Sem contato há mais de")).toHaveValue("7");
    expect(screen.getByText("30,0%")).toBeInTheDocument();
  });

  it("exportar usa os mesmos filtros, sem a paginação", async () => {
    await montar();
    escolher("Sem contato há mais de", "nunca");
    escolher("Data Início", "2026-09-01");
    await assentar();
    fireEvent.click(screen.getByRole("button", { name: /Exportar/ }));
    await assentar();
    expect(ultimoPedido()).toMatchObject({ sem_contato: "nunca", data_inicio: "2026-09-01", limite: 1000, offset: 0 });
  });
});

const DETALHE: DetalheDaEmpresa = {
  empresa: "11111111", nome: "Alfa Ltda", documento: "11.111.111/0001-11",
  grupo: "11111111", cnpjs_no_grupo: 2, observacao_do_grupo: false, valor_devido: 2000,
  valor_inadimplente: 1500, maior_atraso: 95, telefone: "(11) 0000-0000", email: "fin@alfa.exemplo",
  observacao: "Só boleto por e-mail", observacao_por: "ana", observacao_em: "2026-10-01T10:00:00Z",
  ciclo: { id: 1, status: "promessa", promessa_data: "2026-10-15", promessa_valor: 1000,
           promessa_condicoes: "Metade agora", aberto_em: "2026-09-01T00:00:00Z", aberto_por: "sistema",
           encerrado_em: null, ultimo_contato_em: "2026-10-01T10:00:00Z", do_grupo: false },
  ciclos_anteriores: [],
  eventos: [
    { id: 2, ciclo_id: 1, ocorrido_em: "2026-10-01T10:00:00Z", registrado_em: "2026-10-01T10:05:00Z",
      registrado_por: "ana", tipo: "contato", canal: "telefone", filial_cnpj: "11111111000111", do_grupo: false,
      status_anterior: "sem_contato", status_novo: "promessa", promessa_data: "2026-10-15",
      promessa_valor: 1000, promessa_condicoes: "Metade agora", anotacao: "Falei com a Joana",
      valor_inadimplente: 1500, anexos: [] },
    { id: 1, ciclo_id: 1, ocorrido_em: "2026-09-01T00:00:00Z", registrado_em: "2026-09-01T00:00:00Z",
      registrado_por: "sistema", tipo: "sistema", canal: null, filial_cnpj: null, do_grupo: false, status_anterior: null,
      status_novo: "sem_contato", promessa_data: null, promessa_valor: null, promessa_condicoes: null,
      anotacao: "Cobrança aberta: título com 31 dias de atraso.", valor_inadimplente: 1500,
      anexos: [] },
  ],
};

function titulo(c: Partial<TituloDaCobranca> & { id: number }): TituloDaCobranca {
  return { id_tiny: c.id, emissao: "2026-06-01", vencimento: "2026-07-01", situacao: "aberto",
           categoria: "Serviços", cliente_nome: "Alfa Ltda - A", cliente_cpf_cnpj: "11.111.111/0001-11",
           cliente_cidade: null, cliente_uf: null, nro_documento: null, historico: null, liquidacao: null,
           valor: 1500, saldo: 1500, quitada: false, vencida: true, forma_pagamento: null,
           portador: null, ocorrencia: null, ...c };
}

describe("Inadimplência — modal da empresa", () => {
  beforeEach(() => {
    falso.atual!.estado.detalhes = { "11111111": DETALHE };
    falso.atual!.estado.titulos = { "11111111": [
      titulo({ id: 1 }),
      titulo({ id: 2, cliente_nome: "Alfa Ltda - B", cliente_cpf_cnpj: "11.111.111/0002-22", saldo: 500, valor: 500 }),
      titulo({ id: 3, vencimento: "2099-01-01", vencida: false }),
    ] };
  });

  async function abrir() {
    await montar();
    fireEvent.click(screen.getByRole("button", { name: "Alfa Ltda" }));
    await assentar(); await assentar();
    return screen.getByRole("dialog");
  }

  it("abre com cabeçalho, contato do Tiny e observação", async () => {
    const modal = await abrir();
    expect(within(modal).getAllByText("11.111.111/0001-11").length).toBeGreaterThan(0);
    expect(within(modal).getByText("(11) 0000-0000")).toBeInTheDocument();
    expect(within(modal).getByText("Só boleto por e-mail")).toBeInTheDocument();
  });

  it("abre no modal largo (size full) para a tabela de títulos caber", async () => {
    const modal = await abrir();
    expect(modal.className).toContain("max-w-7xl");
  });

  it("títulos numa lista só, sem grupo por filial", async () => {
    const modal = await abrir();
    const grupos = within(modal).getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(grupos[0]).toMatch(/^Em atraso/);
    expect(grupos[grupos.length - 1]).toMatch(/A vencer/);
    expect(grupos.some((g) => /Alfa Ltda - [AB]/.test(g ?? ""))).toBe(false);
    expect(within(modal).getAllByRole("table")).toHaveLength(2);
    expect(within(modal).getAllByText(/Vencida/).length).toBeGreaterThan(0);
  });

  it("cabeçalho do modal mostra o grupo", async () => {
    const modal = await abrir();
    expect(within(modal).getByText("grupo: 2 CNPJs devendo")).toBeInTheDocument();
  });

  it("evento do grupo marcado", async () => {
    falso.atual!.estado.detalhes = { "11111111": { ...DETALHE,
      eventos: [{ ...DETALHE.eventos[0], id: 9, anotacao: "Cobrança antiga", do_grupo: true }, ...DETALHE.eventos] } };
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("tab", { name: "Cobrança" }));
    const antigo = within(modal).getByText("Cobrança antiga").closest("li")!;
    expect(antigo).toHaveTextContent("do grupo, antes da mudança para CNPJ");
    expect(antigo).toHaveTextContent("filial 11111111000111");
    const atual = within(modal).getByText("Falei com a Joana").closest("li")!;
    expect(atual).not.toHaveTextContent("do grupo");
  });

  it("ciclo antigo da raiz, ainda sem encerrar, sai como do grupo e nunca como o atual", async () => {
    falso.atual!.estado.detalhes = { "11111111": { ...DETALHE,
      ciclos_anteriores: [{ ...DETALHE.ciclo!, id: 7, status: "migrado", encerrado_em: null, do_grupo: true }],
      eventos: [{ ...DETALHE.eventos[0], id: 9, ciclo_id: 7, anotacao: "Do ciclo da raiz", do_grupo: true }, ...DETALHE.eventos] } };
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("tab", { name: "Cobrança" }));
    const resumo = within(modal).getByText(/Migrado para CNPJ/, { selector: "summary" });
    expect(resumo).toHaveTextContent("do grupo");
    expect(resumo).not.toHaveTextContent("—");
    expect(within(modal).getByText("Falei com a Joana")).toBeInTheDocument();
  });

  it("status migrado tem rótulo", () => {
    expect(STATUS.migrado.rotulo).toBe("Migrado para CNPJ");
  });

  it("observação do grupo marcada", async () => {
    falso.atual!.estado.detalhes = { "11111111": { ...DETALHE, observacao_do_grupo: true } };
    const modal = await abrir();
    expect(within(modal).getByText(/observação do grupo/i)).toBeInTheDocument();
    expect(within(modal).getByText("Só boleto por e-mail")).toBeInTheDocument();
  });

  it("editar a observação do grupo avisa e abre com o texto do grupo; salvar manda o texto novo", async () => {
    falso.atual!.estado.detalhes = { "11111111": { ...DETALHE, observacao_do_grupo: true } };
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Editar observação" }));
    expect(within(modal).getByText(/Esta observação é do grupo\. Ao salvar, este CNPJ passa a ter a própria/)).toBeInTheDocument();
    const campo = within(modal).getByLabelText("Observação");
    expect(campo).toHaveValue("Só boleto por e-mail");
    fireEvent.change(campo, { target: { value: "Só deste CNPJ" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Salvar observação" }));
    await assentar();
    expect(falso.atual!.estado.observacoes).toEqual([{ empresa: "11111111", texto: "Só deste CNPJ" }]);
    expect(within(modal).getByText("Só deste CNPJ")).toBeInTheDocument();
    expect(within(modal).queryByText(/Observação do grupo/)).toBeNull();
  });

  it("apagar a observação própria volta à do grupo, sem erro, e reabrir o editor traz o texto atual", async () => {
    falso.atual!.estado.detalhes = { "11111111": { ...DETALHE, observacao: "Própria" } };
    falso.atual!.estado.observacaoDoGrupoAoLimpar = "Texto do grupo";
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Editar observação" }));
    fireEvent.change(within(modal).getByLabelText("Observação"), { target: { value: "" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Salvar observação" }));
    await assentar();
    expect(falso.atual!.estado.observacoes).toEqual([{ empresa: "11111111", texto: "" }]);
    expect(within(modal).getByText("Texto do grupo")).toBeInTheDocument();
    expect(within(modal).getByText(/Observação do grupo/)).toBeInTheDocument();
    expect(within(modal).queryByText("Não foi possível gravar. Tente de novo.")).toBeNull();
    fireEvent.click(within(modal).getByRole("button", { name: "Editar observação" }));
    expect(within(modal).getByLabelText("Observação")).toHaveValue("Texto do grupo");
  });

  it("anexo de evento do grupo aparece na linha do tempo", async () => {
    const anexo = { id: 7, nome_original: "foto.png", tipo: "image/png" as const, tamanho: 10, enviado_por: "ana", enviado_em: "2026-10-01T10:00:00Z" };
    falso.atual!.estado.detalhes = { "11111111": { ...DETALHE,
      eventos: [{ ...DETALHE.eventos[0], anotacao: "Do grupo", do_grupo: true, anexos: [anexo] }, DETALHE.eventos[1]] } };
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("tab", { name: "Cobrança" }));
    await assentar(); await assentar();
    expect(within(modal).getByRole("img", { name: "foto.png" })).toBeInTheDocument();
  });

  it("formulário de contato sem o campo Filial", async () => {
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Registrar contato" }));
    expect(within(modal).queryByLabelText("Filial")).toBeNull();
    fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    const [{ dados }] = falso.atual!.estado.eventos;
    expect(dados).not.toHaveProperty("filial_cnpj");
  });

  it("título pago no banco sai do subtotal e vai riscado para o grupo próprio", async () => {
    falso.atual!.estado.titulos = { "11111111": [
      titulo({ id: 1 }),
      titulo({ id: 4, valor: 700, saldo: 700, pago_no_banco_em: "2026-11-30" }),
    ] };
    const modal = await abrir();
    const grupos = within(modal).getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(grupos).toEqual(["Em atraso", "Pago no banco, falta baixar no Tiny"]);
    expect(within(modal).getAllByText("R$ 1.500,00").length).toBeGreaterThan(0);
    const linha = within(modal).getByText("pago no banco em 30/11").closest("tr")!;
    expect(linha.className).toContain("line-through");
  });

  it("casamento provável aparece como aviso no título, que segue cobrado", async () => {
    falso.atual!.estado.titulos = { "11111111": [titulo({ id: 1, possivel_pagamento_em: "2026-12-02" })] };
    const modal = await abrir();
    expect(within(modal).getByText("possível pagamento (banco) em 02/12")).toBeInTheDocument();
    const grupos = within(modal).getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(grupos).toEqual(["Em atraso"]);
  });

  it("aba Cobrança mostra a linha do tempo, do mais novo ao mais velho", async () => {
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("tab", { name: "Cobrança" }));
    const itens = within(modal).getAllByRole("listitem");
    expect(itens[0]).toHaveTextContent("Falei com a Joana");
    expect(itens[0]).toHaveTextContent("ana");
    expect(itens[1]).toHaveTextContent("Sistema");
  });

  it("editar a observação grava e mostra a nova", async () => {
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Editar observação" }));
    fireEvent.change(within(modal).getByLabelText("Observação"), { target: { value: "Pagam dia 10" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Salvar observação" }));
    await assentar();
    expect(falso.atual!.estado.observacoes).toEqual([{ empresa: "11111111", texto: "Pagam dia 10" }]);
    expect(within(modal).getByText("Pagam dia 10")).toBeInTheDocument();
  });

  it("o que foi digitado no contato sobrevive à troca de aba", async () => {
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Registrar contato" }));
    fireEvent.change(within(modal).getByLabelText("Anotação"), { target: { value: "Ligar amanhã" } });
    fireEvent.click(within(modal).getByRole("tab", { name: "Títulos" }));
    fireEvent.click(within(modal).getByRole("tab", { name: "Cobrança" }));
    expect(within(modal).getByLabelText("Anotação")).toHaveValue("Ligar amanhã");
  });

  it("o campo Condições limita a 1000 caracteres", async () => {
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Registrar contato" }));
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "promessa" } });
    expect(within(modal).getByLabelText("Condições")).toHaveAttribute("maxlength", "1000");
  });

  async function formulario() {
    const modal = await abrir();
    fireEvent.click(within(modal).getByRole("button", { name: "Registrar contato" }));
    return modal;
  }

  it("registra contato com promessa", async () => {
    const modal = await formulario();
    fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "promessa" } });
    fireEvent.change(within(modal).getByLabelText("Data prometida"), { target: { value: "2099-01-10" } });
    fireEvent.change(within(modal).getByLabelText("Valor prometido"), { target: { value: "1.500,50" } });
    fireEvent.change(within(modal).getByLabelText("Anotação"), { target: { value: "Falei com a Joana" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    const [{ empresa, dados }] = falso.atual!.estado.eventos;
    expect(empresa).toBe("11111111");
    expect(dados).toMatchObject({ canal: "telefone", status_novo: "promessa", anotacao: "Falei com a Joana",
                                  promessa: { data: "2099-01-10", valor: 1500.5 } });
  });

  it("os campos da promessa só aparecem com o status Promessa", async () => {
    const modal = await formulario();
    expect(within(modal).queryByLabelText("Data prometida")).toBeNull();
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "promessa" } });
    expect(within(modal).getByLabelText("Data prometida")).toBeInTheDocument();
  });

  it("trocar de Promessa para outro status não manda a promessa", async () => {
    const modal = await formulario();
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "promessa" } });
    fireEvent.change(within(modal).getByLabelText("Data prometida"), { target: { value: "2099-01-10" } });
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "negociacao" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    const [{ dados }] = falso.atual!.estado.eventos;
    expect(dados.status_novo).toBe("negociacao");
    expect(dados.promessa).toBeNull();
  });

  it("os status do sistema não são oferecidos", async () => {
    const modal = await formulario();
    const opcoes = within(within(modal).getByLabelText("Novo status")).getAllByRole("option").map((o) => o.textContent);
    expect(opcoes).not.toContain("Pago");
    expect(opcoes).not.toContain("Promessa quebrada");
    expect(opcoes).not.toContain("Sem contato");
  });

  it("sem canal nem status, não grava e avisa", async () => {
    const modal = await formulario();
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    expect(falso.atual!.estado.eventos).toHaveLength(0);
    expect(within(modal).getByText("Escolha o canal do contato ou um novo status.")).toBeInTheDocument();
  });

  it("erro do backend aparece no modal e o que foi digitado fica", async () => {
    falso.atual!.estado.erroDeGravacao = "A data prometida já passou.";
    const modal = await formulario();
    fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "email" } });
    fireEvent.change(within(modal).getByLabelText("Anotação"), { target: { value: "Texto longo" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    expect(within(modal).getByRole("alert")).toHaveTextContent("A data prometida já passou.");
    expect(within(modal).getByLabelText("Anotação")).toHaveValue("Texto longo");
  });

  it.each(["abc", "0"])("valor prometido inválido (%s) avisa e não grava", async (texto) => {
    const modal = await formulario();
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "promessa" } });
    fireEvent.change(within(modal).getByLabelText("Data prometida"), { target: { value: "2099-01-10" } });
    fireEvent.change(within(modal).getByLabelText("Valor prometido"), { target: { value: texto } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    expect(falso.atual!.estado.eventos).toHaveLength(0);
    expect(within(modal).getByText("Valor prometido inválido.")).toBeInTheDocument();
  });

  it("valor prometido vazio segue com valor nulo", async () => {
    const modal = await formulario();
    fireEvent.change(within(modal).getByLabelText("Novo status"), { target: { value: "promessa" } });
    fireEvent.change(within(modal).getByLabelText("Data prometida"), { target: { value: "2099-01-10" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    expect(falso.atual!.estado.eventos[0].dados.promessa).toMatchObject({ data: "2099-01-10", valor: null });
  });

  it("ocorrido_em vai com fuso e representa o instante digitado", async () => {
    const modal = await formulario();
    fireEvent.change(within(modal).getByLabelText("Quando"), { target: { value: "2026-10-09T14:30" } });
    fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
    fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
    await assentar();
    const enviado = falso.atual!.estado.eventos[0].dados.ocorrido_em;
    expect(enviado).toMatch(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}[+-]\d{2}:\d{2}$/);
    expect(new Date(enviado).getTime()).toBe(new Date(2026, 9, 9, 14, 30).getTime());
  });

  describe("anexos", () => {
    const png = () => new File(["png"], "print.png", { type: "image/png" });
    const pdf = () => new File(["pdf"], "boleto.pdf", { type: "application/pdf" });
    const criados: string[] = [];
    const revogados: string[] = [];

    beforeEach(() => {
      criados.length = 0;
      revogados.length = 0;
      // jsdom não tem URL.createObjectURL
      vi.stubGlobal("URL", Object.assign(URL, {
        createObjectURL: vi.fn(() => { const u = `blob:falso/${criados.length + 1}`; criados.push(u); return u; }),
        revokeObjectURL: vi.fn((u: string) => { revogados.push(u); }),
      }));
    });
    afterEach(() => { vi.unstubAllGlobals(); vi.restoreAllMocks(); });

    function anexo(id: number, nome: string, tipo: "image/png" | "application/pdf") {
      return { id, nome_original: nome, tipo, tamanho: 10, enviado_por: "ana", enviado_em: "2026-10-01T10:06:00Z" };
    }

    function comAnexos(anexos: ReturnType<typeof anexo>[]): DetalheDaEmpresa {
      return { ...DETALHE, eventos: [{ ...DETALHE.eventos[0], anexos }, DETALHE.eventos[1]] };
    }

    async function abrirCobranca() {
      const modal = await abrir();
      fireEvent.click(within(modal).getByRole("tab", { name: "Cobrança" }));
      await assentar(); await assentar();
      return modal;
    }

    it("escolher arquivo mostra a miniatura e envia depois do evento, com o id dele", async () => {
      const modal = await formulario();
      fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
      const arquivo = png();
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: [arquivo] } });
      expect(within(modal).getByRole("img", { name: "print.png" })).toHaveAttribute("src", "blob:falso/1");
      fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
      await assentar(); await assentar(); await assentar();
      expect(falso.atual!.estado.eventos).toHaveLength(1);
      expect(falso.atual!.estado.anexosEnviados).toEqual([{ eventoId: 99, arquivos: [arquivo] }]);
    });

    it("sem anexo, não chama o envio de anexos", async () => {
      const modal = await formulario();
      fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
      fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
      await assentar(); await assentar();
      expect(falso.atual!.estado.anexosEnviados).toEqual([]);
    });

    it("colar um print (Ctrl+V) no formulário entra na lista", async () => {
      const modal = await formulario();
      fireEvent.paste(within(modal).getByLabelText("Anotação"), { clipboardData: { files: [png()] } });
      expect(within(modal).getByRole("img", { name: "print.png" })).toBeInTheDocument();
    });

    it("arrastar e soltar entra na lista; PDF aparece com ícone e nome", async () => {
      const modal = await formulario();
      fireEvent.drop(within(modal).getByTestId("area-de-anexos"), { dataTransfer: { files: [pdf()] } });
      expect(within(modal).getByText("boleto.pdf")).toBeInTheDocument();
      expect(within(modal).queryByRole("img", { name: "boleto.pdf" })).toBeNull();
    });

    it("recusa no cliente tipo não aceito e arquivo acima de 10 MB, com mensagem", async () => {
      const modal = await formulario();
      const grande = new File(["x"], "grande.png", { type: "image/png" });
      Object.defineProperty(grande, "size", { value: 10 * 1024 * 1024 + 1 });
      fireEvent.change(within(modal).getByLabelText("Anexos"), {
        target: { files: [new File(["t"], "texto.txt", { type: "text/plain" }), grande] } });
      expect(within(modal).getByText(/texto\.txt não é JPG, PNG, WebP nem PDF\./)).toBeInTheDocument();
      expect(within(modal).getByText(/grande\.png passa de 10 MB\./)).toBeInTheDocument();
      expect(within(modal).queryAllByRole("img")).toHaveLength(0);
    });

    it("no máximo 5 por contato", async () => {
      const modal = await formulario();
      const seis = Array.from({ length: 6 }, (_, i) => new File(["p"], `p${i}.png`, { type: "image/png" }));
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: seis } });
      expect(within(modal).getAllByRole("img")).toHaveLength(5);
      expect(within(modal).getByText(/No máximo 5 anexos por contato\./)).toBeInTheDocument();
    });

    it("tirar da lista antes de salvar", async () => {
      const modal = await formulario();
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: [png()] } });
      fireEvent.click(within(modal).getByRole("button", { name: "Tirar print.png" }));
      expect(within(modal).queryByRole("img", { name: "print.png" })).toBeNull();
    });

    it("anexo que falha depois do contato salvo avisa em Alert e o contato fica", async () => {
      falso.atual!.estado.erroDeAnexo = "Este contato já tem 5 anexo(s); o limite é 5 por contato.";
      const modal = await formulario();
      fireEvent.change(within(modal).getByLabelText("Canal"), { target: { value: "telefone" } });
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: [png()] } });
      fireEvent.click(within(modal).getByRole("button", { name: "Gravar" }));
      await assentar(); await assentar(); await assentar();
      expect(falso.atual!.estado.eventos).toHaveLength(1);
      const alerta = within(modal).getByRole("alert");
      expect(alerta).toHaveTextContent("O contato foi salvo, mas os anexos não");
      expect(alerta).toHaveTextContent("o limite é 5 por contato.");
    });

    it("a linha do tempo mostra a imagem em miniatura e o PDF com ícone e nome", async () => {
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(7, "foto.png", "image/png"), anexo(8, "boleto.pdf", "application/pdf")]) };
      const modal = await abrirCobranca();
      expect(within(modal).getByRole("img", { name: "foto.png" })).toHaveAttribute("src", expect.stringMatching(/^blob:/));
      expect(within(modal).getByText("boleto.pdf")).toBeInTheDocument();
      expect(falso.atual!.estado.anexosBaixados).toEqual([7]); // o PDF só baixa no clique
    });

    it("clicar na imagem abre grande num diálogo", async () => {
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(7, "foto.png", "image/png")]) };
      const modal = await abrirCobranca();
      fireEvent.click(within(modal).getByRole("button", { name: "Abrir foto.png" }));
      const visor = screen.getByRole("dialog", { name: "foto.png" });
      expect(within(visor).getByRole("img", { name: "foto.png" })).toBeInTheDocument();
      fireEvent.keyDown(visor, { key: "Escape" });
      expect(screen.queryByRole("dialog", { name: "foto.png" })).toBeNull();
      expect(screen.getByRole("dialog")).toBe(modal); // o Esc fecha só o visor
    });

    it("clicar no PDF abre numa aba nova", async () => {
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(8, "boleto.pdf", "application/pdf")]) };
      const aba = { location: { href: "" }, opener: {} as unknown, close: vi.fn() };
      const abrirJanela = vi.spyOn(window, "open").mockReturnValue(aba as unknown as Window);
      const modal = await abrirCobranca();
      fireEvent.click(within(modal).getByRole("button", { name: "Abrir boleto.pdf" }));
      await assentar(); await assentar();
      expect(abrirJanela).toHaveBeenCalledWith("", "_blank");
      expect(falso.atual!.estado.anexosBaixados).toEqual([8]);
      expect(aba.location.href).toMatch(/^blob:/);
      expect(aba.opener).toBeNull();
    });

    it("apagar pede confirmação na própria tela, apaga e recarrega a linha do tempo", async () => {
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(7, "foto.png", "image/png")]) };
      const modal = await abrirCobranca();
      fireEvent.click(within(modal).getByRole("button", { name: "Apagar foto.png" }));
      expect(falso.atual!.estado.anexosApagados).toEqual([]);
      expect(within(modal).getByText("Apagar foto.png?")).toBeInTheDocument();
      falso.atual!.estado.detalhes = { "11111111": comAnexos([]) };
      fireEvent.click(within(modal).getByRole("button", { name: "Apagar" }));
      await assentar(); await assentar();
      expect(falso.atual!.estado.anexosApagados).toEqual([7]);
      expect(within(modal).queryByRole("img", { name: "foto.png" })).toBeNull();
    });

    it("cancelar a confirmação não apaga", async () => {
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(7, "foto.png", "image/png")]) };
      const modal = await abrirCobranca();
      fireEvent.click(within(modal).getByRole("button", { name: "Apagar foto.png" }));
      fireEvent.click(within(modal).getByRole("button", { name: "Não apagar" }));
      await assentar();
      expect(falso.atual!.estado.anexosApagados).toEqual([]);
      expect(within(modal).queryByText("Apagar foto.png?")).toBeNull();
    });

    it("Anexar depois envia para o evento escolhido e recarrega", async () => {
      const modal = await abrirCobranca();
      const [anexar] = within(modal).getAllByRole("button", { name: "Anexar" });
      fireEvent.click(anexar);
      const arquivo = png();
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: [arquivo] } });
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(9, "print.png", "image/png")]) };
      fireEvent.click(within(modal).getByRole("button", { name: "Enviar anexos" }));
      await assentar(); await assentar(); await assentar();
      expect(falso.atual!.estado.anexosEnviados).toEqual([{ eventoId: 2, arquivos: [arquivo] }]);
      expect(within(modal).queryByRole("button", { name: "Enviar anexos" })).toBeNull();
      expect(within(modal).getByRole("button", { name: "Abrir print.png" })).toBeInTheDocument();
    });

    it("Anexar respeita o limite: com 5 anexos o botão some e com 4 só cabe mais 1", async () => {
      const cinco = [1, 2, 3, 4, 5].map((i) => anexo(i, `f${i}.png`, "image/png"));
      falso.atual!.estado.detalhes = { "11111111": comAnexos(cinco) };
      let modal = await abrirCobranca();
      expect(within(modal).queryAllByRole("button", { name: "Anexar" })).toHaveLength(0);
      cleanup();
      falso.atual!.estado.detalhes = { "11111111": comAnexos(cinco.slice(0, 4)) };
      modal = await abrirCobranca();
      fireEvent.click(within(modal).getAllByRole("button", { name: "Anexar" })[0]);
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: [png(), pdf()] } });
      expect(within(modal).getByText(/Este contato só aceita mais 1 anexo\./)).toBeInTheDocument();
    });

    it("Anexar só nos eventos de contato, não nos do sistema", async () => {
      const modal = await abrirCobranca();
      const botoes = within(modal).getAllByRole("button", { name: "Anexar" });
      expect(botoes).toHaveLength(1);
      expect(botoes[0].closest("li")).toHaveTextContent("Falei com a Joana");
    });

    it("arquivo sem tipo informado passa pela extensão (o servidor confere o conteúdo)", async () => {
      const modal = await formulario();
      fireEvent.change(within(modal).getByLabelText("Anexos"), { target: { files: [
        new File(["j"], "foto.JPG", { type: "" }), new File(["t"], "nota.txt", { type: "" })] } });
      expect(within(modal).getByRole("img", { name: "foto.JPG" })).toBeInTheDocument();
      expect(within(modal).getByText(/nota\.txt não é JPG, PNG, WebP nem PDF\./)).toBeInTheDocument();
    });

    it("fechar o modal revoga as URLs criadas", async () => {
      falso.atual!.estado.detalhes = { "11111111": comAnexos([anexo(7, "foto.png", "image/png")]) };
      await abrirCobranca();
      expect(criados.length).toBeGreaterThan(0);
      cleanup();
      expect(revogados).toEqual(expect.arrayContaining(criados));
    });
  });
});

const INDICADORES: Indicadores = {
  mensal: [
    { mes: "2026-07", em_apuracao: false, valor: 1000, inadimplente: 100, titulos: 10, titulos_inadimplentes: 1, taxa: 0.1 },
    { mes: "2026-08", em_apuracao: false, valor: 1000, inadimplente: 158, titulos: 10, titulos_inadimplentes: 2, taxa: 0.158 },
    { mes: "2026-09", em_apuracao: true, valor: 300, inadimplente: 120, titulos: 3, titulos_inadimplentes: 1, taxa: 0.4 },
  ],
  anual: [
    { ano: 2025, ano_corrente: false, valor: 10000, inadimplente: 840, titulos: 100, titulos_inadimplentes: 9, taxa: 0.084 },
    { ano: 2026, ano_corrente: true, valor: 7500, inadimplente: 742, titulos: 80, titulos_inadimplentes: 8, taxa: 0.099 },
  ],
  total: { valor: 51000, inadimplente: 3417, titulos: 900, titulos_inadimplentes: 80, taxa: 0.067 },
  desde: "2015-01-01",
  ultimo_fechado: { mes: "2026-08", em_apuracao: false, valor: 1000, inadimplente: 158, titulos: 10, titulos_inadimplentes: 2, taxa: 0.158 },
  media_12_meses: 0.129,
  opcoes: { categorias: ["Locação", "Venda"], formas_pagamento: ["Boleto", "Pix"], ufs: ["PE", "SP"] },
};

/** O último pedido de indicadores que o servidor falso recebeu. */
function ultimoPedidoDeIndicadores() {
  const p = falso.atual!.estado.pedidosIndicadores;
  return p[p.length - 1];
}

describe("Inadimplência — aba Indicadores", () => {
  beforeEach(() => { falso.atual!.estado.indicadores = INDICADORES; });

  async function abrirIndicadores() {
    await montar();
    fireEvent.click(screen.getByRole("tab", { name: "Indicadores" }));
    await assentar(); await assentar();
  }

  it("cards: último mês fechado, média de 12 meses, ano corrente e total", async () => {
    await abrirIndicadores();
    expect(screen.getByText("Último mês fechado (ago/26)")).toBeInTheDocument();
    expect(screen.getByText("15,8%")).toBeInTheDocument();
    expect(screen.getByText("12,9%")).toBeInTheDocument();
    expect(screen.getByText("Ano 2026 (até agora)")).toBeInTheDocument();
    expect(screen.getByText(/pior que 2025/)).toBeInTheDocument();
    expect(screen.getByText("Total — desde 2015")).toBeInTheDocument();
  });

  it("o mês em apuração aparece marcado e não como número fechado", async () => {
    await abrirIndicadores();
    expect(screen.getByText(/set\/26.*em apuração/)).toBeInTheDocument();
  });

  it("só busca os indicadores quando a aba é aberta", async () => {
    const espiao = vi.spyOn(falso.atual!.servico, "fetchIndicadores");
    await montar();
    expect(espiao).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("tab", { name: "Indicadores" }));
    await assentar();
    expect(espiao).toHaveBeenCalledTimes(1);
  });

  function comAno(taxaAtual: number | null, taxaAnterior: number | null): Indicadores {
    return { ...INDICADORES, anual: [
      { ...INDICADORES.anual[0], taxa: taxaAnterior },
      { ...INDICADORES.anual[1], taxa: taxaAtual },
    ] };
  }

  it.each([
    [0.099, 0.084, /▲ pior que 2025 \(8,4%\)/],
    [0.07, 0.084, /▼ melhor que 2025 \(8,4%\)/],
    [0.0991, 0.0994, /igual a 2025 \(9,9%\)/],
    [0.0295, 0.0285, /igual a 2025 \(2,9%\)/],
    [0.0045, 0.004, /igual a 2025 \(0,4%\)/],
  ])("compara com o ano anterior (%s vs %s)", async (atual, anterior, esperado) => {
    falso.atual!.estado.indicadores = comAno(atual, anterior);
    await abrirIndicadores();
    expect(screen.getByText(esperado)).toBeInTheDocument();
  });

  it("sem taxa no ano anterior, não mostra comparação", async () => {
    falso.atual!.estado.indicadores = comAno(0.099, null);
    await abrirIndicadores();
    expect(screen.queryByText(/pior que|melhor que|igual a/)).not.toBeInTheDocument();
  });

  it("tooltip usa os rótulos da spec", () => {
    const texto = textoDoTooltip(INDICADORES.mensal[2]);
    expect(texto).toContain("Taxa: 40,0%");
    expect(texto).toContain("Valor vencido: ");
    expect(texto).toContain("Não pago em 30 dias: ");
    expect(texto).toContain("(em apuração)");
  });
});

describe("Inadimplência — filtros da aba Indicadores", () => {
  beforeEach(() => { falso.atual!.estado.indicadores = INDICADORES; });
  afterEach(() => vi.useRealTimers());

  async function abrirIndicadores() {
    await montar();
    fireEvent.click(screen.getByRole("tab", { name: "Indicadores" }));
    await assentar(); await assentar();
  }

  function marcar(rotulo: string, opcao: string) {
    const botao = screen.getByRole("button", { name: new RegExp(`^${rotulo}`) });
    if (botao.getAttribute("aria-expanded") !== "true") fireEvent.click(botao);
    fireEvent.click(within(screen.getByRole("group", { name: rotulo })).getByRole("checkbox", { name: opcao }));
  }

  it("sem filtro, o pedido vai vazio e o período rápido é Tudo", async () => {
    await abrirIndicadores();
    expect(screen.getByLabelText("Período rápido")).toHaveValue("tudo");
    expect(ultimoPedidoDeIndicadores()).toEqual({});
  });

  it("mês inicial e final vão como AAAA-MM e viram Personalizado", async () => {
    await abrirIndicadores();
    escolher("Mês inicial", "2025-01");
    escolher("Mês final", "2025-06");
    await assentar();
    expect(screen.getByLabelText("Período rápido")).toHaveValue("custom");
    expect(ultimoPedidoDeIndicadores()).toEqual({ mes_inicio: "2025-01", mes_fim: "2025-06" });
  });

  it.each([
    ["12meses", "2025-01", "2025-12"],
    ["esteAno", "2025-01", "2025-12"],
    ["anoPassado", "2024-01", "2024-12"],
  ])("o preset %s calcula os meses pelo dia local", async (preset, inicio, fim) => {
    // 31/12/2025 às 23h30 local: em UTC (a oeste de Greenwich) já é 2026
    vi.useFakeTimers({ toFake: ["Date"] });
    vi.setSystemTime(new Date(2025, 11, 31, 23, 30));
    await abrirIndicadores();
    escolher("Período rápido", preset);
    await assentar();
    expect(screen.getByLabelText("Mês inicial")).toHaveValue(inicio);
    expect(screen.getByLabelText("Mês final")).toHaveValue(fim);
    expect(ultimoPedidoDeIndicadores()).toEqual({ mes_inicio: inicio, mes_fim: fim });
    escolher("Período rápido", "tudo");
    await assentar();
    expect(ultimoPedidoDeIndicadores()).toEqual({});
  });

  it("categoria, forma e UF usam as opções da API e o Sem … manda __sem__", async () => {
    await abrirIndicadores();
    marcar("Categoria", "Venda");
    marcar("Categoria", "Sem categoria");
    marcar("Forma de pagamento", "Sem forma");
    marcar("UF do cliente", "PE");
    await assentar();
    expect(ultimoPedidoDeIndicadores()).toEqual({
      categoria: ["Venda", "__sem__"], forma_pagamento: ["__sem__"], uf: ["PE"],
    });
  });

  it("o cliente vai depois de uma pausa na digitação, sem espaços nas pontas", async () => {
    await abrirIndicadores();
    vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
    fireEvent.change(screen.getByLabelText("Cliente"), { target: { value: "alf" } });
    fireEvent.change(screen.getByLabelText("Cliente"), { target: { value: " alfa " } });
    await assentar();
    expect(ultimoPedidoDeIndicadores()).toEqual({});
    await act(async () => { vi.advanceTimersByTime(500); });
    await assentar();
    expect(ultimoPedidoDeIndicadores()).toEqual({ cliente: "alfa" });
    expect(falso.atual!.estado.pedidosIndicadores.filter((p) => p.cliente === "alf")).toHaveLength(0);
  });

  it("o card do total diz o recorte: desde, período ou No recorte", async () => {
    await abrirIndicadores();
    expect(screen.getByText("Total — desde 2015")).toBeInTheDocument();
    escolher("Mês inicial", "2025-01");
    escolher("Mês final", "2025-06");
    await assentar();
    expect(screen.getByText("Período: jan/25 – jun/25")).toBeInTheDocument();
    marcar("UF do cliente", "SP");
    await assentar();
    expect(screen.getByText("No recorte")).toBeInTheDocument();
  });

  it("limpar filtros volta tudo ao padrão", async () => {
    await abrirIndicadores();
    escolher("Período rápido", "anoPassado");
    marcar("Categoria", "Venda");
    await assentar();
    fireEvent.click(screen.getByRole("button", { name: "Limpar filtros" }));
    await assentar();
    expect(screen.getByLabelText("Período rápido")).toHaveValue("tudo");
    expect(ultimoPedidoDeIndicadores()).toEqual({});
  });

  it("recorte sem título vencido: gráfico vazio e cards com traço", async () => {
    falso.atual!.estado.indicadores = {
      ...INDICADORES, mensal: [], anual: [], desde: null, ultimo_fechado: null, media_12_meses: null,
      total: { valor: 0, inadimplente: 0, titulos: 0, titulos_inadimplentes: 0, taxa: null },
    };
    await abrirIndicadores();
    expect(screen.getByText("Nenhum título vencido neste recorte.")).toBeInTheDocument();
    expect(screen.getByText(/^Último mês fechado/)).toBeInTheDocument();
    expect(screen.getAllByText("—").length).toBeGreaterThanOrEqual(3);
  });

  it("trocar o filtro mantém os números anteriores à mostra enquanto carrega", async () => {
    await abrirIndicadores();
    falso.atual!.estado.modo = "pendente";
    marcar("Categoria", "Venda");
    await assentar();
    expect(screen.getByText("Taxa mensal")).toBeInTheDocument();
    expect(screen.getByText("15,8%")).toBeInTheDocument();
  });

  it("mês final antes do inicial não busca: avisa no campo e mantém os números", async () => {
    await abrirIndicadores();
    escolher("Mês inicial", "2025-06");
    await assentar();
    expect(screen.getByLabelText("Mês final")).toHaveAttribute("min", "2025-06");
    expect(screen.getByLabelText("Mês inicial")).not.toHaveAttribute("max");
    escolher("Mês final", "2025-01");
    await assentar();
    expect(screen.getByLabelText("Mês inicial")).toHaveAttribute("max", "2025-01");
    expect(screen.getByText("O mês final não pode ser antes do inicial.")).toBeInTheDocument();
    expect(falso.atual!.estado.pedidosIndicadores.some((p) => p.mes_fim === "2025-01")).toBe(false);
    expect(ultimoPedidoDeIndicadores()).toEqual({ mes_inicio: "2025-06" });
    expect(screen.getByText("15,8%")).toBeInTheDocument();
    escolher("Mês final", "2025-08");
    await assentar();
    expect(screen.queryByText("O mês final não pode ser antes do inicial.")).toBeNull();
    expect(ultimoPedidoDeIndicadores()).toEqual({ mes_inicio: "2025-06", mes_fim: "2025-08" });
  });

  it("com período, o ano e a média dizem que são do período", async () => {
    await abrirIndicadores();
    expect(screen.getByText("Ano 2026 (até agora)")).toBeInTheDocument();
    expect(screen.getByText("Média dos últimos 12 meses")).toBeInTheDocument();
    escolher("Mês inicial", "2026-01");
    await assentar();
    expect(screen.getByText("Ano 2026 (no período)")).toBeInTheDocument();
    expect(screen.getByText("Média dos últimos 12 meses do período")).toBeInTheDocument();
    expect(screen.queryByText("Ano 2026 (até agora)")).toBeNull();
  });
});
