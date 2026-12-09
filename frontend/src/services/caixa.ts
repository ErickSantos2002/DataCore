import { criarHttp } from "./http";

/**
 * As chamadas da aba Caixa (Gerenciamento Financeiro). Mesmo backend das notas;
 * o contrato mora em `backend/app/core/caixa.py`. O pessimista é
 * `saldo_projetado_conservador`; o provável, `saldo_projetado`.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export interface SaldoDoCaixa {
  saldo_inicial: number | null;
  saldo_lido_em: string | null;
  saldo_motivo: string | null;
  bancos_somados: string | null;
  piso_sugerido: number | null;
  semanas_de_extrato: number | null;
}

export interface SemanaDoCaixa {
  semana: number;
  inicio_semana: string;
  fim_semana: string;
  entrada_total: number;
  saida_total: number;
  fluxo_acumulado: number;
  fluxo_acumulado_conservador: number;
  saldo_projetado: number | null;
  saldo_projetado_conservador: number | null;
  confianca: string | null;
}

export interface BancoLido {
  banco: string;
  /** Nulo = banco nunca lido. */
  atualizado_em: string | null;
}

export interface ProjecaoDoCaixa {
  saldo: SaldoDoCaixa | null;
  semanas: SemanaDoCaixa[];
  semana_abaixo_do_piso: number | null;
  bancos: BancoLido[];
  dbt_em: string | null;
}

export interface AlertaDeSaida {
  alerta_id: string;
  tipo: string;
  gravidade: string;
  data: string;
  valor: number;
  contraparte_nome: string | null;
  banco: string | null;
  natureza: string | null;
  explicacao: string;
  tem_conta_no_tiny: boolean | null;
}

export interface AlertasDeSaida {
  alertas: AlertaDeSaida[];
  dbt_em: string | null;
}

export async function fetchProjecaoDoCaixa(): Promise<ProjecaoDoCaixa> {
  const resposta = await api.get<ProjecaoDoCaixa>(
    "/financeiro/caixa/projecao",
  );
  return resposta.data;
}

export async function fetchAlertasDeSaida(): Promise<AlertasDeSaida> {
  const resposta = await api.get<AlertasDeSaida>("/financeiro/caixa/alertas");
  return resposta.data;
}
