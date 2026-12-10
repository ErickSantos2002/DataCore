import {
  Card,
  CardTitle,
  Progress,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { dataDeCalendario } from "../../lib/datas";
import {
  maioresCategorias,
  mesCompletoMaisRecente,
  moedaOuTraco,
  nomeDoCartao,
  rotuloDoMesCurto,
  ultimosSeisMeses,
} from "./custos";
import type { CartaoPosicao, GastoDeCartao } from "./custos";
import { formatarMoeda } from "./financeiro";
import RodapeDoDbt from "./RodapeDoDbt";

function tomDaBarra(pct: number): "ontrack" | "attention" | "breached" {
  return pct >= 90 ? "breached" : pct >= 70 ? "attention" : "ontrack";
}

/** Cartões da empresa: posição de cada um e o que foi gasto nos últimos meses. */
export default function CartoesDaEmpresa({
  cartoes,
  gastos,
  dbtEm,
}: {
  cartoes: CartaoPosicao[];
  gastos: GastoDeCartao[];
  dbtEm: string | null;
}) {
  const meses = ultimosSeisMeses(gastos);
  // Uma coluna por conta (conta_id); o nome do cartão é só o rótulo, e o
  // banco entra nele quando dois cartões têm o mesmo nome.
  const colunas = [...new Set(gastos.map((g) => g.conta_id))]
    .map((id) => {
      const g = gastos.find((x) => x.conta_id === id)!;
      return { id, nome: nomeDoCartao(g), banco: g.banco };
    })
    .sort((x, y) => x.nome.localeCompare(y.nome) || x.id.localeCompare(y.id))
    .map((c, _, todas) => ({
      ...c,
      rotulo:
        c.banco && todas.filter((o) => o.nome === c.nome).length > 1
          ? `${c.nome} (${c.banco})`
          : c.nome,
    }));
  const valorDe = (mes: string, id: string) =>
    gastos
      .filter((g) => g.mes === mes && g.conta_id === id)
      .reduce((t, g) => t + g.valor, 0);
  // Linha ausente é cartão sem gasto no mês: "—", não R$ 0,00.
  const celula = (mes: string, id: string) =>
    gastos.some((g) => g.mes === mes && g.conta_id === id)
      ? formatarMoeda(valorDe(mes, id))
      : "—";
  const mesDasCategorias = mesCompletoMaisRecente(gastos, new Date());
  const categorias = mesDasCategorias
    ? maioresCategorias(gastos, mesDasCategorias)
    : [];

  return (
    <Card>
      <CardTitle className="mb-4">Cartões</CardTitle>
      {cartoes.length === 0 && gastos.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Ainda sem dados do dbt para os cartões.
        </p>
      ) : (
        <>
          {cartoes.length === 0 ? (
            <p className="text-sm text-conteudo-muted">
              Nenhum cartão vigente.
            </p>
          ) : (
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Cartão</TableHeaderCell>
                  <TableHeaderCell>Limite</TableHeaderCell>
                  <TableHeaderCell>Usado</TableHeaderCell>
                  <TableHeaderCell>% usado</TableHeaderCell>
                  <TableHeaderCell>Vencimento da fatura</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {cartoes.map((c) => (
                  <TableRow key={c.conta_id}>
                    <TableCell>
                      <span className="font-medium text-conteudo-heading">
                        {c.nome ?? "—"}
                      </span>
                      <p className="text-xs text-conteudo-muted">
                        {c.banco ?? "—"}
                      </p>
                    </TableCell>
                    <TableCell>{moedaOuTraco(c.limite)}</TableCell>
                    <TableCell>{moedaOuTraco(c.usado)}</TableCell>
                    <TableCell className="min-w-40">
                      {c.pct_usado === null ? (
                        "—"
                      ) : (
                        <Progress
                          value={c.pct_usado}
                          tone={tomDaBarra(c.pct_usado)}
                          label={`${Math.round(c.pct_usado)}% usado`}
                        />
                      )}
                    </TableCell>
                    <TableCell>
                      {dataDeCalendario(c.vencimento_fatura)}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {meses.length > 0 && (
            <>
              <h3 className="mb-2 mt-6 text-sm font-medium text-conteudo-heading">
                Gastos dos últimos 6 meses
              </h3>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Mês</TableHeaderCell>
                    {colunas.map((c) => (
                      <TableHeaderCell key={c.id}>{c.rotulo}</TableHeaderCell>
                    ))}
                    <TableHeaderCell>Total</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {meses.map((mes) => (
                    <TableRow key={mes}>
                      <TableCell>{rotuloDoMesCurto(mes)}</TableCell>
                      {colunas.map((c) => (
                        <TableCell key={c.id}>{celula(mes, c.id)}</TableCell>
                      ))}
                      <TableCell>
                        {formatarMoeda(
                          colunas.reduce((t, c) => t + valorDe(mes, c.id), 0),
                        )}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </>
          )}

          {mesDasCategorias && categorias.length > 0 && (
            <>
              <h3 className="mb-2 mt-6 text-sm font-medium text-conteudo-heading">
                Maiores categorias de {rotuloDoMesCurto(mesDasCategorias)}
              </h3>
              <Table>
                <TableHead>
                  <TableRow>
                    <TableHeaderCell>Categoria</TableHeaderCell>
                    <TableHeaderCell>Valor</TableHeaderCell>
                    <TableHeaderCell>Maior estabelecimento</TableHeaderCell>
                  </TableRow>
                </TableHead>
                <TableBody>
                  {categorias.map((c) => (
                    <TableRow key={c.categoria}>
                      <TableCell>{c.categoria}</TableCell>
                      <TableCell>{formatarMoeda(c.valor)}</TableCell>
                      <TableCell>{c.maiorEstabelecimento ?? "—"}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </>
          )}
        </>
      )}
      <RodapeDoDbt dbtEm={dbtEm} />
    </Card>
  );
}
