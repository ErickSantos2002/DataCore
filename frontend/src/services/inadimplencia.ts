import type { ContaDaTela, Params } from "./notasapi";
import { criarHttp } from "./http";
import type { PedidoDeAtualizacao } from "./operacao";

/**
 * As chamadas da página de Inadimplência. Arquivo próprio, como `operacao.ts`: o
 * backend é o mesmo (`VITE_NOTAS_URL`), o assunto é outro.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export type CodigoDeStatus =
  | "sem_contato" | "em_contato" | "respondeu" | "promessa" | "quebrada"
  | "negociacao" | "contestado" | "juridico" | "perda" | "pago"
  /** Só em ciclo antigo: a cobrança da raiz que passou a ser por CNPJ. */
  | "migrado";

export type ChaveDeFaixa = "atraso" | "31_60" | "61_90" | "90_mais";

export interface Faixa { faixa: ChaveDeFaixa; titulos: number; empresas: number; valor: number }

export interface ResumoDeInadimplencia {
  total_a_receber: number;
  total_vencido: number;
  em_atraso: number;
  inadimplente: number;
  inadimplencia_carteira: number;
  recuperado: number | null;
  titulos_vencidos: number;
  titulos_inadimplentes: number;
  empresas_inadimplentes: number;
  faixas: Faixa[];
  sem_contato: number;
  promessas_7_dias: number;
  promessas_quebradas: number;
  em_negociacao: number;
}

export interface EmpresaDaLista {
  empresa: string;
  nome: string;
  documento: string | null;
  /** Raiz de 8 dígitos do CNPJ; nulo para CPF e para empresa sem documento. */
  grupo: string | null;
  /** Quantos CNPJs do mesmo grupo devem (>= 1). */
  cnpjs_no_grupo: number;
  titulos: number;
  valor_devido: number;
  valor_inadimplente: number;
  /** Quanto do vencido tem casamento provável no banco: bateu, falta conferir. */
  valor_possivel_pagamento: number;
  maior_atraso: number;
  status: CodigoDeStatus | null;
  proxima_data: string | null;
  ultimo_contato: string | null;
}

export interface PaginaDeEmpresas { itens: EmpresaDaLista[]; total: number; limite: number; offset: number;
  /** Empresas da lista filtrada com o vencido todo coberto por possível pagamento. */
  possivel_no_fim?: number }

/** Qual data o período recorta: vencimento e emissão cortam títulos; promessa e contato, empresas. */
export type TipoDeData = "vencimento" | "emissao" | "promessa" | "contato";
/** "Sem contato há mais de": 7, 15 ou 30 dias, ou "nunca" contatado. */
export type SemContato = "7" | "15" | "30" | "nunca";

/** O recorte que a lista e os cards compartilham (a busca e a ordenação são só da lista). */
export interface FiltrosDoResumo extends Params {
  status?: CodigoDeStatus[];
  faixa?: ChaveDeFaixa;
  data_tipo?: TipoDeData;
  data_inicio?: string;
  data_fim?: string;
  sem_contato?: SemContato;
}

export interface FiltrosDeEmpresas extends FiltrosDoResumo {
  busca?: string;
  incluir_atraso?: boolean;
  ordenar_por?: string;
  direcao?: "asc" | "desc";
  limite?: number;
  offset?: number;
}

export interface Ciclo {
  id: number;
  status: CodigoDeStatus;
  promessa_data: string | null;
  promessa_valor: number | null;
  promessa_condicoes: string | null;
  aberto_em: string;
  aberto_por: string;
  encerrado_em: string | null;
  ultimo_contato_em: string | null;
  /** Ciclo da raiz do CNPJ, de antes da mudança para cobrança por CNPJ. */
  do_grupo: boolean;
}

/** Anexo de um evento da cobrança (imagem ou PDF). O arquivo só sai por `baixarAnexo`, com o token. */
export interface AnexoDoEvento {
  id: number;
  nome_original: string;
  tipo: "image/jpeg" | "image/png" | "image/webp" | "application/pdf";
  tamanho: number;
  enviado_por: string;
  enviado_em: string;
}

export interface Evento {
  id: number;
  ciclo_id: number;
  ocorrido_em: string;
  registrado_em: string;
  registrado_por: string;
  tipo: "contato" | "status" | "observacao" | "sistema";
  canal: string | null;
  filial_cnpj: string | null;
  status_anterior: CodigoDeStatus | null;
  status_novo: CodigoDeStatus | null;
  promessa_data: string | null;
  promessa_valor: number | null;
  promessa_condicoes: string | null;
  anotacao: string | null;
  valor_inadimplente: number | null;
  anexos: AnexoDoEvento[];
  /** Evento da raiz do CNPJ, de antes da mudança para cobrança por CNPJ. */
  do_grupo: boolean;
}

export interface DetalheDaEmpresa {
  empresa: string;
  nome: string;
  documento: string | null;
  /** Raiz de 8 dígitos; nulo para CPF e empresa sem documento. */
  grupo: string | null;
  /** Quantos CNPJs do mesmo grupo devem (>= 1). */
  cnpjs_no_grupo: number;
  valor_devido: number;
  valor_inadimplente: number;
  maior_atraso: number;
  telefone: string | null;
  email: string | null;
  observacao: string | null;
  observacao_por: string | null;
  observacao_em: string | null;
  /** A observação é a da raiz do grupo, herdada de antes da mudança para CNPJ. */
  observacao_do_grupo: boolean;
  ciclo: Ciclo | null;
  ciclos_anteriores: Ciclo[];
  eventos: Evento[];
}

/** A resposta do registro de contato: o detalhe novo e o id do evento gravado (para os anexos). */
export interface DetalheComEventoNovo extends DetalheDaEmpresa { evento_id: number }

export interface PontoDeTaxa {
  valor: number;
  inadimplente: number;
  titulos: number;
  titulos_inadimplentes: number;
  taxa: number | null;
}
export interface MesDeTaxa extends PontoDeTaxa { mes: string; em_apuracao: boolean }
export interface AnoDeTaxa extends PontoDeTaxa { ano: number; ano_corrente: boolean }
/** As opções dos selects da aba Indicadores: da base inteira, sem os filtros, sem nulos nem vazios. */
export interface OpcoesDosIndicadores { categorias: string[]; formas_pagamento: string[]; ufs: string[] }
export interface Indicadores {
  mensal: MesDeTaxa[];
  anual: AnoDeTaxa[];
  total: PontoDeTaxa;
  desde: string | null;
  ultimo_fechado: MesDeTaxa | null;
  media_12_meses: number | null;
  opcoes: OpcoesDosIndicadores;
}

/** O recorte de TÍTULOS da aba Indicadores. Meses em `AAAA-MM`; listas vazias não vão; `__sem__` = nulo ou vazio. */
export interface FiltrosDeIndicadores extends Params {
  mes_inicio?: string;
  mes_fim?: string;
  categoria?: string[];
  forma_pagamento?: string[];
  uf?: string[];
  cliente?: string;
}

/** Título do modal: o da tela de Contas mais o que a conciliação sabe dele. */
export interface TituloDaCobranca extends ContaDaTela {
  /** Pago no banco (casamento forte), ainda sem baixa no Tiny: fora do devido, mostrado riscado. */
  pago_no_banco_em?: string | null;
  /** Casamento provável: segue cobrado, com aviso. */
  possivel_pagamento_em?: string | null;
}

/** Linha do card "Pago no banco, falta baixar no Tiny". Os quatro últimos só vêm para a diretoria. */
export interface TituloPagoNoBanco {
  id: number;
  cliente: string;
  /** CNPJ/CPF como está no Tiny. */
  documento: string | null;
  numero: string | null;
  historico: string | null;
  /** O número da nota tirado do histórico: "NF 7751", "NFS-e 384" ou "RPS 3913". */
  nota: string | null;
  vencimento: string;
  valor: number;
  pago_em: string;
  banco: string | null;
  criterio: string | null;
  contraparte: string | null;
  descricao: string | null;
  valor_movimento: number | null;
  /** Por que a baixa automática ainda não o pegou (mesma regra da baixa, na API); nulo se a API não disse. */
  fora_da_baixa_automatica: MotivoForaDaBaixa | null;
}

export type MotivoForaDaBaixa =
  | "ja_baixado" | "parcial" | "fora_da_regra" | "conta_nao_configurada" | "baixa_com_erro" | "aguardando_pedido";

export interface PagosNoBanco {
  titulos: TituloPagoNoBanco[];
  quantidade: number;
  valor: number;
  /** `rodada_em` só vem para a diretoria. */
  conciliacao: {
    atualizada: boolean;
    rodada_em: string | null;
    /** Bancos cuja última leitura do extrato é velha; `atualizado_em` nulo = nunca lido. */
    bancos_parados: { banco: string; atualizado_em: string | null }[];
  };
  /** Quando o Tiny foi lido pela última vez; nulo se nunca. */
  tiny_lido_em: string | null;
}

/** Fila de cobrança do dia (`GET /inadimplencia/fila-do-dia`). */
export type MotivoDaFila = "promessa_hoje" | "promessa_quebrada" | "virou_inadimplente" | "sem_contato";

export interface ItemDaFila {
  empresa: string;
  nome: string;
  documento: string | null;
  grupo: string | null;
  cnpjs_no_grupo: number;
  motivo: MotivoDaFila;
  /** Frase pronta da API. */
  explicacao: string;
  valor_vencido: number;
  valor_inadimplente: number;
  titulos: number;
  maior_atraso: number;
  status: CodigoDeStatus | null;
  promessa_data: string | null;
  ultimo_contato: string | null;
  fone: string | null;
  email: string | null;
}

export interface FilaDoDia {
  dia: string;
  itens: ItemDaFila[];
  /** Quantas empresas cairiam na fila sem o limite de 15. */
  total_candidatos: number;
}

export interface NovoEvento {
  ocorrido_em: string;
  canal?: string | null;
  status_novo?: CodigoDeStatus | null;
  promessa?: { data: string; valor?: number | null; condicoes?: string | null } | null;
  anotacao?: string | null;
}

const url = (empresa: string) => `/inadimplencia/empresas/${encodeURIComponent(empresa)}`;

export const fetchResumo = async (params: FiltrosDoResumo = {}) =>
  (await api.get<ResumoDeInadimplencia>("/inadimplencia/resumo", { params })).data;
export const fetchEmpresas = async (params: FiltrosDeEmpresas) =>
  (await api.get<PaginaDeEmpresas>("/inadimplencia/empresas", { params })).data;
export const fetchDetalhe = async (empresa: string) =>
  (await api.get<DetalheDaEmpresa>(url(empresa))).data;
export const fetchTitulos = async (empresa: string) =>
  (await api.get<TituloDaCobranca[]>(`${url(empresa)}/titulos`)).data;
export const fetchFilaDoDia = async () =>
  (await api.get<FilaDoDia>("/inadimplencia/fila-do-dia")).data;
export const fetchPagosNoBanco = async () =>
  (await api.get<PagosNoBanco>("/inadimplencia/pagos-no-banco")).data;

/**
 * Pede a releitura rápida das baixas do Tiny. Se já houver um pedido aberto, a API responde 409
 * com ele — aqui isso NÃO é erro: devolve o pedido aberto e a tela passa a acompanhá-lo.
 */
export async function pedirPuxarBaixas(): Promise<PedidoDeAtualizacao> {
  try {
    return (await api.post<PedidoDeAtualizacao>("/inadimplencia/puxar-baixas")).data;
  } catch (err) {
    const resposta = (err as {
      response?: { status?: number; data?: { detail?: { pedido?: PedidoDeAtualizacao | null } } };
    }).response;
    const aberto = resposta?.data?.detail?.pedido;
    if (resposta?.status === 409 && aberto) return aberto;
    throw err;
  }
}

export const fetchUltimoPuxarBaixas = async () =>
  (await api.get<PedidoDeAtualizacao | null>("/inadimplencia/puxar-baixas")).data;

export const fetchIndicadores = async (params: FiltrosDeIndicadores = {}) =>
  (await api.get<Indicadores>("/inadimplencia/indicadores", { params })).data;

/** O uso da fila de cobrança: o retrato de hoje e o ritmo das últimas semanas (não segue os filtros). */
export interface UsoDaCobranca {
  hoje: { abertas: number; nunca_contatadas: number; sem_contato_7_dias: number };
  /** Da mais antiga à atual; só a última é parcial. `semana` é a segunda-feira, `AAAA-MM-DD`. */
  semanas: { semana: string; parcial: boolean; contatos: number; empresas_contatadas: number; promessas: number }[];
}
export const fetchUsoDaCobranca = async (semanas = 12) =>
  (await api.get<UsoDaCobranca>("/inadimplencia/uso-da-cobranca", { params: { semanas } })).data;
export const registrarEvento = async (empresa: string, dados: NovoEvento) =>
  (await api.post<DetalheComEventoNovo>(`${url(empresa)}/eventos`, dados)).data;
export const gravarObservacao = async (empresa: string, texto: string) =>
  (await api.put<DetalheDaEmpresa>(`${url(empresa)}/observacao`, { texto })).data;

/** Envia de 1 a 5 arquivos para um evento (multipart, campo `arquivos` repetido). O axios deixa o
 *  navegador pôr o `Content-Type` com o boundary; o backend exige o Content-Length, que o navegador põe. */
export const enviarAnexos = async (eventoId: number, arquivos: File[]) => {
  const corpo = new FormData();
  arquivos.forEach((a) => corpo.append("arquivos", a, a.name));
  return (await api.post<AnexoDoEvento[]>(`/inadimplencia/eventos/${eventoId}/anexos`, corpo)).data;
};
/** O arquivo como Blob, buscado com o Bearer — não existe link público do anexo. */
export const baixarAnexo = async (anexoId: number) =>
  (await api.get<Blob>(`/inadimplencia/anexos/${anexoId}`, { responseType: "blob" })).data;
export const apagarAnexo = async (anexoId: number) => {
  await api.delete(`/inadimplencia/anexos/${anexoId}`);
};
