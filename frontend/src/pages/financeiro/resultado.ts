import type {
  EstadoDoMes,
  MesDoResultado,
} from "../../services/resultado";
import { GRUPOS_DE_CATEGORIA, ROTULO_SEM_CATEGORIA } from "./financeiro";

export interface LinhaDoDre {
  chave: keyof MesDoResultado;
  rotulo: string;
  tipo: "valor" | "subtotal" | "pct";
}

/** As linhas do DRE na ordem da skill `resultado-mensal`; as três últimas ficam abaixo da linha. */
export const LINHAS_DO_DRE: LinhaDoDre[] = [
  { chave: "receita_bruta", rotulo: "Receita bruta", tipo: "subtotal" },
  { chave: "impostos_sobre_venda", rotulo: "Impostos sobre venda", tipo: "valor" },
  { chave: "receita_liquida", rotulo: "Receita líquida", tipo: "subtotal" },
  { chave: "cmv", rotulo: "CMV", tipo: "valor" },
  { chave: "lucro_bruto", rotulo: "Lucro bruto", tipo: "subtotal" },
  { chave: "margem_bruta_pct", rotulo: "Margem bruta", tipo: "pct" },
  { chave: "despesa_operacional", rotulo: "Despesa operacional", tipo: "valor" },
  { chave: "resultado_operacional", rotulo: "Resultado operacional", tipo: "subtotal" },
  { chave: "despesa_financeira", rotulo: "Despesa financeira", tipo: "valor" },
  { chave: "impostos_sobre_lucro", rotulo: "Impostos sobre lucro", tipo: "valor" },
  { chave: "resultado", rotulo: "Resultado", tipo: "subtotal" },
  { chave: "margem_pct", rotulo: "Margem", tipo: "pct" },
  { chave: "amortizacao_de_divida", rotulo: "Amortização de dívida", tipo: "valor" },
  { chave: "resultado_apos_divida", rotulo: "Resultado após dívida", tipo: "subtotal" },
  { chave: "importacao", rotulo: "Importação", tipo: "valor" },
  { chave: "dividendos", rotulo: "Dividendos", tipo: "valor" },
  { chave: "investimento", rotulo: "Investimento", tipo: "valor" },
];

/** A primeira linha do bloco "Abaixo da linha". */
export const PRIMEIRA_ABAIXO_DA_LINHA: keyof MesDoResultado = "importacao";

/** Os grupos da despesa operacional, com o rótulo do plano de contas (o mesmo do Balancete). */
export const GRUPOS_DA_DESPESA: {
  chave: keyof MesDoResultado;
  rotulo: string;
}[] = [
  { chave: "despesa_grupo_1_equipe", rotulo: GRUPOS_DE_CATEGORIA["1"] },
  { chave: "despesa_grupo_2_sede", rotulo: GRUPOS_DE_CATEGORIA["2"] },
  { chave: "despesa_grupo_3_servicos_de_apoio", rotulo: GRUPOS_DE_CATEGORIA["3"] },
  { chave: "despesa_grupo_4_gerais", rotulo: GRUPOS_DE_CATEGORIA["4"] },
  { chave: "despesa_grupo_5_diretoria", rotulo: GRUPOS_DE_CATEGORIA["5"] },
  { chave: "despesa_grupo_6_materiais", rotulo: GRUPOS_DE_CATEGORIA["6"] },
  { chave: "despesa_grupo_9_cartoes", rotulo: GRUPOS_DE_CATEGORIA["9"] },
  { chave: "despesa_grupo_10_outros", rotulo: GRUPOS_DE_CATEGORIA["10"] },
  { chave: "despesa_sem_categoria", rotulo: ROTULO_SEM_CATEGORIA },
];

/** O selo do cabeçalho do mês; só o mês em curso e o provisório ganham. */
export function rotuloDoEstado(estado: EstadoDoMes): string | null {
  if (estado === "em_curso") return "em curso";
  if (estado === "provisorio") return "provisório";
  return null;
}

/** Uma casa e vírgula; sem valor, travessão. */
export function formatarPct(v: number | null): string {
  if (v === null) return "—";
  return `${v.toFixed(1).replace(".", ",")}%`;
}

const LINHAS_DE_NEGOCIO: Record<string, string> = {
  aparelho: "Aparelho",
  consumivel: "Consumível",
  acessorio: "Acessório",
  sem_linha: "Sem linha",
  calibracao: "Calibração",
  plataforma: "Plataforma",
  locacao: "Locação",
  servico_tecnico: "Serviço técnico",
  outro: "Outro",
};

/** O nome da linha de negócio na tela; linha nova do gold aparece com o texto do gold. */
export function rotuloDaLinhaDeNegocio(linha: string): string {
  return LINHAS_DE_NEGOCIO[linha] ?? linha;
}
