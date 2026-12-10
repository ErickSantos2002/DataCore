import { diaEHora } from "../contas/lancarNoTiny";

/** "Atualizado pelo dbt em DD/MM HH:MM"; sem `dbt_em`, nada. */
export default function RodapeDoDbt({ dbtEm }: { dbtEm: string | null }) {
  if (!dbtEm) return null;
  return (
    <p className="mt-3 text-xs text-conteudo-muted">
      Atualizado pelo dbt em {diaEHora(dbtEm)}
    </p>
  );
}
