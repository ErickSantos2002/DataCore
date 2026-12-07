import { criarHttp } from "./http";

/**
 * As chamadas da aba Bancos (Gerenciamento Financeiro). Mesmo backend das notas
 * (`VITE_NOTAS_URL`); o contrato mora em `backend/app/api/endpoints/financeiro_bancos.py`.
 *
 * Cuidado com os nulos: `disponivel`/`total` nulos significam "sem regra de saldo
 * ou saldo ainda não lido" (banco fora do total), e nos limites do cheque
 * especial e do cartão, nulo é "não informado" — diferente de zero.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export type Classe =
  | "externo"
  | "interno"
  | "socio"
  | "aplicacao"
  | "fatura_cartao";

export interface BancoDaPosicao {
  banco: string;
  conectado: boolean;
  status: string | null;
  erro: string | null;
  atualizado_na_pluggy: string | null;
  /** Conectado e (status != UPDATED, sem data ou data com mais de 36 h). */
  desatualizado: boolean;
  consentimento_expira: string | null;
  regra_confirmada: boolean;
  conta_corrente: number | null;
  aplicacao_automatica: number | null;
  /** Só no Santander a aplicação automática é dinheiro a mais; nos outros já está no saldo. */
  aplicacao_entra_no_disponivel: boolean;
  disponivel: number | null;
  investido: number | null;
  cheque_especial_limite: number | null;
  cheque_especial_usado: number | null;
  cartao_fatura: number | null;
  cartao_limite: number | null;
  total: number | null;
}

export interface InvestimentoDoBanco {
  banco: string;
  nome: string | null;
  tipo: string | null;
  subtipo: string | null;
  emissor: string | null;
  saldo: number | null;
  taxa: number | null;
  vencimento: string | null;
}

export interface EmprestimoDoBanco {
  banco: string;
  produto: string | null;
  valor_contratado: number | null;
  saldo_devedor: number | null;
  parcelas_total: number | null;
  parcelas_pagas: number | null;
  vencimento_final: string | null;
}

export interface PosicaoBancaria {
  atualizado_em: string | null;
  totais: {
    disponivel: number;
    investido: number;
    faturas: number;
    posicao_liquida: number;
    bancos_fora_do_total: string[];
  };
  bancos: BancoDaPosicao[];
  investimentos: InvestimentoDoBanco[];
  emprestimos: EmprestimoDoBanco[];
}

export interface SaldoDoDia {
  dia: string;
  /** Pode faltar banco num dia. */
  bancos: Record<string, number>;
  /** Nulo quando um banco com regra não tem linha no dia. */
  total: number | null;
}

export interface RecorteDoExtrato {
  banco?: string;
  de?: string;
  ate?: string;
  sentido?: "entrada" | "saida";
  classe?: Classe;
  busca?: string;
  pagina?: number;
}

export interface LancamentoDoExtrato {
  data: string;
  banco: string;
  tipo_conta: string;
  descricao: string | null;
  contraparte_nome: string | null;
  contraparte_documento: string | null;
  categoria: string | null;
  classe: Classe | null;
  valor_caixa: number | null;
  status: string | null;
}

export interface PaginaDoExtrato {
  total: number;
  pagina: number;
  por_pagina: number;
  itens: LancamentoDoExtrato[];
}

export async function fetchPosicaoBancaria(): Promise<PosicaoBancaria> {
  const resposta = await api.get<PosicaoBancaria>("/financeiro/bancos");
  return resposta.data;
}

export async function fetchSaldoDiario(dias: number): Promise<SaldoDoDia[]> {
  const resposta = await api.get<SaldoDoDia[]>(
    "/financeiro/bancos/saldo-diario",
    { params: { dias } },
  );
  return resposta.data;
}

export async function fetchExtrato(
  recorte: RecorteDoExtrato,
): Promise<PaginaDoExtrato> {
  const resposta = await api.get<PaginaDoExtrato>(
    "/financeiro/bancos/extrato",
    { params: recorte },
  );
  return resposta.data;
}
