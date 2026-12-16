import { useEffect, useState } from "react";

import { fetchBalancete } from "../../services/resultado";
import { balanceteDaApi, type Balancete } from "./financeiro";

const ERRO = "Não foi possível carregar o balancete.";

/**
 * O Balancete de um ano, lido de `GET /financeiro/balancete`.
 *
 * O estado guarda o ano a que cada resposta pertence: trocar de ano mostra o
 * carregamento (e não o balancete do ano anterior com o título do novo), e a
 * resposta que chega depois de a pessoa já ter trocado de ano é descartada.
 */
export function useBalancete(ano: number): {
  dado: Balancete | null;
  carregando: boolean;
  erro: string | null;
} {
  const [estado, setEstado] = useState<{
    ano: number;
    dado: Balancete | null;
    erro: string | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchBalancete(ano)
      .then(
        (resposta) =>
          vivo &&
          setEstado({ ano, dado: balanceteDaApi(resposta), erro: null }),
      )
      .catch((falha) => {
        console.error(ERRO, falha);
        if (vivo) setEstado({ ano, dado: null, erro: ERRO });
      });
    return () => {
      vivo = false;
    };
  }, [ano]);

  const atual = estado?.ano === ano ? estado : null;
  return {
    dado: atual?.dado ?? null,
    carregando: atual === null,
    erro: atual?.erro ?? null,
  };
}
