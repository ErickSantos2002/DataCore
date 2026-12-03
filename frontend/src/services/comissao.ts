import { criarHttp } from "./http";

/**
 * O que a Calculadora de Comissão preenche sozinha para um mês
 * (`GET /comissao/mes`). As regras de onde vem cada número moram no backend,
 * em `api/endpoints/comissao.py`.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export interface VendasDoVendedorAPI {
  nome: string;
  inbound: number;
  recompra: number;
  outbound: number;
  /** Notas de venda do mês sem canal (tipo) marcado. */
  sem_canal: number;
  notas_sem_canal: number;
}

export interface DadosDaComissaoAPI {
  ano: number;
  mes: number;
  /** Só NF-e: a base do rateio. */
  faturamento_vendas: number;
  faturamento_servicos: number;
  vendedores: VendasDoVendedorAPI[];
  /** Todo vendedor que já apareceu numa venda — a lista do seletor de nome. */
  vendedores_conhecidos: string[];
  equipe_servicos: { id: number; nome: string }[];
}

export async function fetchDadosDaComissao(
  ano: number,
  mes: number,
): Promise<DadosDaComissaoAPI> {
  const response = await api.get<DadosDaComissaoAPI>("/comissao/mes", {
    params: { ano, mes },
  });
  return response.data;
}
