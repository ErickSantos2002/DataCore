import {
  Badge,
  Card,
  CardTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { dataDeCalendario } from "../../lib/datas";
import type { Divida } from "../../services/custos";
import { rotuloDaOrigem } from "./custos";
import { formatarMoeda } from "./financeiro";
import RodapeDoDbt from "./RodapeDoDbt";

const AVISO =
  "Não some as linhas: o mesmo contrato pode aparecer no Tiny e no extrato.";
const DICA_DO_VENCIMENTO = "parcela paga no banco e não baixada no Tiny?";

function moedaOuTraco(v: number | null): string {
  return v === null ? "—" : formatarMoeda(v);
}

const diaDeBrasilia = new Intl.DateTimeFormat("en-CA", {
  timeZone: "America/Sao_Paulo",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Dívida por linha, do jeito que o dbt montou; o aviso fixo vem antes da tabela. */
export default function DividaDaEmpresa({
  dividas,
  dbtEm,
}: {
  dividas: Divida[];
  dbtEm: string | null;
}) {
  const hoje = diaDeBrasilia.format(new Date());

  return (
    <Card>
      <CardTitle className="mb-4">Dívida</CardTitle>
      {dividas.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Ainda sem dados do dbt para a dívida.
        </p>
      ) : (
        <>
          <p className="mb-3 text-sm text-conteudo-muted">{AVISO}</p>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Origem</TableHeaderCell>
                <TableHeaderCell>Credor</TableHeaderCell>
                <TableHeaderCell>Descrição</TableHeaderCell>
                <TableHeaderCell>Saldo</TableHeaderCell>
                <TableHeaderCell>Parcela</TableHeaderCell>
                <TableHeaderCell>Restantes</TableHeaderCell>
                <TableHeaderCell>Próximo vencimento</TableHeaderCell>
                <TableHeaderCell>Último vencimento</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {dividas.map((d) => {
                const passado =
                  d.origem === "tiny_parcelamento" &&
                  d.proximo_vencimento !== null &&
                  d.proximo_vencimento.slice(0, 10) < hoje;
                return (
                  <TableRow key={d.divida_id}>
                    <TableCell>
                      <span className="font-medium text-conteudo-heading">
                        {rotuloDaOrigem(d.origem)}
                      </span>
                      {d.estimado && (
                        <Badge variant="warning" className="ml-2">
                          estimado
                        </Badge>
                      )}
                      {d.sobrepoe_tiny && (
                        <Badge variant="info" className="ml-2">
                          também no Tiny
                        </Badge>
                      )}
                    </TableCell>
                    <TableCell>{d.credor ?? "—"}</TableCell>
                    <TableCell>{d.descricao ?? "—"}</TableCell>
                    <TableCell>{moedaOuTraco(d.saldo)}</TableCell>
                    <TableCell>{moedaOuTraco(d.parcela_valor)}</TableCell>
                    <TableCell>{d.parcelas_restantes ?? "—"}</TableCell>
                    <TableCell>
                      {dataDeCalendario(d.proximo_vencimento)}
                      {passado && (
                        <p className="text-xs text-conteudo-muted">
                          {DICA_DO_VENCIMENTO}
                        </p>
                      )}
                    </TableCell>
                    <TableCell>
                      {dataDeCalendario(d.ultimo_vencimento)}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </>
      )}
      <RodapeDoDbt dbtEm={dbtEm} />
    </Card>
  );
}
