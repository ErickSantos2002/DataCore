import type { ReactNode } from "react";
import { act, cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import Inadimplencia from "../Inadimplencia";
import { ToastProvider } from "../../components/ToastProvider";
import { AuthContext } from "../../context/AuthContext";
import type { PagosNoBanco, ResumoDeInadimplencia, TituloPagoNoBanco } from "../../services/inadimplencia";
import type { PedidoDeAtualizacao } from "../../services/operacao";
import { segundaDaSemana, semanasDosTitulos, separarAntigos, textoTinyLido } from "./pagosNoBanco";
import { INTERVALO_PUXAR_BAIXAS_MS } from "./usePuxarBaixas";

const falso = vi.hoisted(() => ({ atual: null as null | ReturnType<typeof import("./servidorFalso").criarServidorDeInadimplencia> }));

vi.mock("../../services/inadimplencia", async () => {
  const { criarServidorDeInadimplencia } = await import("./servidorFalso");
  falso.atual = criarServidorDeInadimplencia();
  return falso.atual.servico;
});
vi.mock("../../lib/planilha", () => ({ baixarPlanilha: vi.fn() }));

const RESUMO: ResumoDeInadimplencia = {
  total_a_receber: 10000, total_vencido: 4000, em_atraso: 1000, inadimplente: 3000,
  inadimplencia_carteira: 0.3, recuperado: 0.8, titulos_vencidos: 12, titulos_inadimplentes: 8,
  empresas_inadimplentes: 3, faixas: [], sem_contato: 2, promessas_7_dias: 1, promessas_quebradas: 0, em_negociacao: 0,
};

function pago(c: Partial<TituloPagoNoBanco> & { id: number }): TituloPagoNoBanco {
  return { cliente: `Cliente ${c.id}`, documento: "33.333.333/0001-33", numero: `0089${c.id}/01`,
           historico: null, nota: null, vencimento: "2026-11-20", valor: 1000, pago_em: "2026-12-08",
           banco: "Itaú", criterio: null, contraparte: null, descricao: null, valor_movimento: null,
           fora_da_baixa_automatica: null, ...c };
}

const pagos = (titulos: TituloPagoNoBanco[], extra: Partial<PagosNoBanco> = {}): PagosNoBanco => ({
  titulos, quantidade: titulos.length, valor: titulos.reduce((s, t) => s + t.valor, 0),
  conciliacao: { atualizada: true, rodada_em: null, bancos_parados: [] }, tiny_lido_em: null, ...extra,
});

const ABERTO: PedidoDeAtualizacao = {
  id: 5, pedido_em: "2026-12-09T14:00:00Z", pedido_por: "ana", iniciado_em: null,
  concluido_em: null, resultado: null, detalhe: null,
};
const CONCLUIDO: PedidoDeAtualizacao = { ...ABERTO, iniciado_em: "2026-12-09T14:00:10Z", concluido_em: "2026-12-09T14:01:00Z", resultado: "sucesso" };

function Molde({ children }: { children: ReactNode }) {
  return (
    <AuthContext.Provider value={{ user: { id: 1, username: "ana", role: "financeiro" }, token: "t",
      loading: false, login: vi.fn(), entrarComToken: vi.fn(), logout: vi.fn(), error: null }}>
      <ToastProvider>{children}</ToastProvider>
    </AuthContext.Provider>
  );
}

async function assentar() { await act(async () => { await Promise.resolve(); }); }
async function montar() {
  render(<Inadimplencia />, { wrapper: Molde });
  await assentar();
  await assentar();
}
const lista = () => screen.getByRole("region", { name: "Pago no banco, falta baixar no Tiny" });

beforeEach(() => {
  vi.useFakeTimers({ shouldAdvanceTime: true, now: new Date(2026, 11, 9, 12, 0) });
  Object.assign(falso.atual!.estado, {
    modo: "ok", resumo: RESUMO, empresas: [], pagos: pagos([]), pagosFalham: false,
    pedidoDeBaixas: null, pedidoAoPedir: null, pedidosDeBaixas: 0, puxarBaixasFalha: false,
  });
});
afterEach(() => { cleanup(); vi.useRealTimers(); });

describe("pagosNoBanco — conta pura", () => {
  it("segundaDaSemana devolve a segunda-feira da semana", () => {
    expect(segundaDaSemana("2026-12-13")).toBe("2026-12-07");
    expect(segundaDaSemana("2026-12-07")).toBe("2026-12-07");
    expect(segundaDaSemana("2026-12-01")).toBe("2026-11-30");
  });

  it("separarAntigos: 90 dias fica na principal, 91 vai para os antigos", () => {
    const hoje = new Date(2026, 11, 9, 23, 30);
    const de90 = pago({ id: 1, pago_em: "2026-09-10" });
    const de91 = pago({ id: 2, pago_em: "2026-09-09" });
    const { principais, antigos } = separarAntigos([de90, de91], hoje);
    expect(principais).toEqual([de90]);
    expect(antigos).toEqual([de91]);
  });

  it("semanasDosTitulos: distintas, a mais recente primeiro", () => {
    const semanas = semanasDosTitulos([
      pago({ id: 1, pago_em: "2026-12-01" }), pago({ id: 2, pago_em: "2026-12-08" }), pago({ id: 3, pago_em: "2026-12-02" }),
    ]);
    expect(semanas).toEqual([
      { value: "2026-12-07", label: "Semana de 07/12" },
      { value: "2026-11-30", label: "Semana de 30/11" },
    ]);
  });

  it("textoTinyLido: hoje, outro dia e nunca (hora de Brasília)", () => {
    const agora = new Date("2026-12-09T18:00:00Z");
    expect(textoTinyLido("2026-12-09T16:15:00Z", agora)).toBe("Tiny lido hoje às 13:15");
    expect(textoTinyLido("2026-12-08T16:15:00Z", agora)).toBe("Tiny lido em 08/12 às 13:15");
    expect(textoTinyLido(null, agora)).toBe("Tiny ainda não lido");
  });
});

describe("Inadimplência — lista de baixas", () => {
  it("cada título diz numa etiqueta por que a baixa automática não o pegou", async () => {
    falso.atual!.estado.pagos = pagos([
      pago({ id: 1, cliente: "Alfa", fora_da_baixa_automatica: "conta_nao_configurada" }),
      pago({ id: 2, cliente: "Beta", fora_da_baixa_automatica: "parcial" }),
      pago({ id: 3, cliente: "Gama", fora_da_baixa_automatica: null }),
    ]);
    await montar();
    const linha = (nome: string) => within(lista()).getByText(nome).closest("tr") as HTMLElement;
    expect(within(linha("Alfa")).getByText("Conta do banco sem conta no Tiny")).toBeInTheDocument();
    expect(within(linha("Beta")).getByText("Parcial no Tiny: baixar à mão")).toBeInTheDocument();
    expect(within(linha("Gama")).queryByText(/Tiny|baixa/i)).toBeNull();
  });

  it("fica sempre à mostra e o cabeçalho conta só a lista principal", async () => {
    falso.atual!.estado.pagos = pagos([
      pago({ id: 1, valor: 1000 }), pago({ id: 2, valor: 500 }), pago({ id: 3, valor: 7000, pago_em: "2026-08-01" }),
    ]);
    await montar();
    expect(lista()).toHaveTextContent("2 títulos · R$");
    expect(lista()).toHaveTextContent("1.500,00");
    expect(within(lista()).getByText("Cliente 1")).toBeInTheDocument();
    expect(within(lista()).queryByText("Cliente 3")).toBeNull();
  });

  it("mostra quando o Tiny foi lido", async () => {
    falso.atual!.estado.pagos = pagos([], { tiny_lido_em: "2026-12-09T15:05:00Z" });
    await montar();
    expect(lista()).toHaveTextContent("Tiny lido hoje às 12:05");
  });

  it("escolher a semana filtra a principal; semana sem itens avisa", async () => {
    falso.atual!.estado.pagos = pagos([
      pago({ id: 1, pago_em: "2026-12-08" }), pago({ id: 2, pago_em: "2026-12-01" }),
    ]);
    await montar();
    const seletor = within(lista()).getByLabelText("Semana");
    expect(within(seletor).getByRole("option", { name: "Todas as semanas" })).toBeInTheDocument();
    fireEvent.change(seletor, { target: { value: "2026-11-30" } });
    expect(within(lista()).getByText("Cliente 2")).toBeInTheDocument();
    expect(within(lista()).queryByText("Cliente 1")).toBeNull();
    expect(lista()).toHaveTextContent("1 título · R$");

    // a baixa dessa semana sai do Tiny e a lista é recarregada: a semana escolhida esvazia
    falso.atual!.estado.pagos = pagos([pago({ id: 1, pago_em: "2026-12-08" })]);
    await act(async () => { document.dispatchEvent(new Event("visibilitychange")); await Promise.resolve(); });
    await assentar();
    expect(screen.getByText("Nenhum título pago no banco esperando baixa nesta semana.")).toBeInTheDocument();
  });

  it("sem semana escolhida, lista principal vazia (só antigos) não diz 'nesta semana'", async () => {
    falso.atual!.estado.pagos = pagos([pago({ id: 3, pago_em: "2026-08-01" })]);
    await montar();
    expect(screen.getByText("Nenhum título pago no banco esperando baixa.")).toBeInTheDocument();
    expect(screen.queryByText(/nesta semana/)).toBeNull();
  });

  it("recarregar só ao voltar a aba (visibilitychange), não no focus", async () => {
    falso.atual!.estado.pagos = pagos([pago({ id: 1 })]);
    await montar();
    const antes = falso.atual!.estado.pedidosFila;
    falso.atual!.estado.pagos = pagos([]);
    await act(async () => { window.dispatchEvent(new Event("focus")); await Promise.resolve(); });
    expect(within(lista()).getByText("Cliente 1")).toBeInTheDocument();
    expect(falso.atual!.estado.pedidosFila).toBe(antes);
  });

  it("os antigos ficam recolhidos num bloco com contagem e valor; clicar abre", async () => {
    falso.atual!.estado.pagos = pagos([
      pago({ id: 1 }), pago({ id: 3, valor: 7000, pago_em: "2026-08-01" }), pago({ id: 4, valor: 300, pago_em: "2026-07-01" }),
    ]);
    await montar();
    const bloco = screen.getByRole("button", { name: /^Antigos — mais de 90 dias, conferir \(2 · R\$\s7\.300,00\)$/ });
    expect(bloco).toHaveAttribute("aria-expanded", "false");
    expect(within(lista()).queryByText("Cliente 3")).toBeNull();
    fireEvent.click(bloco);
    expect(within(lista()).getByText("Cliente 3")).toBeInTheDocument();
    expect(within(lista()).getByText("Cliente 4")).toBeInTheDocument();
  });

  it("banco parado avisa, com a data da última leitura quando existe", async () => {
    falso.atual!.estado.pagos = pagos([], { conciliacao: { atualizada: true, rodada_em: null, bancos_parados: [
      { banco: "Itaú", atualizado_em: "2026-12-05T15:00:00Z" }, { banco: "Santander", atualizado_em: null },
    ] } });
    await montar();
    expect(screen.getByText("Banco Itaú sem leitura desde 05/12")).toBeInTheDocument();
    expect(screen.getByText("Banco Santander sem leitura")).toBeInTheDocument();
  });
});

describe("Inadimplência — puxar baixas do Tiny", () => {
  it("clicar pede, mostra o andamento desabilitado e recarrega ao concluir com sucesso", async () => {
    falso.atual!.estado.pagos = pagos([pago({ id: 1 })]);
    falso.atual!.estado.pedidoAoPedir = ABERTO;
    await montar();
    // um pedido sem `iniciado_em` há muito tempo segue como "Puxando", sem estado extra
    const e = falso.atual!.estado;
    const antes = { resumo: e.pedidosResumo.length, empresas: e.pedidos.length, fila: e.pedidosFila };
    fireEvent.click(screen.getByRole("button", { name: "Puxar baixas do Tiny" }));
    expect(falso.atual!.estado.pedidosDeBaixas).toBe(1);
    await assentar();
    const botao = screen.getByRole("button", { name: "Puxando do Tiny…" });
    expect(botao).toBeDisabled();
    await act(async () => { await vi.advanceTimersByTimeAsync(2 * 60_000); });
    expect(screen.getByRole("button", { name: "Puxando do Tiny…" })).toBeDisabled();

    falso.atual!.estado.pagos = pagos([]);
    falso.atual!.estado.pedidoDeBaixas = CONCLUIDO;
    await act(async () => { await vi.advanceTimersByTimeAsync(INTERVALO_PUXAR_BAIXAS_MS); });
    await assentar();
    expect(screen.getByRole("button", { name: "Puxar baixas do Tiny" })).toBeEnabled();
    expect(screen.getByText("Nenhum título pago no banco esperando baixa.")).toBeInTheDocument();
    // ao concluir, resumo, empresas e fila também são recarregados
    expect(e.pedidosResumo.length).toBeGreaterThan(antes.resumo);
    expect(e.pedidos.length).toBeGreaterThan(antes.empresas);
    expect(e.pedidosFila).toBeGreaterThan(antes.fila);
  });

  it("sucesso com detalhe avisa em vez de dar erro", async () => {
    falso.atual!.estado.pedidoDeBaixas = ABERTO;
    await montar();
    falso.atual!.estado.pedidoDeBaixas = { ...CONCLUIDO, detalhe: "alguns títulos não foram lidos do Tiny — veja Importações" };
    await act(async () => { await vi.advanceTimersByTimeAsync(INTERVALO_PUXAR_BAIXAS_MS); });
    await assentar();
    expect(screen.getByText("alguns títulos não foram lidos do Tiny — veja Importações")).toBeInTheDocument();
  });

  it("falha do pedido vira erro com o detalhe", async () => {
    falso.atual!.estado.pedidoDeBaixas = ABERTO;
    await montar();
    falso.atual!.estado.pedidoDeBaixas = { ...CONCLUIDO, resultado: "falha", detalhe: "Tiny fora do ar" };
    await act(async () => { await vi.advanceTimersByTimeAsync(INTERVALO_PUXAR_BAIXAS_MS); });
    await assentar();
    expect(screen.getByText("Não foi possível puxar as baixas do Tiny: Tiny fora do ar")).toBeInTheDocument();
  });

  it("pedido já aberto no GET inicial mostra o andamento sem POST", async () => {
    falso.atual!.estado.pedidoDeBaixas = ABERTO;
    await montar();
    expect(screen.getByRole("button", { name: "Puxando do Tiny…" })).toBeDisabled();
    expect(falso.atual!.estado.pedidosDeBaixas).toBe(0);
  });

  it("sem pedido aberto o botão está livre", async () => {
    falso.atual!.estado.pedidoDeBaixas = CONCLUIDO;
    await montar();
    expect(screen.getByRole("button", { name: "Puxar baixas do Tiny" })).toBeEnabled();
  });
});
