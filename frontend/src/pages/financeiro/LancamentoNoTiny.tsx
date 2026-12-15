import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
import { dataDeCalendario } from "../../lib/datas";
import type { LancamentoNoTiny as Dados } from "../../services/caixa";
import { rotuloDaNatureza } from "../contas/lancarNoTiny";
import { pontosDoLancamento, type PontoDoLancamento } from "./caixa";
import { MESES, formatarMoeda } from "./financeiro";
import RodapeDoDbt from "./RodapeDoDbt";

const SERIE = 1;
const ALTURA_DO_GRAFICO = 220;
// Mesma cor da série, atenuada: o mês fora do corte não é comparável com a
// lista; o corrente ainda vai mudar (atenuado de leve e contornado).
const OPACIDADE_FORA_DO_CORTE = 0.3;
const OPACIDADE_PARCIAL = 0.6;

const UMA_CASA = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

function rotuloDoMes(mes: string): string {
  const [ano, m] = mes.split("-");
  return `${MESES[Number(m) - 1]}/${ano}`;
}

function percentual(v: number | null): string {
  return v === null ? "—" : `${UMA_CASA.format(v)}%`;
}

function dias(v: number | null): string {
  if (v === null) return "—";
  return `${v.toLocaleString("pt-BR", { maximumFractionDigits: 1 })} ${v === 1 ? "dia" : "dias"}`;
}

function nomesDasNaturezas(naturezas: string[]): string {
  const nomes = naturezas.map((n) => rotuloDaNatureza(n).toLowerCase());
  return nomes.length < 2
    ? nomes.join("")
    : `${nomes.slice(0, -1).join(", ")} e ${nomes[nomes.length - 1]}`;
}

/**
 * Quanto do que saiu do banco segue sem conta no Tiny, e com que atraso se lança. Mesmo
 * corte da lista "Lançar no Tiny" do Financeiro, para os números baterem.
 */
export default function LancamentoNoTiny({ dados }: { dados: Dados }) {
  useTemaDoGrafico();
  const pontos = pontosDoLancamento(dados.meses);
  const foraDoCorte = pontos.filter((p) => !p.naLista).map((p) => p.rotulo);
  const parcial = pontos.find((p) => p.parcial && p.naLista)?.rotulo;

  return (
    <Card>
      <CardTitle className="mb-4">Lançamento no Tiny</CardTitle>
      {dados.linhas.length === 0 && pontos.length === 0 ? (
        <p className="text-sm text-conteudo-muted">
          Ainda não há lançamento no Tiny para medir.
        </p>
      ) : (
        <>
          {pontos.length > 0 && (
            <div className="mb-4">
              <p className="mb-2 text-sm text-conteudo-muted">
                % do que saiu do banco sem conta no Tiny, por mês
              </p>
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
                    domain={[0, 100]}
                    tickFormatter={(v: number) => `${v}%`}
                    tick={{ fill: chartTheme.axis.stroke, fontSize: 11 }}
                    width={45}
                  />
                  <Tooltip
                    contentStyle={chartTheme.tooltip}
                    itemStyle={chartTheme.tooltipItem}
                    formatter={(valor, _nome, item) => {
                      const ponto = item?.payload as
                        | PontoDoLancamento
                        | undefined;
                      const obs = !ponto
                        ? ""
                        : !ponto.naLista
                          ? " (fora do corte)"
                          : ponto.parcial
                            ? " (parcial)"
                            : "";
                      return [
                        percentual(typeof valor === "number" ? valor : null),
                        `Sem conta no Tiny${obs}`,
                      ];
                    }}
                  />
                  <Bar
                    dataKey="pct"
                    name="Sem conta no Tiny"
                    radius={[4, 4, 0, 0]}
                  >
                    {pontos.map((p) => (
                      <Cell
                        key={p.rotulo}
                        fill={corDaSerie(SERIE)}
                        fillOpacity={
                          !p.naLista
                            ? OPACIDADE_FORA_DO_CORTE
                            : p.parcial
                              ? OPACIDADE_PARCIAL
                              : 1
                        }
                        stroke={p.parcial ? corDaSerie(SERIE) : undefined}
                        strokeDasharray={p.parcial ? "4 3" : undefined}
                      />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              {(foraDoCorte.length > 0 || parcial) && (
                <ul className="mt-2 text-xs text-conteudo-muted">
                  {foraDoCorte.length > 0 && (
                    <li>
                      {foraDoCorte.length === 1
                        ? `${foraDoCorte[0]} fica fora do corte da lista "Lançar no Tiny"`
                        : `${foraDoCorte.join(", ")} ficam fora do corte da lista "Lançar no Tiny"`}{" "}
                      (barra mais clara): só para referência, a tabela abaixo
                      não os inclui.
                    </li>
                  )}
                  {parcial && (
                    <li>
                      {parcial} ainda está em curso (barra tracejada): o
                      número muda até o fim do mês.
                    </li>
                  )}
                </ul>
              )}
            </div>
          )}
          {dados.linhas.length > 0 && (
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Mês</TableHeaderCell>
                  <TableHeaderCell>Natureza</TableHeaderCell>
                  <TableHeaderCell>Saiu do banco</TableHeaderCell>
                  <TableHeaderCell>Sem conta no Tiny</TableHeaderCell>
                  <TableHeaderCell>% sem Tiny</TableHeaderCell>
                  <TableHeaderCell>Mediana até lançar</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {dados.linhas.map((l) => (
                  <TableRow key={`${l.mes}-${l.natureza}`}>
                    <TableCell>{rotuloDoMes(l.mes)}</TableCell>
                    <TableCell>{rotuloDaNatureza(l.natureza)}</TableCell>
                    <TableCell>{formatarMoeda(l.valor_total)}</TableCell>
                    <TableCell>{formatarMoeda(l.valor_sem_tiny)}</TableCell>
                    <TableCell>{percentual(l.pct_sem_tiny)}</TableCell>
                    <TableCell>{dias(l.mediana_dias_ate_lancar)}</TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}
          <p className="mt-4 text-xs text-conteudo-muted">
            O mesmo corte da lista "Lançar no Tiny" do Financeiro: saídas de{" "}
            {nomesDasNaturezas(dados.naturezas)}, desde{" "}
            {dataDeCalendario(dados.inicio)}. Aqui entram todas as prioridades e
            também as que talvez já estejam lançadas, que a lista mostra à
            parte. A mediana conta os dias entre o pagamento e a criação da
            conta no Tiny, só nas lançadas depois. O IOF fica dentro de
            "imposto" no gold, por isso os números podem diferir um pouco da
            lista "Lançar no Tiny".
          </p>
          <RodapeDoDbt dbtEm={dados.dbt_em} />
        </>
      )}
    </Card>
  );
}
