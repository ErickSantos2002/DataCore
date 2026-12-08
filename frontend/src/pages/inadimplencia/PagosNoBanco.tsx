import { useState } from "react";

import { Alert, KpiCard, Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "../../design-system/ui";
import { dataDeCalendario } from "../../lib/datas";
import type { PagosNoBanco as Dados } from "../../services/inadimplencia";
import { formatarMoeda } from "../contas/contas";

export const ROTULO_PAGOS_NO_BANCO = "Pago no banco, falta baixar no Tiny";

/** "2026-12-01..." → "01/12". */
export function diaEMes(data: string | null | undefined): string {
  return dataDeCalendario(data?.slice(0, 10)).slice(0, 5);
}

/**
 * O card de baixas pendentes: títulos que o banco recebeu e o Tiny ainda deixa em aberto.
 * Não segue os filtros da aba. Critério e extrato só aparecem quando a API manda (diretoria).
 * Spec: docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md
 */
export function PagosNoBanco({ dados }: { dados: Dados }) {
  const [aberto, setAberto] = useState(false);
  const { conciliacao } = dados;
  const daGestao = dados.titulos.some((t) => t.criterio !== null);
  const n = dados.quantidade;

  return (
    <div className="flex flex-col gap-3">
      {!conciliacao.atualizada ? (
        <Alert variant="warning">
          {conciliacao.rodada_em
            ? `Conciliação desatualizada desde ${diaEMes(conciliacao.rodada_em)}`
            : "Dados do banco desatualizados"}
        </Alert>
      ) : null}

      <button type="button" className="text-left md:max-w-sm" aria-expanded={aberto}
        aria-label={`Ver: ${ROTULO_PAGOS_NO_BANCO}`} onClick={() => setAberto((a) => !a)}>
        <KpiCard label={ROTULO_PAGOS_NO_BANCO} value={formatarMoeda(dados.valor)} tone="neutro"
          note={`${n} ${n === 1 ? "título" : "títulos"} · fora da cobrança`} />
      </button>

      {aberto ? (
        <section aria-label={ROTULO_PAGOS_NO_BANCO}>
          {n === 0 ? (
            <p className="py-4 text-center text-conteudo-muted">Nenhum título pago no banco esperando baixa.</p>
          ) : (
            <Table>
              <TableHead>
                <TableRow>
                  {["Cliente", "Título", "Vencimento", "Valor", "Pago em", "Banco",
                    ...(daGestao ? ["Critério", "Contraparte no extrato"] : [])].map((c) => (
                    <TableHeaderCell key={c}>{c}</TableHeaderCell>
                  ))}
                </TableRow>
              </TableHead>
              <TableBody>
                {dados.titulos.map((t) => (
                  <TableRow key={t.id}>
                    <TableCell className="min-w-[180px] font-medium">{t.cliente}</TableCell>
                    <TableCell muted className="font-mono text-xs">{t.numero ?? "—"}</TableCell>
                    <TableCell muted className="whitespace-nowrap font-mono text-xs">{dataDeCalendario(t.vencimento)}</TableCell>
                    <TableCell className="whitespace-nowrap font-mono font-semibold">{formatarMoeda(t.valor)}</TableCell>
                    <TableCell className="whitespace-nowrap font-mono text-xs">{dataDeCalendario(t.pago_em)}</TableCell>
                    <TableCell>{t.banco ?? "—"}</TableCell>
                    {daGestao ? (
                      <>
                        <TableCell muted className="font-mono text-xs">{t.criterio}</TableCell>
                        <TableCell muted className="text-xs">{t.contraparte ?? t.descricao ?? "—"}</TableCell>
                      </>
                    ) : null}
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
        </section>
      ) : null}
    </div>
  );
}
