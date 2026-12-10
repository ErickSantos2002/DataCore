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
import {
  TIPOS_DE_CUSTO,
  mesCorrente,
  mesesDaTabelaDeCusto,
  rotuloDoMesCurto,
  rotuloDoTipoDeCusto,
  type LinhaBancaria,
} from "./custos";
import { formatarMoeda } from "./financeiro";
import RodapeDoDbt from "./RodapeDoDbt";

const NOTA = "Pagamento de fatura não é custo; está em Cartões.";

/** Custo bancário: mês × tipo, com total por linha e por coluna, e o total por banco. */
export default function CustoBancario({
  linhas,
  dbtEm,
}: {
  linhas: LinhaBancaria[];
  dbtEm: string | null;
}) {
  const meses = mesesDaTabelaDeCusto(linhas);
  const noPeriodo = linhas.filter((l) => meses.includes(l.mes));
  // Tipos conhecidos primeiro, na ordem de sempre; um tipo novo do dbt entra no fim.
  const tipos = [
    ...TIPOS_DE_CUSTO,
    ...[...new Set(noPeriodo.map((l) => l.tipo_custo))]
      .filter((t) => !(TIPOS_DE_CUSTO as readonly string[]).includes(t))
      .sort(),
  ];
  const soma = (f: (l: LinhaBancaria) => boolean) =>
    noPeriodo.filter(f).reduce((t, l) => t + l.valor, 0);
  // Linha ausente é mês sem movimento: a célula vazia mostra "—", não R$ 0,00.
  const somaOuTraco = (f: (l: LinhaBancaria) => boolean) =>
    noPeriodo.some(f) ? formatarMoeda(soma(f)) : "—";
  const corrente = mesCorrente(new Date());
  const bancos = [...new Set(noPeriodo.map((l) => l.banco))].sort();

  return (
    <Card>
      <CardTitle className="mb-4">Custo bancário</CardTitle>
      {linhas.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Ainda sem dados do dbt para o custo bancário.
        </p>
      ) : (
        <>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Mês</TableHeaderCell>
                {tipos.map((t) => (
                  <TableHeaderCell key={t}>
                    {rotuloDoTipoDeCusto(t)}
                  </TableHeaderCell>
                ))}
                <TableHeaderCell>Total</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {meses.map((mes) => (
                <TableRow key={mes}>
                  <TableCell>
                    {rotuloDoMesCurto(mes)}
                    {mes === corrente && (
                      <Badge variant="warning" className="ml-2">
                        (parcial)
                      </Badge>
                    )}
                  </TableCell>
                  {tipos.map((t) => (
                    <TableCell key={t}>
                      {somaOuTraco((l) => l.mes === mes && l.tipo_custo === t)}
                    </TableCell>
                  ))}
                  <TableCell>
                    {formatarMoeda(soma((l) => l.mes === mes))}
                  </TableCell>
                </TableRow>
              ))}
              <TableRow>
                <TableCell>
                  <span className="font-medium text-conteudo-heading">
                    Total
                  </span>
                </TableCell>
                {tipos.map((t) => (
                  <TableCell key={t}>
                    {somaOuTraco((l) => l.tipo_custo === t)}
                  </TableCell>
                ))}
                <TableCell>{formatarMoeda(soma(() => true))}</TableCell>
              </TableRow>
            </TableBody>
          </Table>

          <h3 className="mb-2 mt-6 text-sm font-medium text-conteudo-heading">
            Total por banco nos meses da tabela
          </h3>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Banco</TableHeaderCell>
                <TableHeaderCell>Total</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {bancos.map((b) => (
                <TableRow key={b}>
                  <TableCell>{b}</TableCell>
                  <TableCell>
                    {formatarMoeda(soma((l) => l.banco === b))}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          <p className="mt-4 text-xs text-conteudo-muted">{NOTA}</p>
        </>
      )}
      <RodapeDoDbt dbtEm={dbtEm} />
    </Card>
  );
}
