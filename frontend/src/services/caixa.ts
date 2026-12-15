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
  /** Viés do backtest (`gold.caixa_semanal_backtest`); nulo sem o gold. */
  vies?: ViesDaProjecao | null;
}

/** (projetado − realizado) / realizado no acumulado de 13 semanas, média das origens; positivo = projetou a mais. */
export interface ViesDaProjecao {
  entrada: number | null;
  saida: number | null;
  origens_entrada: number;
  origens_saida: number;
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

export interface SemanaPeloBanco {
  semana: string;
  semana_fim: string | null;
  semana_completa: boolean | null;
  movimentos: number | null;
  entradas_total: number | null;
  saidas_total: number | null;
  variacao_extrato: number | null;
  entradas_clientes: number | null;
  saidas_operacionais: number | null;
  impostos: number | null;
  tarifas_bancarias: number | null;
  importacao: number | null;
  amortizacao_de_divida: number | null;
  dividendos: number | null;
  investimento: number | null;
  aporte_socio: number | null;
  rendimento: number | null;
  estorno: number | null;
  aplicacao_financeira_liquida: number | null;
  sem_classificacao_entrada: number | null;
  sem_classificacao_saida: number | null;
  outras: number | null;
  fora_dos_baldes: number | null;
  pct_saida_classificada_pelo_tiny: number | null;
  saldo_fim: number | null;
  saldo_dia: string | null;
  pago_sem_tiny: number | null;
  pago_sem_tiny_valor: number | null;
  recebido_ainda_sem_baixa: number | null;
  recebido_ainda_sem_baixa_valor: number | null;
  alertas_novos: number | null;
  alertas_altos: number | null;
}

export interface SemanasPeloBanco {
  semanas: SemanaPeloBanco[];
  dbt_em: string | null;
}

export interface MesPeloBanco {
  mes: string;
  mes_completo: boolean | null;
  entradas_clientes: number | null;
  receita_bruta_papel: number | null;
  diferenca_receita: number | null;
  saidas_operacionais: number | null;
  despesa_operacional_papel: number | null;
  diferenca_despesa: number | null;
  impostos: number | null;
  impostos_papel: number | null;
  diferenca_impostos: number | null;
  tarifas_bancarias: number | null;
  despesa_financeira_papel: number | null;
  resultado_caixa: number | null;
  resultado_papel_sem_cmv: number | null;
  diferenca_resultado: number | null;
  resultado_papel: number | null;
  importacao: number | null;
  importacao_papel: number | null;
  cmv_papel: number | null;
  amortizacao_de_divida: number | null;
  amortizacao_de_divida_papel: number | null;
  dividendos: number | null;
  dividendos_papel: number | null;
  investimento: number | null;
  investimento_papel: number | null;
  aporte_socio: number | null;
  rendimento: number | null;
  estorno: number | null;
  aplicacao_financeira_liquida: number | null;
  sem_classificacao_entrada: number | null;
  sem_classificacao_saida: number | null;
  outras: number | null;
  fora_dos_baldes: number | null;
  variacao_saldo: number | null;
  papel_provisorio: boolean | null;
  pct_saida_classificada_pelo_tiny: number | null;
  pct_saida_por_palpite: number | null;
  pct_saida_sem_classificacao: number | null;
}

export interface MesesPeloBanco {
  meses: MesPeloBanco[];
  dbt_em: string | null;
}

export interface LinhaRealizada {
  mes: string;
  lado: string;
  linha_dre: string;
  valor: number;
  movimentos: number;
  mes_completo: boolean;
}

export interface Realizado {
  linhas: LinhaRealizada[];
  dbt_em: string | null;
}

/** Uma natureza num mês: quanto saiu do banco e quanto segue sem conta no Tiny. */
export interface LancamentoDaNatureza {
  mes: string;
  natureza: string;
  movimentos: number;
  valor_total: number;
  movimentos_sem_tiny: number;
  valor_sem_tiny: number;
  /** 0–100, como vem do gold. */
  pct_sem_tiny: number | null;
  /** Só das contas lançadas depois do pagamento; nula sem nenhuma. */
  mediana_dias_ate_lancar: number | null;
}

/** O mês inteiro (naturezas da lista somadas), para o gráfico. */
export interface LancamentoDoMes {
  mes: string;
  valor_total: number;
  valor_sem_tiny: number;
  pct_sem_tiny: number | null;
  /** Mês dentro do corte da lista "Lançar no Tiny" (desde `inicio`). */
  na_lista: boolean;
}

export interface LancamentoNoTiny {
  inicio: string;
  naturezas: string[];
  linhas: LancamentoDaNatureza[];
  meses: LancamentoDoMes[];
  dbt_em: string | null;
}

export async function fetchProjecaoDoCaixa(): Promise<ProjecaoDoCaixa> {
  const resposta = await api.get<ProjecaoDoCaixa>("/financeiro/caixa/projecao");
  return resposta.data;
}

export async function fetchAlertasDeSaida(): Promise<AlertasDeSaida> {
  const resposta = await api.get<AlertasDeSaida>("/financeiro/caixa/alertas");
  return resposta.data;
}

export async function fetchSemanaPeloBanco(): Promise<SemanasPeloBanco> {
  const resposta = await api.get<SemanasPeloBanco>("/financeiro/caixa/semana");
  return resposta.data;
}

export async function fetchMesPeloBanco(): Promise<MesesPeloBanco> {
  const resposta = await api.get<MesesPeloBanco>("/financeiro/caixa/mes");
  return resposta.data;
}

export async function fetchRealizado(ano: number): Promise<Realizado> {
  const resposta = await api.get<Realizado>("/financeiro/caixa/realizado", {
    params: { ano },
  });
  return resposta.data;
}

export async function fetchLancamentoNoTiny(): Promise<LancamentoNoTiny> {
  const resposta = await api.get<LancamentoNoTiny>(
    "/financeiro/caixa/lancamento",
  );
  return resposta.data;
}
