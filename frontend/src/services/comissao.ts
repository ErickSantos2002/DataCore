import type { RegrasDeComissao } from "../pages/financeiro/regrasDeComissao";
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

// ── As regras (aba "Regras") ────────────────────────────────────────────────

export interface RegrasVigentesAPI {
  regras: RegrasDeComissao;
  /** Nulos enquanto ninguém gravou: aí valem as regras padrão. */
  alterado_em: string | null;
  alterado_por: string | null;
  padrao: boolean;
}

export interface GravacaoDeRegrasAPI {
  regras: RegrasDeComissao;
  alterado_em: string;
  alterado_por: string;
}

export async function fetchRegrasDeComissao(): Promise<RegrasVigentesAPI> {
  const response = await api.get<RegrasVigentesAPI>("/comissao/regras");
  return response.data;
}

/** Troca as regras vigentes pelas enviadas, inteiras. */
export async function salvarRegrasDeComissao(
  regras: RegrasDeComissao,
): Promise<RegrasVigentesAPI> {
  const response = await api.put<RegrasVigentesAPI>("/comissao/regras", regras);
  return response.data;
}

export async function fetchHistoricoDasRegras(): Promise<
  GravacaoDeRegrasAPI[]
> {
  const response = await api.get<GravacaoDeRegrasAPI[]>(
    "/comissao/regras/historico",
    { params: { limite: 10 } },
  );
  return response.data;
}
