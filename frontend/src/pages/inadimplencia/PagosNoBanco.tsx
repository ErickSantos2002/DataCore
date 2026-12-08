import { Alert, Badge, Card, KpiCard, Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "../../design-system/ui";
import { dataDeCalendario } from "../../lib/datas";
import type { PagosNoBanco as Dados } from "../../services/inadimplencia";
import { formatarMoeda } from "../contas/contas";

export const ROTULO_PAGOS_NO_BANCO = "Pago no banco, falta baixar no Tiny";

/** "2026-12-01..." → "01/12". */
export function diaEMes(data: string | null | undefined): string {
  return dataDeCalendario(data?.slice(0, 10)).slice(0, 5);
}

const titulos = (n: number) => `${n} ${n === 1 ? "título" : "títulos"}`;

/*
 * O card de baixas pendentes: títulos que o banco recebeu e o Tiny ainda deixa em aberto.
 * Não segue os filtros da aba. Critério e extrato só aparecem quando a API manda (diretoria).
 * Spec: docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md
 */

/** Aviso de conciliação velha: com data só para a diretoria (a API manda `rodada_em` só a ela). */
export function AvisoDaConciliacao({ dados }: { dados: Dados }) {
  const { conciliacao } = dados;
  if (conciliacao.atualizada) return null;
  return (
    <Alert variant="warning">
      {conciliacao.rodada_em
        ? `Conciliação desatualizada desde ${diaEMes(conciliacao.rodada_em)}`
        : "Dados do banco desatualizados"}
    </Alert>
  );
}

/** O card, na mesma grade dos outros; clicar abre ou fecha a lista. */
export function CardPagosNoBanco({ dados, aberto, onAlternar }: {
  dados: Dados; aberto: boolean; onAlternar: () => void;
}) {
  return (
    <button type="button" className="text-left" aria-expanded={aberto}
      aria-label={`Ver: ${ROTULO_PAGOS_NO_BANCO}`} onClick={onAlternar}>
      <KpiCard label={ROTULO_PAGOS_NO_BANCO} value={formatarMoeda(dados.valor)} tone="neutro"
        note={`${titulos(dados.quantidade)} · ${aberto ? "clique para fechar" : "clique para ver"}`} />
    </button>
  );
}

/** A lista de baixas: o que o financeiro precisa para dar a baixa no Tiny. */
export function ListaPagosNoBanco({ dados }: { dados: Dados }) {
  const daGestao = dados.titulos.some((t) => t.criterio !== null);
  return (
    <Card>
      <section aria-label={ROTULO_PAGOS_NO_BANCO} className="flex flex-col gap-4">
        <header className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-conteudo-heading">{ROTULO_PAGOS_NO_BANCO}</h3>
            <p className="text-xs text-conteudo-muted">
              O dinheiro já entrou no banco e o título segue aberto no Tiny. Dê a baixa com a data e o banco abaixo.
            </p>
          </div>
          <span className="font-mono text-sm font-semibold">
            {titulos(dados.quantidade)} · {formatarMoeda(dados.valor)}
          </span>
        </header>

        {dados.quantidade === 0 ? (
          <p className="py-4 text-center text-conteudo-muted">Nenhum título pago no banco esperando baixa.</p>
        ) : (
          <Table>
            <TableHead>
              <TableRow>
                {["Cliente", "Título", "Histórico", "Vencimento", "Valor", "Pago no banco",
                  ...(daGestao ? ["Critério", "Contraparte no extrato"] : [])].map((c) => (
                  <TableHeaderCell key={c}>{c}</TableHeaderCell>
                ))}
              </TableRow>
            </TableHead>
            <TableBody>
              {dados.titulos.map((t) => (
                <TableRow key={t.id}>
                  <TableCell className="min-w-[220px]">
                    <p className="font-medium">{t.cliente}</p>
                    {t.documento ? <p className="font-mono text-xs text-conteudo-muted">{t.documento}</p> : null}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    <p className="font-mono text-xs">{t.numero ?? "—"}</p>
                    {t.nota ? <Badge variant="info" className="mt-1">{t.nota}</Badge> : null}
                  </TableCell>
                  <TableCell muted className="max-w-[280px] text-xs">
                    <p className="line-clamp-2" title={t.historico ?? undefined}>{t.historico ?? "—"}</p>
                  </TableCell>
                  <TableCell muted className="whitespace-nowrap font-mono text-xs">{dataDeCalendario(t.vencimento)}</TableCell>
                  <TableCell className="whitespace-nowrap font-mono font-semibold text-action">{formatarMoeda(t.valor)}</TableCell>
                  <TableCell className="whitespace-nowrap">
                    <p className="font-mono text-xs">{dataDeCalendario(t.pago_em)}</p>
                    <p className="text-xs text-conteudo-muted">{t.banco ?? "—"}</p>
                  </TableCell>
                  {daGestao ? (
                    <>
                      <TableCell muted className="font-mono text-xs">{t.criterio}</TableCell>
                      <TableCell muted className="max-w-[220px] text-xs">{t.contraparte ?? t.descricao ?? "—"}</TableCell>
                    </>
                  ) : null}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </section>
    </Card>
  );
}
