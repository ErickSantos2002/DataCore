import { criarHttp } from "./http";

/**
 * As chamadas da aba Custos e dívida (Gerenciamento Financeiro). Mesmo backend das notas;
 * o contrato mora em `backend/app/core/custos.py`.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export interface LinhaBancaria {
  mes: string;
  banco: string;
  tipo_custo: string;
  movimentos: number;
  valor: number;
}

export interface CustoBancario {
  linhas: LinhaBancaria[];
  dbt_em: string | null;
}

export interface CartaoPosicao {
  conta_id: string;
  banco: string | null;
  nome: string | null;
  limite: number | null;
  disponivel: number | null;
  usado: number | null;
  pct_usado: number | null;
  vencimento_fatura: string | null;
  lido_em: string | null;
}

export interface GastoDeCartao {
  mes: string;
  conta_id: string;
  banco: string | null;
  cartao: string | null;
  categoria_pluggy: string | null;
  compras: number | null;
  valor: number;
  maior_estabelecimento: string | null;
}

export interface Cartoes {
  cartoes: CartaoPosicao[];
  gastos: GastoDeCartao[];
  dbt_em: string | null;
}

export interface Divida {
  divida_id: string;
  origem: string;
  credor: string | null;
  descricao: string | null;
  saldo: number | null;
  parcela_valor: number | null;
  parcelas_restantes: number | null;
  proximo_vencimento: string | null;
  ultimo_vencimento: string | null;
  estimado: boolean | null;
  sobrepoe_tiny: boolean | null;
  lido_em: string | null;
  referencia: string | null;
}

export interface Dividas {
  dividas: Divida[];
  dbt_em: string | null;
}

export interface PosicaoInvestimento {
  investimento_id: string;
  banco: string | null;
  tipo: string | null;
  subtipo: string | null;
  nome: string | null;
  emissor: string | null;
  saldo: number | null;
  taxa: number | null;
  tipo_taxa: string | null;
  vencimento: string | null;
  data_posicao: string | null;
}

export interface SaldoDiario {
  investimento_id: string;
  data_posicao: string;
  saldo: number | null;
}

export interface Investimentos {
  posicoes: PosicaoInvestimento[];
  diario: SaldoDiario[];
  dbt_em: string | null;
}

export async function fetchCustoBancario(): Promise<CustoBancario> {
  const r = await api.get<CustoBancario>("/financeiro/custos/bancario");
  return r.data;
}

export async function fetchCartoes(): Promise<Cartoes> {
  const r = await api.get<Cartoes>("/financeiro/custos/cartoes");
  return r.data;
}

export async function fetchDivida(): Promise<Dividas> {
  const r = await api.get<Dividas>("/financeiro/custos/divida");
  return r.data;
}

export async function fetchInvestimentos(): Promise<Investimentos> {
  const r = await api.get<Investimentos>("/financeiro/custos/investimentos");
  return r.data;
}
