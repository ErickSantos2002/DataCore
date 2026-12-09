import { useCallback, useEffect, useRef, useState } from "react";
import { useToast } from "../../components/ToastProvider";
import { fetchUltimoPuxarBaixas, pedirPuxarBaixas } from "../../services/inadimplencia";
import type { PedidoDeAtualizacao } from "../../services/operacao";
import { pedidoAberto } from "../dashboard/useAtualizacaoManual";

/** De quanto em quanto tempo a tela pergunta se a releitura terminou: ela leva um ou dois minutos. */
export const INTERVALO_PUXAR_BAIXAS_MS = 5_000;

/**
 * O botão "Puxar baixas do Tiny": pede, acompanha e, ao terminar com sucesso, chama `aoConcluir`
 * (a aba recarrega a lista). Mesmo desenho de `useAtualizacaoManual`: o aviso de término só sai
 * para o pedido que ESTA aba viu aberto, e um pedido aberto no GET inicial é retomado — quem
 * recarrega a página no meio da leitura não clica de novo nem perde o aviso.
 */
export function usePuxarBaixas(aoConcluir: () => void) {
  const { sucesso, erro, aviso, info } = useToast();
  const [pedido, setPedido] = useState<PedidoDeAtualizacao | null>(null);
  const [enviando, setEnviando] = useState(false);
  const acompanhando = useRef<number | null>(null);
  // O chamador passa uma função nova a cada render; guardar a última evita reiniciar o intervalo.
  const concluir = useRef(aoConcluir);
  useEffect(() => { concluir.current = aoConcluir; });

  const receber = useCallback((novo: PedidoDeAtualizacao | null) => {
    if (novo && acompanhando.current === novo.id && !pedidoAberto(novo)) {
      acompanhando.current = null;
      if (novo.resultado === "sucesso") {
        concluir.current();
        sucesso("Baixas puxadas do Tiny. A lista foi atualizada.");
        // Sucesso parcial: o pedido deu certo, mas faltou ler alguns títulos — aviso, não erro.
        if (novo.detalhe) aviso(novo.detalhe);
      } else {
        erro(`Não foi possível puxar as baixas do Tiny${novo.detalhe ? `: ${novo.detalhe}` : "."}`);
      }
    }
    if (novo && pedidoAberto(novo)) acompanhando.current = novo.id;
    setPedido(novo);
  }, [sucesso, erro, aviso]);

  useEffect(() => {
    let vivo = true;
    fetchUltimoPuxarBaixas()
      .then((p) => vivo && receber(p))
      .catch(() => { /* sem o estado o botão continua valendo: só não mostra o andamento */ });
    return () => { vivo = false; };
  }, [receber]);

  const aberto = pedidoAberto(pedido);
  useEffect(() => {
    if (!aberto) return;
    const id = window.setInterval(() => {
      fetchUltimoPuxarBaixas().then(receber).catch(() => {});
    }, INTERVALO_PUXAR_BAIXAS_MS);
    return () => window.clearInterval(id);
  }, [aberto, receber]);

  const pedir = useCallback(async () => {
    setEnviando(true);
    try {
      receber(await pedirPuxarBaixas());
      info("Lendo as baixas no Tiny. Leva cerca de um minuto.");
    } catch {
      erro("Não foi possível pedir a leitura do Tiny.");
    } finally {
      setEnviando(false);
    }
  }, [receber, info, erro]);

  return { pedido, aberto, enviando, pedir };
}
