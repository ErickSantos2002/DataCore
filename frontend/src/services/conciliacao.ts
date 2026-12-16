import { criarHttp } from "./http";

/**
 * As chamadas da página Conciliação (`/conciliacao`). Mesmo backend das
 * notas (`VITE_NOTAS_URL`); o contrato mora em
 * `backend/app/api/endpoints/financeiro_conciliacao.py`.
 *
 * O `valor` do movimento mantém o sinal (saída negativa); o do título é sempre
 * positivo. Campos que não se aplicam ao tipo vêm nulos.
 */
const baseURL =
  import.meta.env.VITE_NOTAS_URL || "https://tinyapi.healthsafetytech.com";
const api = criarHttp(baseURL);

export type TipoPendencia =
  | "recebido_aberto"
  | "pago_aberto"
  | "faturado_nao_recebido"
  | "receber_em_aberto"
  | "nota_sem_titulo"
  | "entrada_sem_titulo"
  | "saida_sem_titulo"
  | "baixado_sem_movimento";

export interface QuantidadeEValor {
  quantidade: number;
  valor: number;
}

export interface LadoDaQualidade {
  movimentos: number;
  valor: number;
  casados: number;
  valor_casado: number;
  por_criterio: Record<string, { qtd: number; valor: number }>;
}

export interface Qualidade {
  receber: LadoDaQualidade;
  pagar: LadoDaQualidade;
}

/** Extrato bruto (inclui aporte e retirada): só a diretoria vê. */
export type TipoDaDiretoria = "entrada_sem_titulo" | "saida_sem_titulo";

/**
 * Para quem não é diretoria a API corta o resumo: `rodada` vem só com
 * `iniciada_em`, e `pendencias` sem os tipos da diretoria. Daí os opcionais.
 */
export interface ResumoConciliacao {
  /** Último build do dbt (gold); só a diretoria recebe. */
  gold_em?: string | null;
  /** Bancos com movimento, em ordem alfabética: alimenta o filtro de banco. */
  bancos: string[];
  rodada: {
    iniciada_em: string;
    janela_inicio?: string | null;
    qualidade?: Qualidade;
  } | null;
  pendencias: Record<
    Exclude<TipoPendencia, TipoDaDiretoria>,
    QuantidadeEValor
  > &
    Partial<Record<TipoDaDiretoria, QuantidadeEValor>> & {
      /** Das saídas sem título, as que já estão na lista "Lançar no Tiny". */
      saida_sem_titulo_na_lista_do_financeiro?: QuantidadeEValor;
      faturado_nao_recebido_vencido: QuantidadeEValor;
      /** Informativo: NFS-e sem nº do RPS, fora da lista de nota sem título. */
      nfse_sem_rps: QuantidadeEValor;
    };
}

export interface TituloDaPendencia {
  id: number | null;
  lado: string;
  nome: string | null;
  documento: string | null;
  numero: string | null;
  vencimento: string | null;
  valor: number;
  situacao: string | null;
  /** Só no "baixado sem movimento" (é por ela que `de`/`ate` filtram). */
  liquidacao?: string | null;
}

export interface MovimentoDaPendencia {
  transacao_id: string;
  data: string;
  banco: string;
  descricao: string | null;
  contraparte: string | null;
  valor: number;
}

/** Palpite do gold (`banco_sem_tiny`) para entrada/saída sem título. */
export interface Palpite {
  natureza: string;
  categoria_sugerida: string | null;
  /** Percentual de 0 a 100. */
  categoria_sugerida_peso: number | null;
  prioridade: "alta" | "media" | "baixa";
  recorrente: boolean;
  na_lista_do_financeiro: boolean;
}

export interface ItemDePendencia {
  titulo: TituloDaPendencia | null;
  movimento: MovimentoDaPendencia | null;
  forca: "forte" | "provavel" | null;
  criterio: string | null;
  vencido: boolean | null;
  palpite?: Palpite | null;
}

export interface PaginaDePendencias {
  itens: ItemDePendencia[];
  total: number;
  pagina: number;
  tamanho: number;
}

export interface RecorteDePendencias {
  tipo: TipoPendencia;
  banco?: string;
  de?: string;
  ate?: string;
  busca?: string;
  pagina?: number;
}

export interface RetiradasDoSocio {
  total: number;
  itens: MovimentoDaPendencia[];
}

export async function fetchResumoConciliacao(): Promise<ResumoConciliacao> {
  const resposta = await api.get<ResumoConciliacao>(
    "/financeiro/conciliacao/resumo",
  );
  return resposta.data;
}

export async function fetchPendencias(
  recorte: RecorteDePendencias,
): Promise<PaginaDePendencias> {
  const resposta = await api.get<PaginaDePendencias>(
    "/financeiro/conciliacao/pendencias",
    { params: recorte },
  );
  return resposta.data;
}

export async function fetchSocio(recorte: {
  de?: string;
  ate?: string;
}): Promise<RetiradasDoSocio> {
  const resposta = await api.get<RetiradasDoSocio>(
    "/financeiro/conciliacao/socio",
    { params: recorte },
  );
  return resposta.data;
}

// --- Baixa automática no Tiny ----------------------------------------------

export interface ItemDaBaixa {
  titulo_id: number;
  nome: string | null;
  documento: string | null;
  numero: string | null;
  vencimento: string | null;
  valor: number;
  data_movimento: string;
  banco: string;
  criterio: string;
  conta_destino: string | null;
}

export interface PreviaDaBaixa {
  itens: ItemDaBaixa[];
  total: QuantidadeEValor;
  /** Casados, mas sem conta correspondente no Tiny configurada: ficam de fora. */
  sem_conta: ItemDaBaixa[];
}

export interface PedidoDaBaixa {
  id: number;
  pedido_em: string;
  pedido_por: string;
  iniciado_em: string | null;
  concluido_em: string | null;
  resultado: "sucesso" | "falha" | "abandonado" | null;
  detalhe: string | null;
  tipo: string;
  parametros: { titulos?: number[] } | null;
}

export interface ProblemaDaBaixa {
  titulo_id: number;
  nome: string | null;
  numero: string | null;
  valor: number;
  resultado: string;
  detalhe: string | null;
}

export interface AcompanhamentoDaBaixa {
  pedido: PedidoDaBaixa;
  resumo: {
    baixado: number;
    ja_pago_no_tiny: number;
    divergente: number;
    erro: number;
  } | null;
  problemas: ProblemaDaBaixa[];
}

export async function fetchBaixarNoTiny(): Promise<PreviaDaBaixa> {
  const resposta = await api.get<PreviaDaBaixa>(
    "/financeiro/conciliacao/baixar-no-tiny",
  );
  return resposta.data;
}

/** 409 (lista mudou ou já há baixa em andamento) sobe como erro do axios, com `response.data.detail`. */
export async function pedirBaixaNoTiny(
  titulos: number[],
): Promise<PedidoDaBaixa> {
  const resposta = await api.post<PedidoDaBaixa>(
    "/financeiro/conciliacao/baixar-no-tiny",
    { titulos },
  );
  return resposta.data;
}

export async function fetchPedidoDeBaixa(): Promise<AcompanhamentoDaBaixa | null> {
  const resposta = await api.get<AcompanhamentoDaBaixa | null>(
    "/financeiro/conciliacao/baixar-no-tiny/pedido",
  );
  return resposta.data;
}

// --- Histórico da baixa automática ------------------------------------------

export type ResultadoDaBaixa =
  | "baixado"
  | "ja_pago_no_tiny"
  | "divergente"
  | "erro";

/**
 * `a_resolver` filtra os que pedem ação manual no Tiny: a tentativa mais
 * recente de cada título, se deu `erro` e o título não foi baixado depois.
 */
export type FiltroDoResultado = ResultadoDaBaixa | "a_resolver";

/**
 * Uma tentativa de baixa. Para quem não é diretoria a API corta `criterio`,
 * `transacao_id` e `pedido_por` — daí os opcionais. `data_baixa` é o
 * pagamento no banco (data do movimento), nula quando o título saiu da
 * elegibilidade antes do POST; `tentado_em` é quando o job tentou.
 */
export interface BaixaDoDataCore {
  id: number;
  titulo_id: number;
  cliente: string | null;
  numero: string | null;
  valor: number;
  data_baixa: string | null;
  tentado_em: string;
  conta_destino: string | null;
  resultado: ResultadoDaBaixa;
  detalhe: string | null;
  precisa_acao: boolean;
  criterio?: string | null;
  transacao_id?: string | null;
  pedido_por?: string | null;
}

export interface PaginaDeBaixas {
  itens: BaixaDoDataCore[];
  total: number;
  /** Quantos títulos pedem ação no período, ignorando o filtro de resultado. */
  a_resolver: number;
  pagina: number;
  tamanho: number;
}

export interface RecorteDasBaixas {
  de?: string;
  ate?: string;
  resultado?: FiltroDoResultado;
  pagina?: number;
}

export async function fetchBaixasDoDataCore(
  recorte: RecorteDasBaixas,
): Promise<PaginaDeBaixas> {
  const resposta = await api.get<PaginaDeBaixas>(
    "/financeiro/conciliacao/baixas",
    { params: recorte },
  );
  return resposta.data;
}

/** Um lado da qualidade de uma rodada, sem o detalhe por critério. */
export interface LadoDaRodada {
  casados: number;
  movimentos: number;
  valor: number;
  valor_casado: number;
}

export interface QualidadeDaRodada {
  iniciada_em: string;
  receber: LadoDaRodada | null;
  pagar: LadoDaRodada | null;
}

/** Tentativas de baixa por resultado numa semana (segunda-feira, calendário de São Paulo). */
export interface BaixasDaSemana {
  semana: string;
  baixado: number;
  ja_pago_no_tiny: number;
  divergente: number;
  erro: number;
}

export interface QualidadeAoLongoDoTempo {
  rodadas: QualidadeDaRodada[];
  baixas: BaixasDaSemana[];
}

/** Só diretoria: a qualidade de cada rodada e o resultado das baixas por semana. */
export async function fetchQualidadeDaConciliacao(
  semanas = 12,
): Promise<QualidadeAoLongoDoTempo> {
  const resposta = await api.get<QualidadeAoLongoDoTempo>(
    "/financeiro/conciliacao/qualidade",
    { params: { semanas } },
  );
  return resposta.data;
}
