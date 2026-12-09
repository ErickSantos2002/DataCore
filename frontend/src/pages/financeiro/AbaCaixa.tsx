import { useEffect, useState } from "react";

import { Alert, Spinner } from "../../design-system/ui";
import {
  fetchAlertasDeSaida,
  fetchProjecaoDoCaixa,
  type AlertasDeSaida,
  type ProjecaoDoCaixa,
} from "../../services/caixa";
import BlocoDoCaixa from "./BlocoDoCaixa";

/**
 * Aba Caixa: o bloco do caixa projetado no topo. Busca as duas rotas uma vez,
 * ao montar; os alertas de saída (Task 3) entram abaixo do bloco.
 */
export default function AbaCaixa() {
  const [projecao, setProjecao] = useState<ProjecaoDoCaixa | null>(null);
  // Guardado para a lista de alertas de saída (Task 3), que o recebe por prop.
  const [, setAlertas] = useState<AlertasDeSaida | null>(null);
  const [falhou, setFalhou] = useState(false);

  useEffect(() => {
    let vivo = true;
    fetchProjecaoDoCaixa()
      .then((p) => vivo && setProjecao(p))
      .catch(() => vivo && setFalhou(true));
    fetchAlertasDeSaida()
      .then((a) => vivo && setAlertas(a))
      .catch(() => vivo && setFalhou(true));
    return () => {
      vivo = false;
    };
  }, []);

  if (falhou) {
    return (
      <Alert variant="danger">
        Não foi possível carregar o caixa. Tente de novo em instantes.
      </Alert>
    );
  }
  if (!projecao) {
    return (
      <div className="flex justify-center py-12">
        <Spinner size="lg" />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <BlocoDoCaixa projecao={projecao} />
      {/* Task 3: <AlertasDeSaida alertas={alertas} /> entra aqui. */}
    </div>
  );
}
