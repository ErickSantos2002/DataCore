import { formatarDinheiro } from "../../lib/dinheiro";
import {
  REGRAS_PADRAO,
  type Degrau,
  type RegrasDeServico,
} from "./regrasDeComissao";

/**
 * A comissão da equipe de serviço, sem React.
 *
 * É um modelo completamente diferente do de vendas: não há comissão por
 * pessoa nem por venda. O faturamento de serviços do mês cai numa escada de
 * metas que produz **um valor de referência**, e cada pessoa recebe uma
 * fração dele conforme o papel.
 *
 * A regra foi lida das fórmulas da planilha de fechamento — não existe em
 * lugar nenhum além dela.
 */

/**
 * A escada, em ordem decrescente: vale o primeiro degrau que o faturamento
 * alcança.
 *
 * Escrever os degraus como dados, e não como corrente de `if` aninhado, é o
 * que fecha os buracos: com `if` encadeado, cada degrau precisava repetir o
 * limite do vizinho, e foi de uma dessas repetições — `>125000` de um lado e
 * `>=125000` do outro — que nasceram os três valores que pagavam zero.
 *
 * Os dois degraus de baixo abrem em "acima de", e não "a partir de", porque é
 * o que a planilha faz e não é engano: 100.000 exatos ainda são o prêmio fixo
 * de 250, e 80.000 exatos ainda não pagam nada.
 */
// Os degraus padrão estão em `REGRAS_PADRAO.servico` (regrasDeComissao.ts).
// Neles, entre 100.000 e 125.000 paga só o percentual, sem prêmio; e o degrau
// de entrada é o único que NÃO paga percentual — prêmio fixo. Por isso 100.000
// paga 250 e 100.000,01 dá o salto para 1.000.
const PADRAO = REGRAS_PADRAO.servico;

function alcanca(faturamento: number, degrau: Degrau): boolean {
  return degrau.piso_inclusivo
    ? faturamento >= degrau.piso
    : faturamento > degrau.piso;
}

/** A fração do faturamento de serviços que entra nos degraus com percentual. */
export const PERCENTUAL_DE_SERVICO = PADRAO.percentual;

/**
 * O degrau em que um faturamento cai, ou `undefined` abaixo do primeiro.
 *
 * Vale o MAIOR degrau alcançado. Ordena aqui, e não confia na ordem gravada:
 * quem edita a escada na aba Regras pode acrescentar um degrau no fim.
 */
function degrauDe(
  faturamentoDeServicos: number,
  regras: RegrasDeServico,
): Degrau | undefined {
  return [...regras.degraus]
    .sort((a, b) => b.piso - a.piso)
    .find((candidato) => alcanca(faturamentoDeServicos, candidato));
}

/** "1%", "1,5%" — o percentual da escada como a pessoa lê. */
function percentualEscrito(fracao: number): string {
  return `${(fracao * 100).toLocaleString("pt-BR", { maximumFractionDigits: 2 })}%`;
}

/**
 * O degrau em palavras, para a tela dizer POR QUE o valor é aquele.
 *
 * Sem isso, quem confere o fechamento vê um número e não tem como saber se a
 * meta batida foi a de 150 mil ou a de 200 mil — que diferem em R$ 500.
 */
export function descricaoDoDegrau(
  faturamentoDeServicos: number,
  regras: RegrasDeServico = PADRAO,
): string {
  const degrau = degrauDe(faturamentoDeServicos, regras);
  if (!degrau) return "nenhum — abaixo da primeira meta";
  if (!degrau.com_percentual) return `${formatarDinheiro(degrau.premio)} fixo`;
  const pct = percentualEscrito(regras.percentual);
  if (degrau.premio === 0) return `${pct} do faturamento`;
  return `${pct} + ${formatarDinheiro(degrau.premio)}`;
}

/**
 * O valor de referência do mês, a partir do faturamento de serviços.
 *
 * ⚠️ Difere da planilha em três pontos, de propósito e com autorização: lá,
 * faturamento **exatamente** 125.000, 150.000 ou 175.000 pagava **zero**,
 * porque um degrau abria com `>` e o seguinte fechava com `>=` e o valor
 * exato escapava dos dois. Aqui cada degrau abre no próprio valor.
 */
export function comissaoBaseDeServico(
  faturamentoDeServicos: number,
  regras: RegrasDeServico = PADRAO,
): number {
  const degrau = degrauDe(faturamentoDeServicos, regras);
  if (!degrau) return 0;
  return (
    degrau.premio +
    (degrau.com_percentual ? faturamentoDeServicos * regras.percentual : 0)
  );
}

export interface PessoaDeServico {
  id: string;
  nome: string;
  /** Fração do valor de referência que o papel recebe — 1 é 100%. */
  percentual: number;
}

/**
 * Os três papéis da equipe de serviço, com o percentual de cada um.
 *
 * O percentual é a REGRA e vem preenchido; o nome é a PESSOA e fica em
 * branco, para o Financeiro escrever quem ocupou o papel no mês. Guardar
 * nome de funcionário no código seria dado de remuneração versionado — e
 * quem ocupa o papel muda sem que ninguém queira mexer em código para isso.
 */
export function equipeDasRegras(
  regras: RegrasDeServico = PADRAO,
): PessoaDeServico[] {
  return regras.percentuais_dos_papeis.map((percentual, i) => ({
    id: `papel-${i + 1}`,
    nome: "",
    percentual,
  }));
}

export const EQUIPE_PADRAO: PessoaDeServico[] = equipeDasRegras();

export interface LinhaDeServico extends PessoaDeServico {
  valor: number;
}

export interface FechamentoDeServico {
  /** O valor de referência da escada. NÃO é o que sai do caixa. */
  base: number;
  /** O degrau em palavras — "1% + R$ 1.000,00". */
  descricaoDoDegrau: string;
  linhas: LinhaDeServico[];
  totalAPagar: number;
}

/**
 * O fechamento de serviço do mês.
 *
 * `base` e `totalAPagar` são números diferentes e é importante que sejam: os
 * percentuais dos papéis somam 225%, então a base é uma referência
 * multiplicada por pessoa, e não um bolo repartido entre elas. Ler a base
 * como o custo do mês subestima o pagamento em mais da metade.
 */
export function calcularComissaoDeServico(
  faturamentoDeServicos: number,
  equipe: PessoaDeServico[],
  regras: RegrasDeServico = PADRAO,
): FechamentoDeServico {
  const base = comissaoBaseDeServico(faturamentoDeServicos, regras);
  const linhas = equipe.map((pessoa) => ({
    ...pessoa,
    valor: base * pessoa.percentual,
  }));
  return {
    base,
    descricaoDoDegrau: descricaoDoDegrau(faturamentoDeServicos, regras),
    linhas,
    totalAPagar: linhas.reduce((soma, linha) => soma + linha.valor, 0),
  };
}
