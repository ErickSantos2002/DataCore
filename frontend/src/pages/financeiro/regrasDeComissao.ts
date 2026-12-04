/**
 * As regras da Calculadora de Comissão — o formato e o padrão.
 *
 * Desde 04/12/2026 elas moram no banco (`operacao.regras_comissao`) e são
 * editadas pela aba "Regras" da tela, por admin e financeiro. O formato é o
 * mesmo do backend (`app/core/regras_comissao.py`), com os mesmos nomes de
 * campo: mudou lá, muda aqui.
 *
 * Percentuais são frações (0,01 = 1%). `REGRAS_PADRAO` são as regras que
 * estavam escritas no código até 04/12/2026; valem enquanto ninguém gravar
 * nada, e enquanto a busca das regras não volta.
 */

/** Vale a partir de `a_partir_de` (inclusive): a última faixa alcançada vale. */
export interface Faixa {
  a_partir_de: number;
  valor: number;
}

export interface Degrau {
  piso: number;
  /** `true`: o próprio piso já conta; `false`: só "acima de". */
  piso_inclusivo: boolean;
  premio: number;
  /** Se soma também o percentual do faturamento de serviços. */
  com_percentual: boolean;
}

export interface RegrasDeVendas {
  faixas_inbound: Faixa[];
  faixas_recompra: Faixa[];
  aliquota_outbound: number;
  faixas_bonus: Faixa[];
  rateio_percentual: number;
  rateio_minimo_equipe: number;
  rateio_minimo_vendedor: number;
  adicional_inbound_plus: number;
  premio_recompra_ativa: number;
  incentivos_ativos: boolean;
}

export interface RegrasDeServico {
  degraus: Degrau[];
  percentual: number;
  /** Os percentuais dos papéis (1 = 100%), na ordem das linhas da tela. */
  percentuais_dos_papeis: number[];
}

export interface RegrasDeComissao {
  vendas: RegrasDeVendas;
  servico: RegrasDeServico;
}

export const REGRAS_PADRAO: RegrasDeComissao = {
  vendas: {
    faixas_inbound: [
      { a_partir_de: 0, valor: 0.0075 },
      { a_partir_de: 500_000, valor: 0.01 },
      { a_partir_de: 750_000, valor: 0.0125 },
      { a_partir_de: 1_000_000, valor: 0.015 },
    ],
    faixas_recompra: [
      { a_partir_de: 0, valor: 0.005 },
      { a_partir_de: 500_000, valor: 0.01 },
    ],
    aliquota_outbound: 0.015,
    faixas_bonus: [
      { a_partir_de: 200_000, valor: 250 },
      { a_partir_de: 400_000, valor: 500 },
      { a_partir_de: 500_000, valor: 750 },
      { a_partir_de: 1_000_000, valor: 1_500 },
    ],
    rateio_percentual: 0.01,
    rateio_minimo_equipe: 500_000,
    rateio_minimo_vendedor: 75_000,
    adicional_inbound_plus: 0.0025,
    premio_recompra_ativa: 100,
    incentivos_ativos: false,
  },
  servico: {
    degraus: [
      {
        piso: 200_000,
        piso_inclusivo: true,
        premio: 1_000,
        com_percentual: true,
      },
      {
        piso: 175_000,
        piso_inclusivo: true,
        premio: 750,
        com_percentual: true,
      },
      {
        piso: 150_000,
        piso_inclusivo: true,
        premio: 500,
        com_percentual: true,
      },
      {
        piso: 125_000,
        piso_inclusivo: true,
        premio: 250,
        com_percentual: true,
      },
      { piso: 100_000, piso_inclusivo: false, premio: 0, com_percentual: true },
      {
        piso: 80_000,
        piso_inclusivo: false,
        premio: 250,
        com_percentual: false,
      },
    ],
    percentual: 0.01,
    percentuais_dos_papeis: [1, 0.75, 0.5],
  },
};

/**
 * O valor da última faixa que o total alcança, ou `semFaixa` abaixo da
 * primeira. As faixas chegam em ordem crescente (o backend recusa outra).
 */
export function valorDaFaixa(
  faixas: Faixa[],
  total: number,
  semFaixa = 0,
): number {
  let valor = semFaixa;
  for (const faixa of faixas) {
    if (total >= faixa.a_partir_de) valor = faixa.valor;
  }
  return valor;
}

/**
 * O que a tela confere antes de gravar — o mesmo que o backend recusa, dito
 * em português para a pessoa saber o que corrigir. Lista vazia: pode gravar.
 */
export function problemasDasRegras(regras: RegrasDeComissao): string[] {
  const problemas: string[] = [];
  const { vendas, servico } = regras;
  const conferir = (nome: string, faixas: Faixa[], doZero: boolean) => {
    if (faixas.length === 0) {
      problemas.push(`${nome}: precisa de ao menos uma faixa.`);
      return;
    }
    const inicios = faixas.map((f) => f.a_partir_de);
    const crescente = inicios.every((v, i) => i === 0 || v > inicios[i - 1]);
    if (!crescente)
      problemas.push(
        `${nome}: as faixas precisam estar em ordem crescente, sem repetir.`,
      );
    if (doZero && inicios[0] !== 0)
      problemas.push(`${nome}: a primeira faixa precisa começar em zero.`);
  };
  conferir("Alíquotas de inbound", vendas.faixas_inbound, true);
  conferir("Alíquotas de recompra", vendas.faixas_recompra, true);
  conferir("Bônus por desempenho", vendas.faixas_bonus, false);
  if (servico.degraus.length === 0)
    problemas.push("Escada de serviço: precisa de ao menos um degrau.");
  const pisos = servico.degraus.map((d) => d.piso);
  if (new Set(pisos).size !== pisos.length)
    problemas.push("Escada de serviço: dois degraus com o mesmo piso.");
  if (servico.percentuais_dos_papeis.length === 0)
    problemas.push("Papéis de serviço: precisa de ao menos um papel.");
  return problemas;
}
