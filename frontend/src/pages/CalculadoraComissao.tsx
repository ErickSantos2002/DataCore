import React from "react";

import { Card } from "../design-system/ui";
import AbaComissao from "./financeiro/AbaComissao";

/**
 * Calculadora de Comissão — página própria desde 2026-12-03.
 *
 * Morava como aba do Gerenciamento Financeiro, que é liberado só para pessoas
 * nomeadas. Quem fecha a comissão é o time Financeiro, e é só desta tela que
 * ele precisa: tirá-la de lá dá acesso ao papel `financeiro` sem abrir o resto
 * do Gerenciamento.
 *
 * A calculadora não consulta a API — tudo é digitado e nada é gravado —, então
 * a página não monta provider nenhum.
 */
const CalculadoraComissao: React.FC = () => (
  <div className="min-h-screen bg-surface-base p-6 transition-colors md:h-full md:min-h-0">
    <div className="flex flex-col gap-4">
      <Card padding="lg">
        <h1 className="text-3xl font-bold text-conteudo-heading">
          Calculadora de Comissão
        </h1>
        <p className="mt-1 text-sm text-conteudo-muted">
          Fechamento do mês de vendas e serviços, digitado à mão
        </p>
      </Card>
      <AbaComissao />
    </div>
  </div>
);

export default CalculadoraComissao;
