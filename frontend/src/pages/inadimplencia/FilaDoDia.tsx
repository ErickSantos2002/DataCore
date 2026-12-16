import { Alert, Badge, Card } from "../../design-system/ui";
import type { BadgeProps } from "../../design-system/ui/core/Badge";
import type { FilaDoDia as Dados, MotivoDaFila } from "../../services/inadimplencia";
import { rotuloDoGrupo } from "./inadimplencia";

/*
 * Fila de cobrança do dia: quem cobrar hoje e por quê, no topo da aba Cobrança. Não segue
 * os filtros da aba. Registrar contato abre a empresa; gravar recarrega a fila (quem foi
 * contatado sai, entra o próximo). Spec: docs/superpowers/specs/2026-12-08-fila-na-tela-design.md
 */

export const ROTULO_DA_FILA = "Cobrar hoje";

export const MOTIVOS: Record<MotivoDaFila, { rotulo: string; variante: NonNullable<BadgeProps["variant"]> }> = {
  promessa_hoje: { rotulo: "Promessa para hoje", variante: "primary" },
  promessa_quebrada: { rotulo: "Promessa quebrada", variante: "danger" },
  virou_inadimplente: { rotulo: "Virou inadimplente", variante: "warning" },
  sem_contato: { rotulo: "Sem contato", variante: "muted" },
};

/** "(11) 0000-0000" → "tel:1100000000". */
export function linkDoTelefone(fone: string): string {
  return `tel:${fone.replace(/\D/g, "")}`;
}

export function FilaDeCobranca({ dados, erro, onRegistrar }: {
  dados: Dados | null;
  erro: string | null;
  onRegistrar: (empresa: string) => void;
}) {
  if (erro) return <Alert variant="warning">{erro}</Alert>;
  if (!dados) return null;
  return (
    <Card>
      <section aria-label={ROTULO_DA_FILA} className="flex flex-col gap-3">
        <header className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2 className="text-base font-semibold text-conteudo-heading">{ROTULO_DA_FILA}</h2>
            <p className="text-xs text-conteudo-muted">
              Promessas do dia e quebradas, quem virou inadimplente desde o último dia útil e os maiores valores sem contato há mais de 7 dias.
            </p>
          </div>
          {dados.itens.length ? (
            <span className="font-mono text-sm font-semibold">{`${dados.itens.length} de ${dados.total_candidatos}`}</span>
          ) : null}
        </header>
        {dados.itens.length === 0 ? (
          <p className="text-sm text-conteudo-muted">Ninguém para cobrar hoje.</p>
        ) : (
          <ul className="flex flex-col divide-y divide-borda">
            {dados.itens.map((i) => (
              <li key={i.empresa} className="flex flex-col gap-1 py-3 md:flex-row md:items-center md:justify-between md:gap-4">
                <div className="flex min-w-0 flex-col gap-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <Badge variant={MOTIVOS[i.motivo].variante}>{MOTIVOS[i.motivo].rotulo}</Badge>
                    <span className="font-semibold text-conteudo-heading">{i.nome}</span>
                    {i.documento ? <span className="text-xs text-conteudo-muted">{i.documento}</span> : null}
                    {rotuloDoGrupo(i.cnpjs_no_grupo) ? <span className="text-xs text-conteudo-muted">{rotuloDoGrupo(i.cnpjs_no_grupo)}</span> : null}
                  </span>
                  <span className="text-sm">{i.explicacao}</span>
                  <span className="flex flex-wrap gap-3 text-xs">
                    {i.fone ? <a className="text-action hover:underline" href={linkDoTelefone(i.fone)}>{i.fone}</a> : null}
                    {i.email ? <a className="text-action hover:underline" href={`mailto:${i.email}`}>{i.email}</a> : null}
                  </span>
                </div>
                <button type="button" aria-label={`Registrar contato com ${i.nome}`} onClick={() => onRegistrar(i.empresa)}
                  className="shrink-0 rounded-lg border border-action px-3 py-1.5 text-sm font-semibold text-action hover:bg-action-tint">
                  Registrar contato
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
    </Card>
  );
}
