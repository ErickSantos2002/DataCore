import { criarHttp } from "./http";
import type {
  BancoParado,
  ItemParaLancar,
  Prioridade,
  TotalDaPrioridade,
} from "./lancarNoTiny";

/**
 * A chamada do bloco "Recebido sem conta no Tiny" da Contas a Receber: as entradas de
 * cliente que o banco mostra e o Tiny não tem conta a receber. Irmã de `lancarNoTiny.ts`
 * (mesmo backend, `VITE_NOTAS_URL`); os tipos que não mudam vêm de lá.
 * Spec: docs/superpowers/specs/2026-12-16-quatro-entregas-design.md ("Recebido sem conta").
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export interface TituloProvavelReceber {
  id: number;
  valor: number;
  vencimento: string;
  cliente: string | null;
}

export interface ItemRecebido extends Omit<ItemParaLancar, "titulo_provavel"> {
  titulo_provavel?: TituloProvavelReceber | null;
}

export interface RecebidoSemConta {
  receber: ItemRecebido[];
  talvez_lancadas: ItemRecebido[];
  /** Uma entrada por prioridade pedida, zeradas inclusive; conta só `receber`. */
  totais: TotalDaPrioridade[];
  conciliacao_rodada_em: string | null;
  bancos_parados: BancoParado[];
}

export interface FiltrosDeRecebido {
  prioridade: Prioridade[];
}

export const fetchRecebidoSemConta = async (
  params: FiltrosDeRecebido,
): Promise<RecebidoSemConta> =>
  (
    await api.get<RecebidoSemConta>("/contas_receber/recebido-sem-conta", {
      params,
    })
  ).data;
