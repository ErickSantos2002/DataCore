import React, { useCallback, useEffect, useRef, useState } from "react";

import {
  Alert,
  Button,
  Card,
  CardTitle,
  Checkbox,
  Modal,
  ModalFooter,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { dataDeCalendario } from "../../lib/datas";
import { formatarDinheiro } from "../../lib/dinheiro";
import {
  fetchBaixarNoTiny,
  fetchPedidoDeBaixa,
  pedirBaixaNoTiny,
  type AcompanhamentoDaBaixa,
  type PreviaDaBaixa,
} from "../../services/conciliacao";

/** De quanto em quanto tempo a tela pergunta se a baixa terminou. */
export const INTERVALO_DA_BAIXA_MS = 10_000;

const ROTULO_DO_RESULTADO: Record<string, string> = {
  ja_pago_no_tiny: "já estava pago no Tiny",
  divergente: "divergente",
  erro: "erro",
};

function horaDe(iso: string): string {
  return new Date(iso).toLocaleTimeString("pt-BR", {
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Sao_Paulo",
  });
}

function titulos(n: number): string {
  return `${n} ${n === 1 ? "título" : "títulos"}`;
}

/** Mensagem do 409 do POST; `pedido` presente = já havia baixa em andamento. */
function conflito(falha: unknown): {
  mensagem: string;
  pedidoAberto: boolean;
} | null {
  const r = (
    falha as {
      response?: {
        status?: number;
        data?: { detail?: { mensagem?: string; pedido?: unknown } };
      };
    }
  ).response;
  if (r?.status !== 409) return null;
  return {
    mensagem: r.data?.detail?.mensagem ?? "O pedido não foi aceito.",
    pedidoAberto: Boolean(r.data?.detail?.pedido),
  };
}

/**
 * "Baixar no Tiny" — os títulos a receber já pagos no banco (casamento forte),
 * prontos para o job da VPS baixar no Tiny. A ação não se desfaz por aqui, por
 * isso passa por confirmação e a tela acompanha o pedido até o fim.
 */
const BaixarNoTiny: React.FC = () => {
  const [previa, setPrevia] = useState<PreviaDaBaixa | null>(null);
  const [acomp, setAcomp] = useState<AcompanhamentoDaBaixa | null>(null);
  const [carregou, setCarregou] = useState(false);
  const [falhou, setFalhou] = useState(false);
  const [falhaDaRecarga, setFalhaDaRecarga] = useState(false);
  const enviandoRef = useRef(false);
  const [desmarcados, setDesmarcados] = useState<Set<number>>(new Set());
  const [confirmando, setConfirmando] = useState(false);
  const [enviando, setEnviando] = useState(false);
  const [erroDoModal, setErroDoModal] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);

  const aberto = acomp !== null && acomp.pedido.concluido_em === null;
  const abertoVisto = useRef(false);

  const carregarPrevia = useCallback(async () => {
    const dados = await fetchBaixarNoTiny();
    setFalhaDaRecarga(false);
    setPrevia(dados);
    setDesmarcados(new Set());
  }, []);

  useEffect(() => {
    let vivo = true;
    Promise.all([fetchBaixarNoTiny(), fetchPedidoDeBaixa()])
      .then(([p, a]) => {
        if (!vivo) return;
        setPrevia(p);
        setAcomp(a);
        abertoVisto.current = a !== null && a.pedido.concluido_em === null;
        setCarregou(true);
      })
      .catch((falha) => {
        console.error("Erro ao carregar a baixa no Tiny:", falha);
        if (vivo) {
          setFalhou(true);
          setCarregou(true);
        }
      });
    return () => {
      vivo = false;
    };
  }, []);

  useEffect(() => {
    if (!aberto) return;
    abertoVisto.current = true;
    let vivo = true;
    const id = window.setInterval(() => {
      fetchPedidoDeBaixa()
        .then((a) => {
          if (!vivo) return;
          setAcomp(a);
          if (a && a.pedido.concluido_em !== null && abertoVisto.current) {
            abertoVisto.current = false;
            carregarPrevia().catch((falha) => {
              console.error("Erro ao recarregar a prévia da baixa:", falha);
              if (vivo) setFalhaDaRecarga(true);
            });
          }
        })
        .catch((falha) => {
          // Falha pontual de rede: a próxima consulta tenta de novo.
          console.error("Erro ao consultar o pedido de baixa:", falha);
        });
    }, INTERVALO_DA_BAIXA_MS);
    return () => {
      vivo = false;
      window.clearInterval(id);
    };
  }, [aberto, carregarPrevia]);

  const itens = previa?.itens ?? [];
  const semConta = previa?.sem_conta ?? [];
  const marcados = itens.filter((i) => !desmarcados.has(i.titulo_id));
  const valorMarcado = marcados.reduce((s, i) => s + i.valor, 0);

  function alternar(id: number, marcar: boolean) {
    setDesmarcados((atual) => {
      const novo = new Set(atual);
      if (marcar) novo.delete(id);
      else novo.add(id);
      return novo;
    });
  }

  function marcarTodos(marcar: boolean) {
    setDesmarcados(marcar ? new Set() : new Set(itens.map((i) => i.titulo_id)));
  }

  function abrirConfirmacao() {
    setErroDoModal(null);
    setConfirmando(true);
  }

  async function confirmar() {
    // Trava síncrona: `enviando` só vale no próximo render, e dois cliques cabem antes dele.
    if (enviandoRef.current) return;
    enviandoRef.current = true;
    setEnviando(true);
    setErroDoModal(null);
    try {
      const pedido = await pedirBaixaNoTiny(marcados.map((i) => i.titulo_id));
      setAviso(null);
      setConfirmando(false);
      setAcomp({ pedido, resumo: null, problemas: [] });
    } catch (falha) {
      const c = conflito(falha);
      if (c) {
        setConfirmando(false);
        setAviso(c.mensagem);
        // Já há baixa em andamento: passa a acompanhá-la. Lista mudou: recarrega a prévia.
        const recarga = c.pedidoAberto
          ? fetchPedidoDeBaixa().then((a) => setAcomp(a))
          : carregarPrevia();
        recarga.catch((e) => console.error("Erro ao atualizar a tela:", e));
      } else {
        console.error("Erro ao pedir a baixa no Tiny:", falha);
        setErroDoModal(
          "Não foi possível enviar o pedido de baixa. Nada foi baixado; tente de novo em instantes.",
        );
      }
    } finally {
      enviandoRef.current = false;
      setEnviando(false);
    }
  }

  if (!carregou) return null;
  if (falhou) {
    return (
      <Alert variant="danger" title="A baixa no Tiny não carregou">
        Não foi possível buscar os títulos a baixar. Tente de novo em instantes.
      </Alert>
    );
  }
  if (itens.length === 0 && semConta.length === 0 && !acomp) return null;

  const pedido = acomp?.pedido ?? null;
  const resumo = acomp?.resumo ?? null;
  const bancosSemConta = [...new Set(semConta.map((i) => i.banco))].join(", ");

  return (
    <Card padding="lg" className="flex flex-col gap-4">
      <CardTitle>Baixar no Tiny</CardTitle>

      {aviso && (
        <Alert variant="warning" onDismiss={() => setAviso(null)}>
          {aviso}
        </Alert>
      )}

      {pedido && aberto && (
        <Alert variant="info" title="Baixando no Tiny…">
          Baixando no Tiny… (pedido às {horaDe(pedido.pedido_em)} por{" "}
          {pedido.pedido_por})
        </Alert>
      )}

      {falhaDaRecarga && (
        <Alert variant="danger" title="A baixa no Tiny não carregou">
          Não foi possível atualizar a lista de títulos. Recarregue a página.
        </Alert>
      )}

      {pedido && !aberto && (
        <div className="flex flex-col gap-2">
          {pedido.resultado !== "sucesso" && (
            <Alert variant="danger" title="A baixa não foi concluída">
              {pedido.detalhe ??
                "A baixa não terminou; confira o resumo abaixo e os títulos no Tiny."}
            </Alert>
          )}
          {resumo && (
            <p className="text-sm font-medium">
              {resumo.baixado} baixados · {resumo.ja_pago_no_tiny} já estavam
              pagos no Tiny · {resumo.divergente + resumo.erro} com problema
            </p>
          )}
          {acomp && acomp.problemas.length > 0 && (
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Título</TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Valor
                  </TableHeaderCell>
                  <TableHeaderCell>Motivo</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {acomp.problemas.map((p) => (
                  <TableRow key={p.titulo_id}>
                    <TableCell>
                      {[p.nome ?? "—", p.numero ? `nº ${p.numero}` : null]
                        .filter(Boolean)
                        .join(" · ")}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {formatarDinheiro(p.valor)}
                    </TableCell>
                    <TableCell muted>
                      {ROTULO_DO_RESULTADO[p.resultado] ?? p.resultado}
                      {p.detalhe ? ` — ${p.detalhe}` : ""}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </div>
      )}

      {itens.length > 0 && (
        <>
          <p className="text-sm text-conteudo-muted">
            {titulos(previa!.total.quantidade)} a receber pagos no banco
            (casamento forte) · {formatarDinheiro(previa!.total.valor)}
          </p>

          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>
                  <Checkbox
                    label="Marcar todos"
                    checked={marcados.length === itens.length}
                    indeterminate={
                      marcados.length > 0 && marcados.length < itens.length
                    }
                    onChange={marcarTodos}
                    disabled={aberto}
                  />
                </TableHeaderCell>
                <TableHeaderCell className="text-right">Valor</TableHeaderCell>
                <TableHeaderCell>Movimento no banco</TableHeaderCell>
                <TableHeaderCell>Critério</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {itens.map((i) => (
                <TableRow key={i.titulo_id}>
                  <TableCell>
                    <Checkbox
                      label={i.nome ?? "—"}
                      hint={[
                        i.documento,
                        i.numero ? `nº ${i.numero}` : null,
                        i.vencimento
                          ? `venc ${dataDeCalendario(i.vencimento)}`
                          : null,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                      checked={!desmarcados.has(i.titulo_id)}
                      onChange={(c) => alternar(i.titulo_id, c)}
                      disabled={aberto}
                    />
                  </TableCell>
                  <TableCell className="text-right tabular-nums">
                    {formatarDinheiro(i.valor)}
                  </TableCell>
                  <TableCell muted>
                    {i.banco} {dataDeCalendario(i.data_movimento)}
                  </TableCell>
                  <TableCell muted>{i.criterio}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          <div className="flex justify-end">
            <Button
              disabled={marcados.length === 0 || aberto}
              onClick={abrirConfirmacao}
            >
              Baixar {titulos(marcados.length)} no Tiny (
              {formatarDinheiro(valorMarcado)})
            </Button>
          </div>
        </>
      )}

      {semConta.length > 0 && (
        <p className="text-sm text-conteudo-muted">
          {semConta.length} fora: conta sem correspondente no Tiny configurado (
          {bancosSemConta})
        </p>
      )}

      {confirmando && (
        <Modal
          open
          onClose={() => !enviando && setConfirmando(false)}
          title="Baixar no Tiny"
          erro={erroDoModal}
        >
          <p className="text-sm">
            Isto baixa {titulos(marcados.length)} no Tiny e não se desfaz por
            aqui. Baixa errada se estorna à mão no Tiny.
          </p>
          <p className="mt-2 text-sm text-conteudo-muted">
            Total: {formatarDinheiro(valorMarcado)}
          </p>
          <ModalFooter>
            <Button
              variant="secondary"
              onClick={() => setConfirmando(false)}
              disabled={enviando}
            >
              Cancelar
            </Button>
            <Button onClick={confirmar} loading={enviando}>
              Confirmar baixa
            </Button>
          </ModalFooter>
        </Modal>
      )}
    </Card>
  );
};

export default BaixarNoTiny;
