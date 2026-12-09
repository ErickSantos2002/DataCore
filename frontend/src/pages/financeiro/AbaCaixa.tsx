import { useEffect, useState } from "react";

import { Alert, Spinner } from "../../design-system/ui";
import {
  fetchAlertasDeSaida,
  fetchProjecaoDoCaixa,
  fetchSemanaPeloBanco,
  type AlertasDeSaida,
  type ProjecaoDoCaixa,
  type SemanasPeloBanco,
} from "../../services/caixa";
import AlertasDeSaidaBloco from "./AlertasDeSaida";
import BlocoDoCaixa from "./BlocoDoCaixa";
import SemanaPeloBancoBloco from "./SemanaPeloBanco";

/**
 * Aba Caixa: o bloco do caixa projetado no topo e, abaixo, os alertas de saída e a semana pelo banco.
 * Busca as rotas uma vez, ao montar; cada bloco tem o próprio erro.
 */
export default function AbaCaixa() {
  const [projecao, setProjecao] = useState<ProjecaoDoCaixa | null>(null);
  const [alertas, setAlertas] = useState<AlertasDeSaida | null>(null);
  const [semanas, setSemanas] = useState<SemanasPeloBanco | null>(null);
  // Cada bloco falha sozinho: o outro continua na tela.
  const [projecaoFalhou, setProjecaoFalhou] = useState(false);
  const [alertasFalharam, setAlertasFalharam] = useState(false);
  const [semanasFalharam, setSemanasFalharam] = useState(false);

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
        <AlertasDeSaidaBloco alertas={alertas.alertas} />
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
    </div>
  );
}
