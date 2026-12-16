import { criarHttp } from "./http";

/**
 * As chamadas do Balancete (Gerenciamento Financeiro). Mesmo backend das notas;
 * o contrato mora em `backend/app/core/resultado.py`.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

/** Quanto do ano está fora do lugar em que o Tiny pôs a conta, por motivo. */
export interface AjusteDoBalancete {
  tipo: "desconsiderada" | "outro_grupo" | "mes_da_apuracao";
  contas: number;
  valor: number;
}

export interface RespostaDoBalancete {
  ano: number;
  /** Doze meses. */
  vendas: number[];
  /** Doze meses. */
  servicos: number[];
  /** Grupos do plano de contas, na ordem de exibição; `sem` é o sem categoria. */
  saidas: { grupo: string; valores: number[] }[];
  parcelado_para_depois: number;
  ajustes: AjusteDoBalancete[];
  dbt_em: string | null;
}

export async function fetchBalancete(
  ano: number,
): Promise<RespostaDoBalancete> {
  const { data } = await api.get<RespostaDoBalancete>("/financeiro/balancete", {
    params: { ano },
  });
  return data;
}
