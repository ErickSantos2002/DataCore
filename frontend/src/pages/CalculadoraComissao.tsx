import React, { useEffect, useState } from "react";

import {
  Alert,
  Card,
  Spinner,
  Tabs,
  TabsList,
  TabsTrigger,
} from "../design-system/ui";
import {
  fetchRegrasDeComissao,
  type RegrasVigentesAPI,
} from "../services/comissao";
import AbaComissao from "./financeiro/AbaComissao";
import { AbaRegras } from "./financeiro/AbaRegras";
import { REGRAS_PADRAO } from "./financeiro/regrasDeComissao";

/**
 * Calculadora de Comissão — página própria desde 2026-12-03.
 *
 * Morava como aba do Gerenciamento Financeiro, que é liberado só para pessoas
 * nomeadas. Quem fecha a comissão é o time Financeiro, e é só desta tela que
 * ele precisa: tirá-la de lá dá acesso ao papel `financeiro` sem abrir o resto
 * do Gerenciamento.
 *
 * Duas abas: "Cálculo" (o fechamento do mês) e "Regras" (alíquotas, bônus,
 * rateio e escada de serviço, gravadas no banco desde 2026-12-04). As regras
 * moram aqui, e não em cada aba, porque gravar na aba Regras tem de mudar o
 * cálculo na hora.
 *
 * As abas NÃO usam o `TabsContent`: ele desmonta a aba escondida, e ir
 * conferir uma regra apagaria o fechamento que a pessoa estava ajustando à
 * mão. As duas ficam montadas, e a escondida só some da tela.
 */
const CalculadoraComissao: React.FC = () => {
  const [aba, setAba] = useState("calculo");
  const [vigentes, setVigentes] = useState<RegrasVigentesAPI | null>(null);
  const [erro, setErro] = useState<string | null>(null);

  useEffect(() => {
    fetchRegrasDeComissao().then(setVigentes, (falha) => {
      console.error("Erro ao buscar as regras de comissão:", falha);
      // Sem as regras gravadas, calcula com as padrão e avisa: melhor que tela
      // travada no dia do fechamento — mas o aviso é obrigatório, porque o
      // valor pode diferir do que as regras vigentes dariam.
      setVigentes({
        regras: REGRAS_PADRAO,
        alterado_em: null,
        alterado_por: null,
        padrao: true,
      });
      setErro(
        "Não foi possível buscar as regras gravadas. O cálculo está usando as regras padrão, que podem ser diferentes das vigentes.",
      );
    });
  }, []);

  return (
    <div className="min-h-screen bg-surface-base p-6 transition-colors md:h-full md:min-h-0">
      <Tabs value={aba} onChange={setAba} className="flex flex-col gap-4">
        <Card padding="lg">
          <h1 className="text-3xl font-bold text-conteudo-heading">
            Calculadora de Comissão
          </h1>
          <p className="mt-1 text-sm text-conteudo-muted">
            Fechamento do mês de vendas e serviços
          </p>
          <TabsList className="mt-4">
            <TabsTrigger value="calculo">Cálculo</TabsTrigger>
            <TabsTrigger value="regras">Regras</TabsTrigger>
          </TabsList>
        </Card>

        {erro && (
          <Alert variant="danger" title="Regras não carregaram">
            {erro}
          </Alert>
        )}

        {!vigentes ? (
          <div className="flex items-center gap-3 p-6 text-conteudo-muted">
            <Spinner size="sm" />
            <span>Carregando as regras...</span>
          </div>
        ) : (
          <>
            <div role="tabpanel" hidden={aba !== "calculo"}>
              <AbaComissao regras={vigentes.regras} />
            </div>
            <div role="tabpanel" hidden={aba !== "regras"}>
              <AbaRegras
                vigentes={vigentes}
                onSalvo={(novas) => {
                  setVigentes(novas);
                  setErro(null);
                }}
              />
            </div>
          </>
        )}
      </Tabs>
    </div>
  );
};

export default CalculadoraComissao;
