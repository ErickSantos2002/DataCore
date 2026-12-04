/**
 * A comissão dos vendedores, sem React.
 *
 * Regra do sistema de comissionamento do 2º quadrimestre: cada canal de venda
 * tem a sua alíquota, a faixa sai do total do vendedor no mês, e sobre isso
 * entram o bônus por desempenho e o rateio de 1% — que é um piso, não um
 * acréscimo, e só vale para quem faturou ao menos
 * `FATURAMENTO_MINIMO_DO_VENDEDOR` no mês.
 *
 * Tudo o que decide dinheiro mora aqui, fora do componente, porque é a parte
 * que precisa ser conferida número a número contra o fechamento que o
 * Financeiro já fez na planilha.
 */

import { converterParaNumero } from "../../lib/dinheiro";
import {
  REGRAS_PADRAO,
  valorDaFaixa,
  type RegrasDeVendas,
} from "./regrasDeComissao";

/**
 * As regras vêm do banco desde 04/12/2026 (aba "Regras" da tela). Cada função
 * abaixo recebe as regras como último parâmetro e, sem ele, usa
 * `REGRAS_PADRAO.vendas` — as que estavam escritas aqui. As constantes logo
 * abaixo são esse padrão, mantidas para quem as importava.
 */
const PADRAO = REGRAS_PADRAO.vendas;

/** Os três canais de venda, cada um com a sua regra de alíquota. */
export type CanalDeVenda = "inbound" | "recompra" | "outbound";

/** Prospecção da origem: maior esforço, maior alíquota, e fixa. */
export const ALIQUOTA_OUTBOUND = PADRAO.aliquota_outbound;

/** Adicional do Inbound Plus, sobre a parcela negociada. Ainda inativo. */
export const ADICIONAL_INBOUND_PLUS = PADRAO.adicional_inbound_plus;

/** Prêmio por recompra ativada proativamente. Ainda inativo. */
export const PREMIO_POR_RECOMPRA_ATIVA = PADRAO.premio_recompra_ativa;

/** A fração do faturamento da equipe de vendas que vira piso de comissão. */
export const FRACAO_DO_RATEIO = PADRAO.rateio_percentual;

/**
 * Abaixo deste faturamento da equipe de vendas no mês não há rateio: o piso
 * só existe quando o mês foi bom para todos. Exatamente 500 mil já conta.
 */
export const FATURAMENTO_MINIMO_DO_RATEIO = PADRAO.rateio_minimo_equipe;

/**
 * O vendedor só entra no rateio se o total dele no mês (os três canais) for
 * ao menos 75 mil; abaixo disso recebe só a própria comissão e o bônus.
 * Regra de 03/12/2026. Exatamente 75 mil já conta.
 */
export const FATURAMENTO_MINIMO_DO_VENDEDOR = PADRAO.rateio_minimo_vendedor;

/**
 * Os dois incentivos existem na regra publicada mas ainda não foram
 * confirmados: ninguém sabe ao certo o que conta como "negociação extra" nem
 * o que caracteriza uma recompra ativada. A conta está pronta e testada; o
 * que esta constante decide é se ela entra no valor a pagar.
 *
 * Ligar é trocar `false` por `true` — e conferir os dois testes que hoje
 * afirmam que os campos não mudam nada.
 */
export const INCENTIVOS_ATIVOS = PADRAO.incentivos_ativos;

export interface FaturamentoDoVendedor {
  id: string;
  nome: string;
  /** Leads vindos do marketing. */
  inbound: number;
  /** Clientes que já compraram antes. */
  recompra: number;
  /** Clientes minerados desde a origem. */
  outbound: number;
  /** Parcela do inbound com negociação extra. Inativo por ora. */
  inboundPlus: number;
  /** Quantas recompras foram ativadas proativamente. Inativo por ora. */
  recomprasAtivas: number;
}

export function vendedorVazio(id: string): FaturamentoDoVendedor {
  return {
    id,
    nome: "",
    inbound: 0,
    recompra: 0,
    outbound: 0,
    inboundPlus: 0,
    recomprasAtivas: 0,
  };
}

/**
 * A alíquota do inbound sobe em quatro degraus conforme o vendedor fatura
 * mais no mês: 0,75% até 500 mil, 1% até 750 mil, 1,25% até 1 milhão, 1,5%
 * daí para cima.
 */
export function aliquotaDeInbound(
  totalDoVendedor: number,
  regras: RegrasDeVendas = PADRAO,
): number {
  return valorDaFaixa(regras.faixas_inbound, totalDoVendedor);
}

/**
 * A recompra tem só dois degraus e para em 1% — não acompanha o inbound até
 * 1,5%. Vender para quem já é cliente custa menos esforço.
 */
export function aliquotaDeRecompra(
  totalDoVendedor: number,
  regras: RegrasDeVendas = PADRAO,
): number {
  return valorDaFaixa(regras.faixas_recompra, totalDoVendedor);
}

/** As alíquotas dos três canais para um dado total do vendedor. */
export function aliquotasDoVendedor(
  totalDoVendedor: number,
  regras: RegrasDeVendas = PADRAO,
): Record<CanalDeVenda, number> {
  return {
    inbound: aliquotaDeInbound(totalDoVendedor, regras),
    recompra: aliquotaDeRecompra(totalDoVendedor, regras),
    outbound: regras.aliquota_outbound,
  };
}

/**
 * O prêmio fixo por faixa de faturamento do mês.
 *
 * Abaixo de 200 mil não há bônus — é o piso de entrada da regra.
 */
export function bonusPorDesempenho(
  totalDoVendedor: number,
  regras: RegrasDeVendas = PADRAO,
): number {
  return valorDaFaixa(regras.faixas_bonus, totalDoVendedor);
}

/**
 * O mínimo garantido: 1% do faturamento da equipe de vendas dividido
 * igualmente entre TODOS os vendedores da lista — desde que esse faturamento
 * tenha alcançado `FATURAMENTO_MINIMO_DO_RATEIO` no mês; abaixo disso, é zero.
 *
 * ⚠️ Divide pela lista inteira, e não só por quem vai receber. Quem não
 * alcança `FATURAMENTO_MINIMO_DO_VENDEDOR` perde a própria parte, mas a parte
 * dele NÃO é redistribuída. Dividir só entre os que recebem (como esteve no
 * ar por algumas horas em 03/12/2026) inflava o piso de quem bateu 75 mil:
 * com um só vendedor qualificado, ele levava o 1% inteiro.
 */
export function rateioPorVendedor(
  faturamentoTotal: number,
  quantidadeDeVendedores: number,
  regras: RegrasDeVendas = PADRAO,
): number {
  if (quantidadeDeVendedores <= 0) return 0;
  if (faturamentoTotal < regras.rateio_minimo_equipe) return 0;
  return (faturamentoTotal * regras.rateio_percentual) / quantidadeDeVendedores;
}

/** Se o total do vendedor no mês o coloca no rateio. */
export function entraNoRateio(
  totalDoVendedor: number,
  regras: RegrasDeVendas = PADRAO,
): boolean {
  return totalDoVendedor >= regras.rateio_minimo_vendedor;
}

export interface ComissaoDoVendedor {
  id: string;
  nome: string;
  /** Soma dos três canais — é ela que decide a faixa. */
  total: number;
  aliquotas: Record<CanalDeVenda, number>;
  comissao: number;
  bonus: number;
  /** O piso desta linha: o rateio do mês, ou zero para quem ficou fora dele. */
  rateio: number;
  /** Se o total do mês alcançou o mínimo para entrar no rateio. */
  noRateio: boolean;
  /** O maior entre comissão + bônus e o rateio. */
  recebe: number;
  /** Verdadeiro quando foi o piso que valeu, e não o esforço do mês. */
  peloRateio: boolean;
}

export interface FechamentoDeComissao {
  linhas: ComissaoDoVendedor[];
  /** O piso, igual para todos os que entram no rateio. */
  rateio: number;
  /** Quantos vendedores alcançaram o mínimo e recebem o piso. */
  quantidadeNoRateio: number;
  totalAPagar: number;
}

export interface OpcoesDoCalculo {
  /** Sobrescreve `regras.incentivos_ativos`; existe para o teste dos incentivos. */
  incentivosAtivos?: boolean;
  /** As regras vigentes; sem elas, `REGRAS_PADRAO.vendas`. */
  regras?: RegrasDeVendas;
}

/**
 * O fechamento do mês: uma linha por vendedor e o total a pagar.
 *
 * O `recebe` é `max(comissão + bônus, rateio)`, e não a soma dos dois: o
 * rateio é piso, não acréscimo. Somá-lo pagaria duas vezes a quem já bateu
 * meta.
 */
export function calcularComissoes(
  vendedores: FaturamentoDoVendedor[],
  faturamentoTotal: number,
  opcoes: OpcoesDoCalculo = {},
): FechamentoDeComissao {
  const regras = opcoes.regras ?? PADRAO;
  const incentivos = opcoes.incentivosAtivos ?? regras.incentivos_ativos;
  const totalDe = (v: FaturamentoDoVendedor) =>
    v.inbound + v.recompra + v.outbound;
  const quantidadeNoRateio = vendedores.filter((v) =>
    entraNoRateio(totalDe(v), regras),
  ).length;
  // O divisor é a lista inteira; `quantidadeNoRateio` só diz quem recebe.
  const rateio = rateioPorVendedor(faturamentoTotal, vendedores.length, regras);

  const linhas = vendedores.map((vendedor) => {
    const total = totalDe(vendedor);
    const noRateio = entraNoRateio(total, regras);
    const piso = noRateio ? rateio : 0;
    const aliquotas = aliquotasDoVendedor(total, regras);

    const comissao =
      vendedor.inbound * aliquotas.inbound +
      vendedor.recompra * aliquotas.recompra +
      vendedor.outbound * aliquotas.outbound +
      // O adicional do Plus incide só sobre a parcela negociada, nunca sobre
      // o inbound inteiro.
      (incentivos ? vendedor.inboundPlus * regras.adicional_inbound_plus : 0);

    const bonus =
      bonusPorDesempenho(total, regras) +
      (incentivos
        ? vendedor.recomprasAtivas * regras.premio_recompra_ativa
        : 0);

    const ganho = comissao + bonus;

    return {
      id: vendedor.id,
      nome: vendedor.nome,
      total,
      aliquotas,
      comissao,
      bonus,
      rateio: piso,
      noRateio,
      recebe: Math.max(ganho, piso),
      peloRateio: piso > ganho,
    };
  });

  return {
    linhas,
    rateio,
    quantidadeNoRateio,
    totalAPagar: linhas.reduce((soma, linha) => soma + linha.recebe, 0),
  };
}

/**
 * O vendedor como a tela o guarda: tudo texto, do jeito que foi digitado.
 *
 * A máscara de dinheiro escreve ponto de milhar enquanto se digita, e é por
 * isso que a leitura precisa ser a do `src/lib/dinheiro.ts` — um parse que
 * trate `1.234.567` como decimal entrega a conta dividida por mil, que é o
 * defeito que o Centro de Custo carrega até hoje.
 */
export interface VendedorDigitado {
  id: string;
  nome: string;
  inbound: string;
  recompra: string;
  outbound: string;
  inboundPlus: string;
  recomprasAtivas: string;
  /**
   * Valor das notas do vendedor no mês que ainda não têm canal marcado. Só
   * informa — não entra na conta até alguém distribuir nos três canais (à mão
   * aqui, ou marcando o tipo da nota na tela de Vendedores e recarregando).
   */
  semCanal?: number;
  notasSemCanal?: number;
}

export function vendedorDigitadoVazio(id: string): VendedorDigitado {
  return {
    id,
    nome: "",
    inbound: "",
    recompra: "",
    outbound: "",
    inboundPlus: "",
    recomprasAtivas: "",
  };
}

/** Do que foi digitado para o que a conta usa. */
export function lerVendedorDigitado(
  digitado: VendedorDigitado,
): FaturamentoDoVendedor {
  return {
    id: digitado.id,
    nome: digitado.nome,
    inbound: converterParaNumero(digitado.inbound),
    recompra: converterParaNumero(digitado.recompra),
    outbound: converterParaNumero(digitado.outbound),
    inboundPlus: converterParaNumero(digitado.inboundPlus),
    // Contagem, não dinheiro: cinco recompras ativadas são 5, e nunca 5,00.
    recomprasAtivas: parseInt(digitado.recomprasAtivas, 10) || 0,
  };
}
