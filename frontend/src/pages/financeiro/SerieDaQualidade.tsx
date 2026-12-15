import { useEffect, useState } from "react";

import {
  Alert,
  Table,
  TableBody,
  TableCell,
  TableEmpty,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { diaEMes } from "../../lib/datas";
import {
  fetchQualidadeDaConciliacao,
  type QualidadeAoLongoDoTempo,
} from "../../services/conciliacao";
import { semanasDaQualidade } from "./qualidadeDaConciliacao";

const SEMANAS = 12;
const COLUNAS = [
  "Semana de",
  "Entrada casada",
  "Saída casada",
  "Baixados",
  "Já pagos no Tiny",
  "Divergentes",
  "Erros",
];

/**
 * Só diretoria (o card que a contém só aparece para ela; a rota também é só dela).
 * A confiabilidade semana a semana: quanto a última rodada da semana casou, pelo valor,
 * e o que deu nas tentativas de baixa no Tiny. Entrega 7 do plano de 15/12/2026.
 */
export default function SerieDaQualidade() {
  const [dados, setDados] = useState<QualidadeAoLongoDoTempo | null>(null);
  const [falhou, setFalhou] = useState(false);

  useEffect(() => {
    let vivo = true;
    fetchQualidadeDaConciliacao(SEMANAS)
      .then((d) => vivo && setDados(d))
      .catch((falha) => {
        console.error("Erro ao carregar a qualidade ao longo do tempo:", falha);
        if (vivo) setFalhou(true);
      });
    return () => {
      vivo = false;
    };
  }, []);

  if (falhou) {
    return (
      <Alert variant="danger">
        Não foi possível carregar a qualidade das últimas semanas.
      </Alert>
    );
  }
  const semanas = dados ? semanasDaQualidade(dados) : [];
  const traco = (n: number | undefined) => (n === undefined ? "—" : String(n));

  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium">Últimas {SEMANAS} semanas</p>
      <p className="text-xs text-conteudo-muted">
        Casamento pelo valor, na última rodada da semana. Baixas: tentativas no
        Tiny pela semana em que foram feitas.
      </p>
      <Table aria-label="Qualidade por semana">
        <TableHead>
          <TableRow>
            {COLUNAS.map((c, i) => (
              <TableHeaderCell
                key={c}
                className={i > 0 ? "text-right" : undefined}
              >
                {c}
              </TableHeaderCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {semanas.length === 0 ? (
            <TableEmpty
              colSpan={COLUNAS.length}
              message={
                dados ? "Sem rodadas nem baixas no período." : "Carregando..."
              }
            />
          ) : (
            semanas.map((s) => (
              <TableRow key={s.semana}>
                <TableCell>{diaEMes(s.semana)}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {s.entrada}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {s.saida}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {traco(s.baixas?.baixado)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {traco(s.baixas?.ja_pago_no_tiny)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {traco(s.baixas?.divergente)}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {traco(s.baixas?.erro)}
                </TableCell>
              </TableRow>
            ))
          )}
        </TableBody>
      </Table>
    </div>
  );
}
