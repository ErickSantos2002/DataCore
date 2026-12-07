import { criarHttp } from "./http";

/**
 * Open Finance pela Pluggy (`/pluggy/*`, só admin). As credenciais da Pluggy
 * ficam no backend: daqui só sai o pedido de connect token, que vale 30 minutos
 * e serve apenas para abrir o widget.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export interface ContaBancariaAPI {
  id: string;
  nome: string;
  /** BANK ou CREDIT. */
  tipo: string;
  subtipo: string | null;
  numero: string | null;
  saldo: number | null;
  moeda: string | null;
}

export interface ContasDoItemAPI {
  item_id: string;
  banco: string | null;
  status: string | null;
  contas: ContaBancariaAPI[];
}

/** Uma conexão gravada (`GET /pluggy/itens`). */
export interface ItemConectadoAPI {
  item_id: string;
  banco: string | null;
  status: string | null;
  status_execucao: string | null;
  erro: string | null;
  atualizado_na_pluggy: string | null;
  consentimento_expira: string | null;
  contas: number;
}

export async function fetchItens(): Promise<ItemConectadoAPI[]> {
  const response = await api.get<ItemConectadoAPI[]>("/pluggy/itens");
  return response.data;
}

export async function criarConnectToken(): Promise<string> {
  const response = await api.post<{ accessToken: string }>(
    "/pluggy/connect-token",
  );
  return response.data.accessToken;
}

export async function fetchContasDoItem(
  itemId: string,
): Promise<ContasDoItemAPI> {
  const response = await api.get<ContasDoItemAPI>(
    `/pluggy/itens/${encodeURIComponent(itemId)}/contas`,
  );
  return response.data;
}
