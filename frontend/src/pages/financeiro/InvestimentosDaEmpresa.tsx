import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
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
  chartTheme,
  corDaSerie,
  useTemaDoGrafico,
} from "../../design-system/chartTheme";
import { dataDeCalendario, diaEMes } from "../../lib/datas";
import { formatarDinheiroAbreviado } from "../../lib/dinheiro";
import type { PosicaoInvestimento, SaldoDiario } from "../../services/custos";
import { taxaLegivel } from "./custos";
import { formatarMoeda } from "./financeiro";
import RodapeDoDbt from "./RodapeDoDbt";

const MINIMO_DE_DATAS = 7;
const ALTURA_DO_GRAFICO = 220;
const SERIE_SALDO = 1;

function moedaOuTraco(v: number | null): string {
  return v === null ? "—" : formatarMoeda(v);
}

/** Saldo somado de todos os investimentos, por data, da mais antiga à mais nova. */
function pontosDoDiario(diario: SaldoDiario[]) {
  const porData = new Map<string, number>();
  for (const d of diario) {
    porData.set(
      d.data_posicao,
      (porData.get(d.data_posicao) ?? 0) + (d.saldo ?? 0),
    );
  }
  return [...porData.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([data, saldo]) => ({ rotulo: diaEMes(data), saldo }));
}

/** Investimentos da empresa: posição de cada um e, com histórico bastante, a evolução do saldo. */
export default function InvestimentosDaEmpresa({
  posicoes,
  diario,
  dbtEm,
}: {
  posicoes: PosicaoInvestimento[];
  diario: SaldoDiario[];
  dbtEm: string | null;
}) {
  useTemaDoGrafico();
  const pontos = pontosDoDiario(diario);

  return (
    <Card>
      <CardTitle className="mb-4">Investimentos</CardTitle>
      {posicoes.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Ainda sem dados do dbt para os investimentos.
        </p>
      ) : (
        <>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Banco</TableHeaderCell>
                <TableHeaderCell>Investimento</TableHeaderCell>
                <TableHeaderCell>Emissor</TableHeaderCell>
                <TableHeaderCell>Saldo</TableHeaderCell>
                <TableHeaderCell>Taxa</TableHeaderCell>
                <TableHeaderCell>Vencimento</TableHeaderCell>
                <TableHeaderCell>Posição</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {posicoes.map((p) => (
                <TableRow key={p.investimento_id}>
                  <TableCell>{p.banco ?? "—"}</TableCell>
                  <TableCell>{p.nome ?? p.subtipo ?? "—"}</TableCell>
                  <TableCell>{p.emissor ?? "—"}</TableCell>
                  <TableCell>{moedaOuTraco(p.saldo)}</TableCell>
                  <TableCell>{taxaLegivel(p.taxa, p.tipo_taxa)}</TableCell>
                  <TableCell>{dataDeCalendario(p.vencimento)}</TableCell>
                  <TableCell>{diaEMes(p.data_posicao)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          {pontos.length < MINIMO_DE_DATAS ? (
            <p className="mt-4 text-sm text-conteudo-muted">
              Histórico começa em 10/12/2026.
            </p>
          ) : (
            <div
              className="mt-4"
              role="img"
              aria-label="Evolução do saldo dos investimentos"
            >
              <ResponsiveContainer width="100%" height={ALTURA_DO_GRAFICO}>
                <LineChart data={pontos}>
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke={chartTheme.grid.stroke}
                  />
                  <XAxis
                    dataKey="rotulo"
                    tick={{ fill: chartTheme.axis.stroke, fontSize: 12 }}
                  />
                  <YAxis
                    tickFormatter={formatarDinheiroAbreviado}
                    tick={{ fill: chartTheme.axis.stroke, fontSize: 11 }}
                    width={85}
                  />
                  <Tooltip
                    contentStyle={chartTheme.tooltip}
                    formatter={(valor) => [
                      moedaOuTraco(typeof valor === "number" ? valor : null),
                      "Saldo",
                    ]}
                  />
                  <Line
                    type="monotone"
                    dataKey="saldo"
                    name="Saldo"
                    stroke={corDaSerie(SERIE_SALDO)}
                    strokeWidth={2}
                    dot={false}
                    activeDot={{ r: 4 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>
          )}
        </>
      )}
      <RodapeDoDbt dbtEm={dbtEm} />
    </Card>
  );
}
