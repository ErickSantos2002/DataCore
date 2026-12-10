import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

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
  chartTheme,
  corDaSerie,
  useTemaDoGrafico,
} from "../../design-system/chartTheme";
import { formatarDinheiroAbreviado } from "../../lib/dinheiro";
import type { MesPeloBanco as Mes } from "../../services/caixa";
import { percentualInteiro, pontosDoMes } from "./caixa";
import { MESES, formatarMoeda } from "./financeiro";

/** Índices da rampa de séries do `chartTheme`: banco e Tiny em cores distintas. */
const SERIE_BANCO = 1;
const SERIE_TINY = 4;
const ALTURA_DO_GRAFICO = 260;

const FRASE =
  "O banco mostra o dinheiro que entrou e saiu; o Tiny mostra o que foi vendido e gasto no mês. A diferença costuma estar no que ainda vai ser recebido, na dívida e na importação, e no que ainda não foi lançado no Tiny.";

function rotuloDoMes(mes: string): string {
  const [ano, m] = mes.split("-");
  return `${MESES[Number(m) - 1]}/${ano}`;
}

function moedaOuTraco(v: number | null): string {
  return v === null ? "—" : formatarMoeda(v);
}

function qualidade(m: Mes): string {
  return `Saídas: ${percentualInteiro(m.pct_saida_classificada_pelo_tiny)} pelo Tiny · ${percentualInteiro(m.pct_saida_por_palpite)} por palpite · ${percentualInteiro(m.pct_saida_sem_classificacao)} sem classificação`;
}

/** Cada mês pelo extrato (caixa) contra o Tiny (papel). */
export default function MesPeloBanco({ meses }: { meses: Mes[] }) {
  useTemaDoGrafico();
  const linhas = [...meses].sort((a, b) => b.mes.localeCompare(a.mes));
  const pontos = pontosDoMes(meses);

  return (
    <Card>
      <CardTitle className="mb-4">Mês pelo banco × Tiny</CardTitle>
      {linhas.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Ainda não há mês pelo banco.
        </p>
      ) : (
        <>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Mês</TableHeaderCell>
                <TableHeaderCell>Entradas de clientes</TableHeaderCell>
                <TableHeaderCell>Receita no Tiny</TableHeaderCell>
                <TableHeaderCell>Saídas operacionais</TableHeaderCell>
                <TableHeaderCell>Despesa no Tiny</TableHeaderCell>
                <TableHeaderCell>Impostos</TableHeaderCell>
                <TableHeaderCell>Impostos no Tiny</TableHeaderCell>
                <TableHeaderCell>Resultado pelo banco</TableHeaderCell>
                <TableHeaderCell>Resultado no Tiny (sem CMV)</TableHeaderCell>
                <TableHeaderCell>Diferença</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {linhas.map((m) => (
                <TableRow key={m.mes}>
                  <TableCell>
                    <span className="font-medium text-conteudo-heading">
                      {rotuloDoMes(m.mes)}
                    </span>
                    {m.mes_completo === false && (
                      <Badge variant="warning" className="ml-2">
                        mês incompleto
                      </Badge>
                    )}
                    {m.papel_provisorio && (
                      <Badge variant="warning" className="ml-2">
                        papel provisório
                      </Badge>
                    )}
                    <p className="text-xs text-conteudo-muted">
                      {qualidade(m)}
                    </p>
                  </TableCell>
                  <TableCell>{moedaOuTraco(m.entradas_clientes)}</TableCell>
                  <TableCell>{moedaOuTraco(m.receita_bruta_papel)}</TableCell>
                  <TableCell>{moedaOuTraco(m.saidas_operacionais)}</TableCell>
                  <TableCell>
                    {moedaOuTraco(m.despesa_operacional_papel)}
                  </TableCell>
                  <TableCell>{moedaOuTraco(m.impostos)}</TableCell>
                  <TableCell>{moedaOuTraco(m.impostos_papel)}</TableCell>
                  <TableCell>{moedaOuTraco(m.resultado_caixa)}</TableCell>
                  <TableCell>
                    {moedaOuTraco(m.resultado_papel_sem_cmv)}
                  </TableCell>
                  <TableCell>{moedaOuTraco(m.diferenca_resultado)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>

          {pontos.length > 0 && (
            <div className="mt-4">
              <ResponsiveContainer width="100%" height={ALTURA_DO_GRAFICO}>
                <BarChart data={pontos} barCategoryGap="25%">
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
                    formatter={(valor, nome) => [
                      moedaOuTraco(typeof valor === "number" ? valor : null),
                      nome,
                    ]}
                  />
                  <Legend />
                  <Bar
                    dataKey="banco"
                    name="Resultado pelo banco"
                    fill={corDaSerie(SERIE_BANCO)}
                    radius={[4, 4, 0, 0]}
                  />
                  <Bar
                    dataKey="papel"
                    name="Resultado no Tiny (sem CMV)"
                    fill={corDaSerie(SERIE_TINY)}
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}
          <p className="mt-4 text-xs text-conteudo-muted">{FRASE}</p>
        </>
      )}
    </Card>
  );
}
