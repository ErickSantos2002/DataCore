import { Alert } from "../../design-system/ui/feedback";
import { nomeDoTrimestre, type TrimestreEmApuracao } from "./trimestre";

/** O aviso de TRIMESTRE_APURACAO fixado, igual no Dashboard e na aba Meta do
 *  Gerenciamento: as duas medem o mesmo trimestre, e só uma avisava. */
export function AvisoDeTrimestreFixado({
  trimestre,
}: {
  trimestre: TrimestreEmApuracao;
}) {
  if (!trimestre.fixado) return null;
  return (
    <Alert variant="warning">
      {`Trimestre fixado em Configurações: ${nomeDoTrimestre(trimestre)}. O painel não está seguindo o calendário.`}
    </Alert>
  );
}
