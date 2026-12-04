/**
 * O formulário da aba "Regras" — sem React.
 *
 * Os campos guardam TEXTO, do jeito que a pessoa digita: dinheiro mascarado
 * ("500.000") e percentual em pontos ("0,75" para 0,75%). As regras guardam
 * número, e percentual como fração (0,0075). As duas conversões moram aqui
 * para a ida e a volta serem testadas juntas — um percentual que volta
 * multiplicado por cem paga cem vezes mais.
 */

import { converterParaNumero } from "../../lib/dinheiro";
import type { RegrasDeComissao } from "./regrasDeComissao";

export interface FaixaDoFormulario {
  a_partir_de: string;
  valor: string;
}

export interface DegrauDoFormulario {
  piso: string;
  piso_inclusivo: boolean;
  premio: string;
  com_percentual: boolean;
}

export interface FormularioDeRegras {
  faixas_inbound: FaixaDoFormulario[];
  faixas_recompra: FaixaDoFormulario[];
  aliquota_outbound: string;
  faixas_bonus: FaixaDoFormulario[];
  rateio_percentual: string;
  rateio_minimo_equipe: string;
  rateio_minimo_vendedor: string;
  adicional_inbound_plus: string;
  premio_recompra_ativa: string;
  incentivos_ativos: boolean;
  servico_percentual: string;
  degraus: DegrauDoFormulario[];
  percentuais_dos_papeis: string[];
}

/** 500000 → "500.000"; 1234,5 → "1.234,50". */
export function dinheiroParaTexto(valor: number): string {
  return valor.toLocaleString("pt-BR", {
    minimumFractionDigits: Number.isInteger(valor) ? 0 : 2,
    maximumFractionDigits: 2,
  });
}

/** 0,0075 → "0,75" (pontos percentuais). */
export function fracaoParaTexto(fracao: number): string {
  return (fracao * 100).toLocaleString("pt-BR", {
    maximumFractionDigits: 4,
    useGrouping: false,
  });
}

/** "0,75" → 0,0075. Arredonda o ruído de ponto flutuante da divisão. */
export function textoParaFracao(texto: string): number {
  return Math.round((converterParaNumero(texto) / 100) * 1e8) / 1e8;
}

export function paraFormulario(regras: RegrasDeComissao): FormularioDeRegras {
  const { vendas, servico } = regras;
  const aliquotas = (faixas: { a_partir_de: number; valor: number }[]) =>
    faixas.map((f) => ({
      a_partir_de: dinheiroParaTexto(f.a_partir_de),
      valor: fracaoParaTexto(f.valor),
    }));
  return {
    faixas_inbound: aliquotas(vendas.faixas_inbound),
    faixas_recompra: aliquotas(vendas.faixas_recompra),
    aliquota_outbound: fracaoParaTexto(vendas.aliquota_outbound),
    faixas_bonus: vendas.faixas_bonus.map((f) => ({
      a_partir_de: dinheiroParaTexto(f.a_partir_de),
      valor: dinheiroParaTexto(f.valor),
    })),
    rateio_percentual: fracaoParaTexto(vendas.rateio_percentual),
    rateio_minimo_equipe: dinheiroParaTexto(vendas.rateio_minimo_equipe),
    rateio_minimo_vendedor: dinheiroParaTexto(vendas.rateio_minimo_vendedor),
    adicional_inbound_plus: fracaoParaTexto(vendas.adicional_inbound_plus),
    premio_recompra_ativa: dinheiroParaTexto(vendas.premio_recompra_ativa),
    incentivos_ativos: vendas.incentivos_ativos,
    servico_percentual: fracaoParaTexto(servico.percentual),
    degraus: servico.degraus.map((d) => ({
      piso: dinheiroParaTexto(d.piso),
      piso_inclusivo: d.piso_inclusivo,
      premio: dinheiroParaTexto(d.premio),
      com_percentual: d.com_percentual,
    })),
    percentuais_dos_papeis: servico.percentuais_dos_papeis.map(fracaoParaTexto),
  };
}

export function deFormulario(form: FormularioDeRegras): RegrasDeComissao {
  const dinheiro = converterParaNumero;
  const aliquotas = (faixas: FaixaDoFormulario[]) =>
    faixas.map((f) => ({
      a_partir_de: dinheiro(f.a_partir_de),
      valor: textoParaFracao(f.valor),
    }));
  return {
    vendas: {
      faixas_inbound: aliquotas(form.faixas_inbound),
      faixas_recompra: aliquotas(form.faixas_recompra),
      aliquota_outbound: textoParaFracao(form.aliquota_outbound),
      faixas_bonus: form.faixas_bonus.map((f) => ({
        a_partir_de: dinheiro(f.a_partir_de),
        valor: dinheiro(f.valor),
      })),
      rateio_percentual: textoParaFracao(form.rateio_percentual),
      rateio_minimo_equipe: dinheiro(form.rateio_minimo_equipe),
      rateio_minimo_vendedor: dinheiro(form.rateio_minimo_vendedor),
      adicional_inbound_plus: textoParaFracao(form.adicional_inbound_plus),
      premio_recompra_ativa: dinheiro(form.premio_recompra_ativa),
      incentivos_ativos: form.incentivos_ativos,
    },
    servico: {
      percentual: textoParaFracao(form.servico_percentual),
      degraus: form.degraus.map((d) => ({
        piso: dinheiro(d.piso),
        piso_inclusivo: d.piso_inclusivo,
        premio: dinheiro(d.premio),
        com_percentual: d.com_percentual,
      })),
      percentuais_dos_papeis: form.percentuais_dos_papeis.map(textoParaFracao),
    },
  };
}

/** Só dígitos e uma vírgula — o que um campo de percentual aceita. */
export function mascaraDePercentual(texto: string): string {
  const limpo = texto.replace(/[^\d,]/g, "");
  const [inteiro, ...resto] = limpo.split(",");
  return resto.length ? `${inteiro},${resto.join("")}` : inteiro;
}
