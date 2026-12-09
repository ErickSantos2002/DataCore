import { useEffect, useState } from "react";

import { Alert, Spinner } from "../../design-system/ui";
import {
  fetchAlertasDeSaida,
  fetchProjecaoDoCaixa,
  fetchMesPeloBanco,
  fetchSemanaPeloBanco,
  type AlertaDeSaida,
  type AlertasDeSaida,
  type MesesPeloBanco,
  type ProjecaoDoCaixa,
  type SemanasPeloBanco,
} from "../../services/caixa";
import AlertasDeSaidaBloco from "./AlertasDeSaida";
import BlocoDoCaixa from "./BlocoDoCaixa";
import MesPeloBancoBloco from "./MesPeloBanco";
import SemanaPeloBancoBloco from "./SemanaPeloBanco";

/**
 * Aba Caixa: o bloco do caixa projetado no topo e, abaixo, os alertas de saída e a semana pelo banco.
 * Busca as rotas uma vez, ao montar; cada bloco tem o próprio erro.
 */
export default function AbaCaixa({
  onVerNoExtrato,
}: {
  onVerNoExtrato: (alerta: AlertaDeSaida) => void;
}) {
  const [projecao, setProjecao] = useState<ProjecaoDoCaixa | null>(null);
  const [alertas, setAlertas] = useState<AlertasDeSaida | null>(null);
  const [semanas, setSemanas] = useState<SemanasPeloBanco | null>(null);
  const [meses, setMeses] = useState<MesesPeloBanco | null>(null);
  // Cada bloco falha sozinho: o outro continua na tela.
  const [projecaoFalhou, setProjecaoFalhou] = useState(false);
  const [alertasFalharam, setAlertasFalharam] = useState(false);
  const [semanasFalharam, setSemanasFalharam] = useState(false);
  const [mesesFalharam, setMesesFalharam] = useState(false);

  useEffect(() => {
    let vivo = true;
    fetchProjecaoDoCaixa()
      .then((p) => vivo && setProjecao(p))
      .catch(() => vivo && setProjecaoFalhou(true));
    fetchAlertasDeSaida()
      .then((a) => vivo && setAlertas(a))
      .catch(() => vivo && setAlertasFalharam(true));
    fetchSemanaPeloBanco()
      .then((r) => vivo && setSemanas(r))
      .catch(() => vivo && setSemanasFalharam(true));
    fetchMesPeloBanco()
      .then((r) => vivo && setMeses(r))
      .catch(() => vivo && setMesesFalharam(true));
    return () => {
      vivo = false;
    };
  }, []);

  const carregando = (
    <div className="flex justify-center py-12">
      <Spinner size="lg" />
    </div>
  );

  return (
    <div className="flex flex-col gap-4">
      {projecaoFalhou ? (
        <Alert variant="danger">
          Não foi possível carregar o caixa. Tente de novo em instantes.
        </Alert>
      ) : projecao ? (
        <BlocoDoCaixa projecao={projecao} />
      ) : (
        carregando
      )}
      {alertasFalharam ? (
        <Alert variant="danger">
          Não foi possível carregar os alertas de saída. Tente de novo em
          instantes.
        </Alert>
      ) : alertas ? (
        <AlertasDeSaidaBloco
          alertas={alertas.alertas}
          onVerNoExtrato={onVerNoExtrato}
        />
      ) : (
        !projecaoFalhou && projecao && carregando
      )}
      {semanasFalharam ? (
        <Alert variant="danger">
          Não foi possível carregar a semana pelo banco. Tente de novo em
          instantes.
        </Alert>
      ) : semanas ? (
        <SemanaPeloBancoBloco semanas={semanas.semanas} />
      ) : (
        !projecaoFalhou && projecao && !alertasFalharam && alertas && carregando
      )}
      {mesesFalharam ? (
        <Alert variant="danger">
          Não foi possível carregar o mês pelo banco. Tente de novo em
          instantes.
        </Alert>
      ) : meses ? (
        <MesPeloBancoBloco meses={meses.meses} />
      ) : (
        !projecaoFalhou &&
        projecao &&
        !alertasFalharam &&
        alertas &&
        !semanasFalharam &&
        semanas &&
        carregando
      )}
    </div>
  );
}
