import type {
  AnexoDoEvento, DetalheDaEmpresa, FilaDoDia, EmpresaDaLista, FiltrosDeEmpresas, FiltrosDoResumo, FiltrosDeIndicadores, Indicadores, NovoEvento,
  PagosNoBanco, ResumoDeInadimplencia, UsoDaCobranca,
} from "../../services/inadimplencia";
import type { ContaDaTela } from "../../services/notasapi";
import type { PedidoDeAtualizacao } from "../../services/operacao";

/** Dublê do backend da Inadimplência para os testes de tela. Não prova SQL — prova desenho. */
export function criarServidorDeInadimplencia() {
  const estado = {
    modo: "ok" as "ok" | "falha" | "pendente",
    resumo: null as ResumoDeInadimplencia | null,
    empresas: [] as EmpresaDaLista[],
    detalhes: {} as Record<string, DetalheDaEmpresa>,
    titulos: {} as Record<string, ContaDaTela[]>,
    indicadores: null as Indicadores | null,
    pagosFalham: false,
    uso: { hoje: { abertas: 0, nunca_contatadas: 0, sem_contato_7_dias: 0 }, semanas: [] } as UsoDaCobranca,
    usoFalha: false,
    fila: { dia: "2026-12-09", itens: [], total_candidatos: 0 } as FilaDoDia,
    filaFalha: false,
    pedidosFila: 0,
    pagos: { titulos: [], quantidade: 0, valor: 0, conciliacao: { atualizada: true, rodada_em: null, bancos_parados: [] }, tiny_lido_em: null } as PagosNoBanco,
    /** O último pedido de puxar baixas que o GET devolve (nulo = nunca houve). */
    pedidoDeBaixas: null as PedidoDeAtualizacao | null,
    /** O que o POST devolve (e passa a ser o que o GET devolve). */
    pedidoAoPedir: null as PedidoDeAtualizacao | null,
    pedidosDeBaixas: 0,
    puxarBaixasFalha: false,
    pedidos: [] as FiltrosDeEmpresas[],
    pedidosResumo: [] as FiltrosDoResumo[],
    pedidosIndicadores: [] as FiltrosDeIndicadores[],
    eventos: [] as { empresa: string; dados: NovoEvento }[],
    observacoes: [] as { empresa: string; texto: string }[],
    erroDeGravacao: null as string | null,
    /** Se definido, apagar a observação devolve esta (a do grupo, herdada), marcada como do grupo. */
    observacaoDoGrupoAoLimpar: null as string | null,
    /** O id que o registro de contato devolve como `evento_id`. */
    proximoEventoId: 99,
    anexosEnviados: [] as { eventoId: number; arquivos: File[] }[],
    anexosApagados: [] as number[],
    anexosBaixados: [] as number[],
    erroDeAnexo: null as string | null,
  };
  const responder = <T,>(valor: () => T): Promise<T> => {
    if (estado.modo === "falha") return Promise.reject(new Error("500"));
    if (estado.modo === "pendente") return new Promise<T>(() => {});
    return Promise.resolve(valor());
  };
  const recusar = () =>
    Promise.reject({ response: { data: { detail: estado.erroDeGravacao } } });

  const servico = {
    fetchResumo: (f: FiltrosDoResumo = {}) => responder(() => {
      estado.pedidosResumo.push(f);
      return estado.resumo!;
    }),
    fetchEmpresas: (f: FiltrosDeEmpresas) => responder(() => {
      estado.pedidos.push(f);
      let lista = [...estado.empresas];
      if (f.busca) lista = lista.filter((e) => e.nome.toLowerCase().includes(f.busca!.toLowerCase()));
      if (f.status?.length) lista = lista.filter((e) => e.status && f.status!.includes(e.status));
      const offset = f.offset ?? 0;
      return { itens: lista.slice(offset, offset + (f.limite ?? 15)), total: lista.length,
               limite: f.limite ?? 15, offset,
               possivel_no_fim: lista.filter((e) => e.valor_possivel_pagamento >= e.valor_devido).length };
    }),
    fetchDetalhe: (e: string) => responder(() => estado.detalhes[e]),
    fetchTitulos: (e: string) => responder(() => estado.titulos[e] ?? []),
    fetchFilaDoDia: () => {
      estado.pedidosFila += 1;
      return estado.filaFalha ? Promise.reject(new Error("500")) : responder(() => estado.fila);
    },
    fetchPagosNoBanco: () => estado.pagosFalham ? Promise.reject(new Error("500")) : responder(() => estado.pagos),
    fetchUltimoPuxarBaixas: () => Promise.resolve(estado.pedidoDeBaixas),
    pedirPuxarBaixas: () => {
      estado.pedidosDeBaixas += 1;
      if (estado.puxarBaixasFalha) return Promise.reject(new Error("500"));
      estado.pedidoDeBaixas = estado.pedidoAoPedir;
      return Promise.resolve(estado.pedidoAoPedir!);
    },
    fetchIndicadores: (f: FiltrosDeIndicadores = {}) => responder(() => {
      estado.pedidosIndicadores.push(f);
      return estado.indicadores!;
    }),
    fetchUsoDaCobranca: () => estado.usoFalha ? Promise.reject(new Error("500")) : responder(() => estado.uso),
    registrarEvento: (empresa: string, dados: NovoEvento) => {
      if (estado.erroDeGravacao) return recusar();
      estado.eventos.push({ empresa, dados });
      return Promise.resolve({ ...estado.detalhes[empresa], evento_id: estado.proximoEventoId });
    },
    enviarAnexos: (eventoId: number, arquivos: File[]) => {
      if (estado.erroDeAnexo) return Promise.reject({ response: { data: { detail: estado.erroDeAnexo } } });
      estado.anexosEnviados.push({ eventoId, arquivos });
      return Promise.resolve([] as AnexoDoEvento[]);
    },
    baixarAnexo: (anexoId: number) => {
      estado.anexosBaixados.push(anexoId);
      return Promise.resolve(new Blob(["conteudo"]));
    },
    apagarAnexo: (anexoId: number) => {
      if (estado.erroDeAnexo) return Promise.reject({ response: { data: { detail: estado.erroDeAnexo } } });
      estado.anexosApagados.push(anexoId);
      return Promise.resolve();
    },
    gravarObservacao: (empresa: string, texto: string) => {
      if (estado.erroDeGravacao) return recusar();
      estado.observacoes.push({ empresa, texto });
      if (!texto && estado.observacaoDoGrupoAoLimpar) {
        return Promise.resolve({ ...estado.detalhes[empresa], observacao: estado.observacaoDoGrupoAoLimpar, observacao_do_grupo: true });
      }
      return Promise.resolve({ ...estado.detalhes[empresa], observacao: texto || null, observacao_do_grupo: false });
    },
  };
  return { estado, servico };
}
