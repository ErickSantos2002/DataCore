import React, { useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";

import {
  Alert,
  Card,
  Spinner,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from "../design-system/ui";
import { useContasPagar } from "../context/ContasPagarContext";
import AbaCentroCusto from "./financeiro/AbaCentroCusto";
import AbaBancos, { type FiltroInicialDoExtrato } from "./financeiro/AbaBancos";
import AbaCaixa from "./financeiro/AbaCaixa";
import AbaCustos from "./financeiro/AbaCustos";
import AbaMeta from "./financeiro/AbaMeta";
import AbaNotasEntrada from "./financeiro/AbaNotasEntrada";
import { AbaBalancete } from "./financeiro/AbaBalancete";
import { AbaVisaoGeral } from "./financeiro/AbaVisaoGeral";
import {
  ANOS,
  alternarAno,
  combinarPorTipo,
  kpisPorAno,
  montarBalancete,
  pontosAcumulados,
  pontosComparativos,
  somaDoAno,
  variacaoMensal,
  type Ano,
  type TipoDeReceita,
} from "./financeiro/financeiro";
import type { AlertaDeSaida } from "../services/caixa";
import { useFaturamento } from "./financeiro/useFaturamento";

/**
 * As abas da tela, na ordem em que aparecem.
 *
 * `valor` é o slug que vai para a URL (`/financeiro?aba=caixa`). É contrato
 * com quem manda link — o Midas, uma mensagem, um favorito —: renomear o
 * rótulo pode, mudar o slug quebra os links já mandados.
 *
 * `usa` diz quais buscas da página a aba lê. Só elas seguram a aba no
 * "Carregando": até 15/12/2026 a página inteira esperava as duas, e quem só
 * queria o Caixa ou o extrato esperava por todas as contas a pagar, que
 * nenhuma das duas lê. Centro de Custo, Notas de Entrada, Bancos, Caixa e
 * Custos e dívida buscam o próprio dado.
 */
const ABAS = [
  { valor: "visao-geral", rotulo: "Visão Geral", usa: ["faturamento"] },
  {
    valor: "balancete",
    rotulo: "Balancete",
    usa: ["faturamento", "contasPagar"],
  },
  { valor: "centro-de-custo", rotulo: "Centro de Custo", usa: [] },
  // A Meta recebe daqui o faturamento do ano anterior.
  { valor: "meta", rotulo: "Meta", usa: ["faturamento"] },
  { valor: "notas-de-entrada", rotulo: "Notas de Entrada", usa: [] },
  { valor: "bancos", rotulo: "Bancos", usa: [] },
  { valor: "caixa", rotulo: "Caixa", usa: [] },
  { valor: "custos", rotulo: "Custos e dívida", usa: [] },
] as const satisfies readonly {
  valor: string;
  rotulo: string;
  usa: readonly ("faturamento" | "contasPagar")[];
}[];

type Aba = (typeof ABAS)[number]["valor"];

/** Sem `aba` na URL, ou com uma que não existe, abre aqui. */
const ABA_PADRAO: Aba = "visao-geral";

function abaDaUrl(valor: string | null): Aba {
  return ABAS.find((aba) => aba.valor === valor)?.valor ?? ABA_PADRAO;
}

/** Os parâmetros do filtro do extrato que viajam na URL da aba Bancos. */
const CAMPOS_DO_FILTRO = ["de", "ate", "busca", "banco"] as const;

function filtroDaUrl(
  parametros: URLSearchParams,
): FiltroInicialDoExtrato | undefined {
  const filtro: FiltroInicialDoExtrato = {};
  for (const campo of CAMPOS_DO_FILTRO) {
    const valor = parametros.get(campo);
    if (valor) filtro[campo] = valor;
  }
  return Object.keys(filtro).length > 0 ? filtro : undefined;
}

/**
 * Gerenciamento Financeiro — a receita da empresa vista de quatro ângulos.
 *
 * A tela é o esqueleto: junta as fontes, guarda o que a pessoa
 * escolheu (aba, anos ligados, tipo de receita, ano do balancete e ano do
 * centro de custo) e entrega cada recorte pronto para a aba correspondente.
 * As contas moram em `financeiro/financeiro.ts`, o desenho nos componentes
 * ao lado.
 *
 * O ano do Centro de Custo é estado DAQUI, e não da aba: sair para o
 * Balancete e voltar não pode devolver a aba de custo ao ano padrão.
 */
const GerenciamentoFinanceiro: React.FC = () => {
  const {
    vendas: vendasPorAnoMes,
    servicos: servicosPorAnoMes,
    notasDeVenda,
    notasDeServico,
    carregando: carregandoFaturamento,
    erro: erroDeFaturamento,
  } = useFaturamento();
  const {
    contas: contasPagar,
    carregando: carregandoPagar,
    erro: erroDePagar,
  } = useContasPagar();
  // As contas a RECEBER saíram daqui em 2026-09-09. Esta tela nunca leu os
  // dados: o provider era montado só para propagar a falha da busca, e a
  // justificativa era que outras telas contavam com as contas em memória —
  // desde o item 9.4, nenhuma conta. Baixar 11,2 MB para talvez mostrar uma
  // tarja não se paga.
  const erroDeReceber: string | null = null;

  /**
   * O que não carregou.
   *
   * Num aviso só, e não um por fonte: quando a API cai, cai para todas, e
   * tarjas vermelhas empilhadas empurrariam a tela inteira para baixo dizendo
   * a mesma coisa três vezes.
   */
  const falhas = [erroDeFaturamento, erroDePagar, erroDeReceber].filter(
    (falha): falha is string => Boolean(falha),
  );

  // A aba e o filtro do extrato moram na URL, e não em estado: assim dá para
  // mandar o link de uma aba ("abra o Caixa") e o "Ver no extrato" vira um
  // link de verdade, que sobrevive a recarregar a página.
  const [parametros, setParametros] = useSearchParams();
  const abaAtiva = abaDaUrl(parametros.get("aba"));
  const filtroDoExtrato =
    abaAtiva === "bancos" ? filtroDaUrl(parametros) : undefined;

  const [anosAtivos, setAnosAtivos] = useState<Set<Ano>>(new Set(ANOS));
  const [tipo, setTipo] = useState<TipoDeReceita>("combinado");
  const [anoBalancete, setAnoBalancete] = useState<number>(2026);
  const [anoCentro, setAnoCentro] = useState(2025);

  /**
   * Troca pela barra de abas: SUBSTITUI a entrada do histórico.
   *
   * Empilhando, o "voltar" do navegador passearia por cada aba clicada antes
   * de sair da página. Trocar de aba é olhar outro pedaço da mesma tela, não
   * navegar. Descarta também o filtro de um "Ver no extrato" anterior: voltar
   * a Bancos pela barra abre o extrato limpo, como antes.
   */
  function trocarDeAba(aba: string) {
    setParametros({ aba: abaDaUrl(aba) }, { replace: true });
  }

  /**
   * "Ver no extrato" de um alerta do Caixa: EMPILHA no histórico.
   *
   * Aqui a pessoa saiu de um alerta para investigá-lo; o "voltar" tem de
   * devolvê-la ao Caixa, onde estava o alerta.
   */
  function verNoExtrato(alerta: AlertaDeSaida) {
    setParametros({
      aba: "bancos",
      de: alerta.data,
      ate: alerta.data,
      ...(alerta.contraparte_nome ? { busca: alerta.contraparte_nome } : {}),
      ...(alerta.banco ? { banco: alerta.banco } : {}),
    });
  }

  const carregando = {
    faturamento: carregandoFaturamento,
    contasPagar: carregandoPagar,
  };
  /** Se a aba já pode desenhar, ou ainda espera alguma busca que ela lê. */
  function abaPronta(valor: Aba): boolean {
    const aba = ABAS.find((a) => a.valor === valor);
    return (aba?.usa ?? []).every((fonte) => !carregando[fonte]);
  }

  const total = useMemo(
    () => combinarPorTipo(tipo, vendasPorAnoMes, servicosPorAnoMes),
    [tipo, vendasPorAnoMes, servicosPorAnoMes],
  );

  const kpis = useMemo(
    () => kpisPorAno(total, notasDeVenda, notasDeServico, tipo),
    [total, notasDeVenda, notasDeServico, tipo],
  );
  const comparativo = useMemo(
    () => pontosComparativos(total, anosAtivos),
    [total, anosAtivos],
  );
  const acumulado = useMemo(
    () => pontosAcumulados(total, anosAtivos),
    [total, anosAtivos],
  );
  const variacao = useMemo(() => variacaoMensal(total), [total]);

  const balancete = useMemo(
    () =>
      montarBalancete(
        vendasPorAnoMes,
        servicosPorAnoMes,
        contasPagar,
        anoBalancete,
      ),
    [vendasPorAnoMes, servicosPorAnoMes, contasPagar, anoBalancete],
  );

  /**
   * O faturamento do ano passado que a aba Meta usa como base de comparação.
   *
   * Sai das séries CRUAS, e não do `total`: se respeitasse o filtro de tipo,
   * o bônus projetado da empresa mudaria conforme o botão que alguém tivesse
   * deixado clicado na Visão Geral.
   */
  const anoAnterior = new Date().getFullYear() - 1;
  const faturamentoAnoAnterior = useMemo(
    () =>
      somaDoAno(vendasPorAnoMes, anoAnterior) +
      somaDoAno(servicosPorAnoMes, anoAnterior),
    [vendasPorAnoMes, servicosPorAnoMes, anoAnterior],
  );

  return (
    <div className="min-h-screen bg-surface-base p-6 transition-colors md:h-full md:min-h-0">
      <Tabs
        value={abaAtiva}
        onChange={trocarDeAba}
        className="flex flex-col gap-4"
      >
        <Card padding="lg">
          <h1 className="text-3xl font-bold text-conteudo-heading">
            Gerenciamento Financeiro
          </h1>
          <p className="mt-1 text-sm text-conteudo-muted">
            Análise comparativa de receitas 2022 · 2023 · 2024 · 2025 · 2026 —
            Vendas e Serviços
          </p>
          <TabsList className="mt-4">
            {ABAS.map(({ valor, rotulo }) => (
              <TabsTrigger key={valor} value={valor}>
                {rotulo}
              </TabsTrigger>
            ))}
          </TabsList>
        </Card>

        {falhas.length > 0 && (
          <Alert variant="danger" title="Parte dos dados não carregou">
            {falhas.length === 1 ? (
              falhas[0]
            ) : (
              <ul className="ml-4 list-disc">
                {falhas.map((falha) => (
                  <li key={falha}>{falha}</li>
                ))}
              </ul>
            )}
          </Alert>
        )}

        <TabsContent value="visao-geral">
          {!abaPronta("visao-geral") ? (
            <Carregando />
          ) : (
            <AbaVisaoGeral
              anosAtivos={anosAtivos}
              onAlternarAno={(ano) =>
                setAnosAtivos((atuais) => alternarAno(atuais, ano))
              }
              tipo={tipo}
              onTipo={setTipo}
              kpis={kpis}
              total={total}
              comparativo={comparativo}
              acumulado={acumulado}
              variacao={variacao}
            />
          )}
        </TabsContent>

        <TabsContent value="balancete">
          {!abaPronta("balancete") ? (
            <Carregando />
          ) : (
            <AbaBalancete
              ano={anoBalancete}
              onAno={setAnoBalancete}
              balancete={balancete}
            />
          )}
        </TabsContent>

        <TabsContent value="centro-de-custo">
          <AbaCentroCusto anoCentro={anoCentro} setAnoCentro={setAnoCentro} />
        </TabsContent>

        <TabsContent value="meta">
          {!abaPronta("meta") ? (
            <Carregando />
          ) : (
            <AbaMeta
              faturamentoAnoAnterior={faturamentoAnoAnterior}
              anoAnterior={anoAnterior}
            />
          )}
        </TabsContent>

        <TabsContent value="notas-de-entrada">
          <AbaNotasEntrada />
        </TabsContent>

        <TabsContent value="bancos">
          {/* O filtro só vale na montagem do extrato; a `key` remonta a aba
              quando o link traz um filtro diferente do que está na tela. */}
          <AbaBancos
            key={JSON.stringify(filtroDoExtrato ?? null)}
            filtroInicial={filtroDoExtrato}
          />
        </TabsContent>

        <TabsContent value="caixa">
          <AbaCaixa onVerNoExtrato={verNoExtrato} />
        </TabsContent>

        <TabsContent value="custos">
          <AbaCustos />
        </TabsContent>
      </Tabs>
    </div>
  );
};

/**
 * O carregamento de uma aba que espera o faturamento ou as contas a pagar.
 *
 * Mora dentro da aba, e não no lugar da página: a barra de abas fica de pé, e
 * quem não quer esperar vai para o Caixa ou o extrato, que não dependem disso.
 */
function Carregando() {
  return (
    <div className="flex flex-col items-center justify-center gap-4 px-6 py-16 text-conteudo-muted">
      <Spinner size="lg" />
      <p>Carregando dados financeiros...</p>
    </div>
  );
}

export default GerenciamentoFinanceiro;
