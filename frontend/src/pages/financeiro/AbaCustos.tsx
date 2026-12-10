import { useEffect, useState } from "react";

import { Alert, KpiCard, Spinner } from "../../design-system/ui";
import {
  faixaDeNumeros,
  fetchCartoes,
  fetchCustoBancario,
  fetchDivida,
  fetchInvestimentos,
  type Cartoes,
  type CustoBancario as RespostaDeCusto,
  type Dividas,
  type Investimentos,
} from "./custos";
import CartoesDaEmpresa from "./CartoesDaEmpresa";
import CustoBancario from "./CustoBancario";
import DividaDaEmpresa from "./DividaDaEmpresa";
import { formatarMoeda } from "./financeiro";
import InvestimentosDaEmpresa from "./InvestimentosDaEmpresa";

function moedaOuTraco(v: number | null): string {
  return v === null ? "—" : formatarMoeda(v);
}

const carregando = (
  <div className="flex justify-center py-12">
    <Spinner size="lg" />
  </div>
);

/**
 * Aba Custos e dívida: faixa de números e, abaixo, um bloco por rota.
 * Busca as quatro rotas uma vez, ao montar; cada bloco tem o próprio erro.
 */
export default function AbaCustos() {
  const [bancario, setBancario] = useState<RespostaDeCusto | null>(null);
  const [cartoes, setCartoes] = useState<Cartoes | null>(null);
  const [divida, setDivida] = useState<Dividas | null>(null);
  const [investimentos, setInvestimentos] = useState<Investimentos | null>(
    null,
  );
  const [bancarioFalhou, setBancarioFalhou] = useState(false);
  const [cartoesFalharam, setCartoesFalharam] = useState(false);
  const [dividaFalhou, setDividaFalhou] = useState(false);
  const [investimentosFalharam, setInvestimentosFalharam] = useState(false);

  useEffect(() => {
    let vivo = true;
    fetchCustoBancario()
      .then((r) => vivo && setBancario(r))
      .catch(() => vivo && setBancarioFalhou(true));
    fetchCartoes()
      .then((r) => vivo && setCartoes(r))
      .catch(() => vivo && setCartoesFalharam(true));
    fetchDivida()
      .then((r) => vivo && setDivida(r))
      .catch(() => vivo && setDividaFalhou(true));
    fetchInvestimentos()
      .then((r) => vivo && setInvestimentos(r))
      .catch(() => vivo && setInvestimentosFalharam(true));
    return () => {
      vivo = false;
    };
  }, []);

  const faixa = faixaDeNumeros({
    investimentos: investimentos?.posicoes ?? [],
    dividas: divida?.dividas ?? [],
    cartoes: cartoes?.cartoes ?? [],
    custos: bancario?.linhas ?? [],
  });

  return (
    <div className="flex flex-col gap-4">
      <div className="grid grid-cols-[repeat(auto-fit,minmax(210px,1fr))] gap-4">
        <KpiCard
          label="Investimentos"
          value={moedaOuTraco(faixa.investimentos)}
          tone="positivo"
          note="soma dos saldos"
        />
        <KpiCard
          label="Giro pelo extrato"
          value={moedaOuTraco(faixa.giroPeloExtrato)}
          tone="alerta"
          note="valor estimado"
        />
        <KpiCard
          label="Cartões"
          value={
            faixa.cartoesLimite === null
              ? "—"
              : `${moedaOuTraco(faixa.cartoesUsado)} de ${moedaOuTraco(faixa.cartoesLimite)}`
          }
          valorEhTexto
          note="usado de limite"
        />
        <KpiCard
          label="Custo bancário"
          value={moedaOuTraco(faixa.custoBancario12m)}
          note="últimos 12 meses"
        />
      </div>

      {dividaFalhou ? (
        <Alert variant="danger">
          Não foi possível carregar a dívida. Tente de novo em instantes.
        </Alert>
      ) : divida ? (
        <DividaDaEmpresa dividas={divida.dividas} dbtEm={divida.dbt_em} />
      ) : (
        carregando
      )}
      {cartoesFalharam ? (
        <Alert variant="danger">
          Não foi possível carregar os cartões. Tente de novo em instantes.
        </Alert>
      ) : cartoes ? (
        <CartoesDaEmpresa
          cartoes={cartoes.cartoes}
          gastos={cartoes.gastos}
          dbtEm={cartoes.dbt_em}
        />
      ) : (
        carregando
      )}
      {bancarioFalhou ? (
        <Alert variant="danger">
          Não foi possível carregar o custo bancário. Tente de novo em
          instantes.
        </Alert>
      ) : bancario ? (
        <CustoBancario linhas={bancario.linhas} dbtEm={bancario.dbt_em} />
      ) : (
        carregando
      )}
      {investimentosFalharam ? (
        <Alert variant="danger">
          Não foi possível carregar os investimentos. Tente de novo em
          instantes.
        </Alert>
      ) : investimentos ? (
        <InvestimentosDaEmpresa
          posicoes={investimentos.posicoes}
          diario={investimentos.diario}
          dbtEm={investimentos.dbt_em}
        />
      ) : (
        carregando
      )}
    </div>
  );
}
