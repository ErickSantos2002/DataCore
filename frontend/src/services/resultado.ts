import { criarHttp } from "./http";

/**
 * As chamadas do Balancete e do Resultado (Gerenciamento Financeiro). Mesmo backend das notas;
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

/** Como o mês está: a mesma regra da skill `resultado-mensal` do Midas, calculada na API. */
export type EstadoDoMes =
  | "futuro"
  | "em_curso"
  | "provisorio"
  | "fechado"
  | "medido";

/** Uma linha do DRE de um mês (`gold.dre_mensal`) mais o que a API acrescenta. */
export interface MesDoResultado {
  /** Primeiro dia do mês, `AAAA-MM-DD`. */
  mes: string;
  mes_numero: number;
  receita_vendas: number;
  receita_servicos: number;
  receita_bruta: number;
  impostos_sobre_venda: number;
  receita_liquida: number;
  cmv: number;
  lucro_bruto: number;
  despesa_grupo_1_equipe: number;
  despesa_grupo_2_sede: number;
  despesa_grupo_3_servicos_de_apoio: number;
  despesa_grupo_4_gerais: number;
  despesa_grupo_5_diretoria: number;
  despesa_grupo_6_materiais: number;
  despesa_grupo_9_cartoes: number;
  despesa_grupo_10_outros: number;
  despesa_sem_categoria: number;
  despesa_operacional: number;
  resultado_operacional: number;
  despesa_financeira: number;
  impostos_sobre_lucro: number;
  resultado: number;
  amortizacao_de_divida: number;
  resultado_apos_divida: number;
  importacao: number;
  dividendos: number;
  investimento: number;
  estado: EstadoDoMes;
  margem_bruta_pct: number | null;
  margem_pct: number | null;
  ressalvas: string[];
}

/** A soma dos meses que não são futuros, com as margens sobre as somas. */
export interface AnoDoResultado {
  receita_bruta: number;
  impostos_sobre_venda: number;
  receita_liquida: number;
  cmv: number;
  lucro_bruto: number;
  despesa_operacional: number;
  resultado_operacional: number;
  despesa_financeira: number;
  impostos_sobre_lucro: number;
  resultado: number;
  amortizacao_de_divida: number;
  resultado_apos_divida: number;
  importacao: number;
  dividendos: number;
  investimento: number;
  margem_bruta_pct: number | null;
  margem_pct: number | null;
  inclui_mes_em_curso: boolean;
  inclui_provisorio: boolean;
}

export interface LinhaDeMargem {
  tipo: string;
  linha: string;
  receita: number;
  participacao_pct: number | null;
  /** Nulos no serviço: ele não tem custo direto rastreado. */
  cmv: number | null;
  lucro_bruto_com_custo: number | null;
  margem_bruta_pct: number | null;
  cobertura_custo_pct: number | null;
  quantidade: number;
  notas: number;
}

export interface RespostaDoResultado {
  ano: number;
  /** Doze meses. */
  meses: MesDoResultado[];
  total_do_ano: AnoDoResultado;
  margem: LinhaDeMargem[];
  dbt_em: string | null;
}

export async function fetchResultado(
  ano: number,
): Promise<RespostaDoResultado> {
  const { data } = await api.get<RespostaDoResultado>("/financeiro/resultado", {
    params: { ano },
  });
  return data;
}
