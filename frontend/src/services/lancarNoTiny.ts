import { criarHttp } from "./http";

/**
 * A chamada do bloco "Lançar no Tiny" da Contas a Pagar: as saídas que o banco mostra e
 * o Tiny não tem conta. Arquivo próprio, como `inadimplencia.ts`: o backend é o mesmo
 * (`VITE_NOTAS_URL`), o assunto é outro. `criarHttp` serializa a lista como
 * `prioridade=alta&prioridade=media`, que é como o FastAPI a lê.
 * Spec: docs/superpowers/specs/2026-12-09-lancar-no-tiny-design.md (Parte 3).
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export type Prioridade = "alta" | "media" | "baixa";

export interface TituloProvavel {
  id: number;
  valor: number;
  vencimento: string | null;
  fornecedor: string | null;
}

export interface ItemParaLancar {
  transacao_id: string;
  data: string;
  dias_parado: number;
  valor: number;
  banco: string | null;
  contraparte: string | null;
  documento: string | null;
  descricao: string | null;
  natureza: string;
  categoria_sugerida: string | null;
  /** Percentual, de 0 a 100. */
  categoria_sugerida_peso: number | null;
  prioridade: Prioridade;
  titulo_provavel: TituloProvavel | null;
}

export interface TotalDaPrioridade {
  prioridade: Prioridade;
  quantidade: number;
  valor: number;
}

export interface BancoParado {
  banco: string;
  atualizado_em: string | null;
}

export interface LancarNoTiny {
  lancar: ItemParaLancar[];
  talvez_lancadas: ItemParaLancar[];
  /** Uma entrada por prioridade pedida, zeradas inclusive; conta só `lancar`. */
  totais: TotalDaPrioridade[];
  conciliacao_rodada_em: string | null;
  bancos_parados: BancoParado[];
}

export interface FiltrosDeLancar {
  prioridade: Prioridade[];
  /** Segunda-feira da semana do movimento, `AAAA-MM-DD`. */
  semana?: string;
}

export const fetchLancarNoTiny = async (
  params: FiltrosDeLancar,
): Promise<LancarNoTiny> =>
  (await api.get<LancarNoTiny>("/contas_pagar/lancar-no-tiny", { params }))
    .data;
