import type {
  CartaoPosicao,
  Divida,
  GastoDeCartao,
  LinhaBancaria,
  PosicaoInvestimento,
} from "../../services/custos";
import { MESES, formatarMoeda } from "./financeiro";

// A Task 3 (custo bancário e investimentos) consome tudo daqui: tipos, chamadas e rótulos.
export type {
  CartaoPosicao,
  Cartoes,
  CustoBancario,
  Divida,
  Dividas,
  GastoDeCartao,
  Investimentos,
  LinhaBancaria,
  PosicaoInvestimento,
  SaldoDiario,
} from "../../services/custos";
export {
  fetchCartoes,
  fetchCustoBancario,
  fetchDivida,
  fetchInvestimentos,
} from "../../services/custos";

/** Moeda, ou "—" quando não há valor. */
export function moedaOuTraco(v: number | null): string {
  return v === null ? "—" : formatarMoeda(v);
}

const ROTULO_DA_ORIGEM: Record<string, string> = {
  pluggy: "Banco (Pluggy)",
  tiny_parcelamento: "Parcelamento no Tiny",
  extrato_giro: "Giro pelo extrato",
};

export function rotuloDaOrigem(origem: string): string {
  return ROTULO_DA_ORIGEM[origem] ?? origem;
}

/** Os tipos de custo bancário, na ordem em que as colunas aparecem. */
export const TIPOS_DE_CUSTO = [
  "tarifa_conta",
  "tarifa_cartao",
  "juros",
  "iof",
  "iof_cartao",
] as const;

const ROTULO_DO_TIPO_DE_CUSTO: Record<string, string> = {
  tarifa_conta: "Tarifa da conta",
  tarifa_cartao: "Tarifa do cartão",
  juros: "Juros",
  iof: "IOF",
  iof_cartao: "IOF do cartão",
};

export function rotuloDoTipoDeCusto(tipo: string): string {
  return ROTULO_DO_TIPO_DE_CUSTO[tipo] ?? tipo;
}

/** "103% CDI"; sem taxa ou sem indexador, "—". */
export function taxaLegivel(taxa: number | null, tipo: string | null): string {
  if (taxa === null || !tipo) return "—";
  return `${taxa.toLocaleString("pt-BR")}% ${tipo}`;
}

/** "2026-11-01" -> "Nov/26", sem passar por Date. */
export function rotuloDoMesCurto(mes: string): string {
  const [ano, m] = mes.split("-");
  return `${MESES[Number(m) - 1]}/${ano.slice(2)}`;
}

function somaOuNulo(valores: (number | null)[]): number | null {
  const presentes = valores.filter((v): v is number => v !== null);
  return presentes.length === 0 ? null : presentes.reduce((t, v) => t + v, 0);
}

/** O mês de `agora` em Brasília, como "2026-12-01". */
export function mesCorrente(agora: Date): string {
  const hoje = new Intl.DateTimeFormat("en-CA", {
    timeZone: "America/Sao_Paulo",
    year: "numeric",
    month: "2-digit",
  }).format(agora); // "2026-12"
  return `${hoje.slice(0, 7)}-01`;
}

/** Os 12 meses mais recentes do custo bancário (o corrente incluso), do mais novo ao mais antigo. */
export function mesesDaTabelaDeCusto(linhas: Pick<LinhaBancaria, "mes">[]) {
  return [...new Set(linhas.map((l) => l.mes))].sort().reverse().slice(0, 12);
}

export interface FaixaDeNumeros {
  investimentos: number | null;
  giroPeloExtrato: number | null;
  cartoesUsado: number | null;
  cartoesLimite: number | null;
  custoBancario12m: number | null;
}

/** Os números da faixa de cima; cada um nulo quando não há dado para somar. */
export function faixaDeNumeros(
  dados: {
    investimentos: Pick<PosicaoInvestimento, "saldo">[];
    dividas: Pick<Divida, "origem" | "saldo">[];
    cartoes: Pick<CartaoPosicao, "usado" | "limite">[];
    custos: Pick<LinhaBancaria, "mes" | "valor">[];
  },
  agora: Date = new Date(),
): FaixaDeNumeros {
  // Só meses fechados: o corrente ainda está em andamento.
  const corrente = mesCorrente(agora);
  const ultimosMeses = [...new Set(dados.custos.map((c) => c.mes))]
    .filter((m) => m < corrente)
    .sort()
    .slice(-12);
  return {
    investimentos: somaOuNulo(dados.investimentos.map((i) => i.saldo)),
    giroPeloExtrato: somaOuNulo(
      dados.dividas
        .filter((d) => d.origem === "extrato_giro")
        .map((d) => d.saldo),
    ),
    cartoesUsado: somaOuNulo(dados.cartoes.map((c) => c.usado)),
    cartoesLimite: somaOuNulo(dados.cartoes.map((c) => c.limite)),
    custoBancario12m: somaOuNulo(
      dados.custos
        .filter((c) => ultimosMeses.includes(c.mes))
        .map((c) => c.valor),
    ),
  };
}

/** Os 6 meses mais recentes dos gastos, do mais novo ao mais antigo. */
export function ultimosSeisMeses(gastos: GastoDeCartao[]): string[] {
  return [...new Set(gastos.map((g) => g.mes))].sort().reverse().slice(0, 6);
}

/** Nome do cartão na tabela: o nome, ou o banco quando falta. */
export function nomeDoCartao(
  g: Pick<GastoDeCartao, "cartao" | "banco" | "conta_id">,
): string {
  return g.cartao ?? g.banco ?? g.conta_id;
}

/**
 * O mês mais recente já encerrado (anterior ao mês de `agora`, em Brasília);
 * se todos forem do mês corrente, o mais recente que houver.
 */
export function mesCompletoMaisRecente(
  gastos: GastoDeCartao[],
  agora: Date,
): string | null {
  const meses = [...new Set(gastos.map((g) => g.mes))].sort().reverse();
  if (meses.length === 0) return null;
  const corrente = mesCorrente(agora);
  return meses.find((m) => m < corrente) ?? meses[0];
}

export interface CategoriaDoMes {
  categoria: string;
  valor: number;
  maiorEstabelecimento: string | null;
}

/** Categoria como aparece na tela: `sem_categoria` (do dbt) vira "Sem categoria". */
export function rotuloDaCategoria(categoria: string | null): string {
  return categoria === null || categoria === "sem_categoria"
    ? "Sem categoria"
    : categoria;
}

/**
 * As 5 maiores categorias do mês (somando os cartões). O maior estabelecimento
 * vem da linha cartão × categoria de maior valor, não da maior compra.
 */
export function maioresCategorias(
  gastos: GastoDeCartao[],
  mes: string,
): CategoriaDoMes[] {
  const porCategoria = new Map<
    string,
    { valor: number; maior: number; estab: string | null }
  >();
  for (const g of gastos.filter((x) => x.mes === mes)) {
    const chave = rotuloDaCategoria(g.categoria_pluggy);
    const atual = porCategoria.get(chave) ?? {
      valor: 0,
      maior: -Infinity,
      estab: null,
    };
    atual.valor += g.valor;
    if (g.valor > atual.maior && g.maior_estabelecimento) {
      atual.maior = g.valor;
      atual.estab = g.maior_estabelecimento;
    }
    porCategoria.set(chave, atual);
  }
  return [...porCategoria.entries()]
    .map(([categoria, v]) => ({
      categoria,
      valor: v.valor,
      maiorEstabelecimento: v.estab,
    }))
    .sort((a, b) => b.valor - a.valor)
    .slice(0, 5);
}
