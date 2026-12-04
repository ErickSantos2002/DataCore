import { describe, expect, it } from "vitest";

import {
  deFormulario,
  fracaoParaTexto,
  mascaraDePercentual,
  paraFormulario,
  textoParaFracao,
} from "./formularioDeRegras";
import { REGRAS_PADRAO, problemasDasRegras } from "./regrasDeComissao";

describe("formulário das regras — ida e volta", () => {
  it("as regras padrão vão ao formulário e voltam iguais", () => {
    // Se a volta não bater com a ida, gravar sem mexer em nada mudaria a
    // regra — e um percentual multiplicado por cem paga cem vezes mais.
    expect(deFormulario(paraFormulario(REGRAS_PADRAO))).toEqual(REGRAS_PADRAO);
  });

  it("percentual é escrito em pontos e guardado como fração", () => {
    expect(fracaoParaTexto(0.0075)).toBe("0,75");
    expect(fracaoParaTexto(0.0125)).toBe("1,25");
    expect(textoParaFracao("0,75")).toBe(0.0075);
    expect(textoParaFracao("1,5")).toBe(0.015);
    expect(textoParaFracao("100")).toBe(1);
  });

  it("dinheiro aparece com ponto de milhar e volta sem dividir por mil", () => {
    const form = paraFormulario(REGRAS_PADRAO);
    expect(form.rateio_minimo_equipe).toBe("500.000");
    expect(
      deFormulario({ ...form, rateio_minimo_vendedor: "80.000" }).vendas
        .rateio_minimo_vendedor,
    ).toBe(80_000);
  });

  it("o campo de percentual aceita só dígitos e uma vírgula", () => {
    expect(mascaraDePercentual("1,2,5%a")).toBe("1,25");
  });
});

describe("conferência das regras antes de gravar", () => {
  it("as padrão passam", () => {
    expect(problemasDasRegras(REGRAS_PADRAO)).toEqual([]);
  });

  it("acusa faixa fora de ordem e alíquota que não começa em zero", () => {
    const regras = structuredClone(REGRAS_PADRAO);
    regras.vendas.faixas_inbound.reverse();
    regras.vendas.faixas_recompra.shift();
    const problemas = problemasDasRegras(regras);
    expect(
      problemas.some((p) => p.includes("inbound") && p.includes("crescente")),
    ).toBe(true);
    expect(
      problemas.some((p) => p.includes("recompra") && p.includes("zero")),
    ).toBe(true);
  });

  it("acusa dois degraus de serviço com a mesma meta", () => {
    const regras = structuredClone(REGRAS_PADRAO);
    regras.servico.degraus.push({ ...regras.servico.degraus[0] });
    expect(problemasDasRegras(regras)).toContain(
      "Escada de serviço: dois degraus com o mesmo piso.",
    );
  });
});
