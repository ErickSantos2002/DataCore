import { useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import {
  chartTheme,
  corDaSerie,
  useTemaDoGrafico,
} from "../../design-system/chartTheme";
import {
  Alert,
  Card,
  CardTitle,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { diaEMes } from "../../lib/datas";
import { formatarDinheiroAbreviado } from "../../lib/dinheiro";
import type { ProjecaoDoCaixa } from "../../services/caixa";
import { diaEHora, diaEMesDeBrasilia } from "../contas/lancarNoTiny";
import {
  naoLidoHoje,
  pontosDoGrafico,
  rotuloDaConfianca,
  textoDoMinimo,
  textoDoVies,
} from "./caixa";
import { formatarMoeda } from "./financeiro";

/** Índices da rampa de séries do `chartTheme`: provável em azul, pessimista em vermelho. */
const SERIE_PROVAVEL = 0;
const SERIE_PESSIMISTA = 4;
const ALTURA_DO_GRAFICO = 300;

function horaDoDbt(iso: string): string {
  // "09/12 11:05" -> "11:05 de 09/12"
  const [dia, hora] = diaEHora(iso).split(" ");
  return `${hora} de ${dia}`;
}

function moedaOuTraco(v: number | null): string {
  return v === null ? "—" : formatarMoeda(v);
}

/** O bloco de cima da aba: vai faltar dinheiro nas próximas semanas? */
export default function BlocoDoCaixa({
  projecao,
}: {
  projecao: ProjecaoDoCaixa;
}) {
  useTemaDoGrafico();
  const [tabelaAberta, setTabelaAberta] = useState(false);
  const { saldo, semanas, bancos, dbt_em } = projecao;
  const comSaldo = saldo?.saldo_inicial != null;
  const aviso = comSaldo
    ? textoDoMinimo(projecao.semana_abaixo_do_piso, semanas)
    : null;
  const piso = saldo?.piso_sugerido ?? null;
  const lidoEm = [
    saldo?.saldo_lido_em ? `lido ${diaEHora(saldo.saldo_lido_em)}` : null,
    saldo?.bancos_somados ?? null,
  ]
    .filter(Boolean)
    .join(" · ");
  const agora = new Date();
  const pontos = pontosDoGrafico(semanas, comSaldo);
  const vies = textoDoVies(projecao.vies);

  return (
    <Card>
      {dbt_em && (
        <p className="mb-2 text-xs text-conteudo-muted">
          Dados montados às {horaDoDbt(dbt_em)}
        </p>
      )}
      <CardTitle className="mb-4">Caixa projetado</CardTitle>

      <div className="mb-4 flex flex-wrap items-start gap-8">
        <div>
          <p className="text-sm text-conteudo-muted">Saldo de hoje</p>
          {comSaldo ? (
            <p className="text-2xl font-semibold">
              {formatarMoeda(saldo!.saldo_inicial as number)}
            </p>
          ) : (
            <p className="text-base">
              {saldo?.saldo_motivo ?? "Saldo de hoje indisponível"}
            </p>
          )}
          {comSaldo && lidoEm && (
            <p className="text-xs text-conteudo-muted">{lidoEm}</p>
          )}
        </div>
        {comSaldo && piso !== null && (
          <div>
            <p className="text-sm text-conteudo-muted">Mínimo sugerido</p>
            <p className="text-2xl font-semibold">{formatarMoeda(piso)}</p>
          </div>
        )}
      </div>

      {aviso && (
        <Alert variant="warning" className="mb-4">
          {aviso}
        </Alert>
      )}
      {!comSaldo && (
        <p className="mb-4 text-sm text-conteudo-muted">
          Sem o saldo de hoje não dá para dizer se o caixa fura o mínimo; o
          gráfico mostra quanto entra e sai somado nas próximas semanas.
        </p>
      )}

      <ul className="mb-4 flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {bancos.map((b) => {
          const alerta = naoLidoHoje(b.atualizado_em, agora);
          const texto = b.atualizado_em
            ? `${b.banco} lido em ${diaEMesDeBrasilia(b.atualizado_em)}`
            : `Banco ${b.banco} sem leitura`;
          return (
            <li key={b.banco}>
              <span
                data-destaque={alerta ? "true" : undefined}
                className={
                  alerta ? "font-semibold text-danger" : "text-conteudo-muted"
                }
              >
                {texto}
              </span>
            </li>
          );
        })}
      </ul>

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
            width={80}
          />
          <Tooltip
            contentStyle={chartTheme.tooltip}
            itemStyle={chartTheme.tooltipItem}
            formatter={(v, nome) => [
              typeof v === "number" ? formatarMoeda(v) : "—",
              String(nome),
            ]}
          />
          <Legend />
          {comSaldo && piso !== null && (
            <ReferenceLine
              y={piso}
              stroke={chartTheme.axis.stroke}
              strokeDasharray="4 4"
              label={{
                value: "Mínimo",
                position: "insideTopRight",
                fill: chartTheme.axis.stroke,
                fontSize: 12,
              }}
            />
          )}
          <Line
            type="monotone"
            name="Provável"
            dataKey="provavel"
            stroke={corDaSerie(SERIE_PROVAVEL)}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4 }}
          />
          <Line
            type="monotone"
            name="Pessimista"
            dataKey="pessimista"
            stroke={corDaSerie(SERIE_PESSIMISTA)}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4 }}
          />
        </LineChart>
      </ResponsiveContainer>
      {vies && <p className="mt-2 text-xs text-conteudo-muted">{vies}</p>}

      <button
        type="button"
        className="mt-4 rounded text-sm font-medium text-primary-600 hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-focus"
        aria-expanded={tabelaAberta}
        onClick={() => setTabelaAberta((a) => !a)}
      >
        {tabelaAberta ? "Esconder as semanas" : "Ver as semanas"}
      </button>
      {tabelaAberta && (
        <Table>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Semana de</TableHeaderCell>
              <TableHeaderCell>Entra</TableHeaderCell>
              <TableHeaderCell>Sai</TableHeaderCell>
              <TableHeaderCell>
                {comSaldo ? "Saldo provável" : "Fluxo acumulado provável"}
              </TableHeaderCell>
              <TableHeaderCell>
                {comSaldo ? "Saldo pessimista" : "Fluxo acumulado pessimista"}
              </TableHeaderCell>
              <TableHeaderCell>Confiança</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {semanas.map((s, i) => (
              <TableRow key={s.semana}>
                <TableCell>{diaEMes(s.inicio_semana)}</TableCell>
                <TableCell>{formatarMoeda(s.entrada_total)}</TableCell>
                <TableCell>{formatarMoeda(s.saida_total)}</TableCell>
                <TableCell>{moedaOuTraco(pontos[i].provavel)}</TableCell>
                <TableCell>{moedaOuTraco(pontos[i].pessimista)}</TableCell>
                <TableCell>{rotuloDaConfianca(s.confianca)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
    </Card>
  );
}
