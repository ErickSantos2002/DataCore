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
import { diaEMes } from "../../lib/datas";
import type { SemanaPeloBanco as Semana } from "../../services/caixa";
import {
  CAMPOS_DA_SEMANA,
  comparacaoDaSemana,
  textoDaVariacao,
  variacaoPercentual,
  type CampoDaSemana,
} from "./caixa";
import { formatarMoeda } from "./financeiro";

const ROTULOS: Record<CampoDaSemana, string> = {
  entradas_clientes: "Entradas de clientes",
  saidas_operacionais: "Saídas operacionais",
  impostos: "Impostos",
  amortizacao_de_divida: "Dívida (amortização)",
  importacao: "Importação",
  dividendos: "Dividendos",
  variacao_extrato: "Variação do extrato",
};

function plural(n: number, singular: string, pluralDe: string): string {
  return `${n} ${n === 1 ? singular : pluralDe}`;
}

function pendencias(s: Semana): string[] {
  return [
    `Pago sem conta no Tiny: ${s.pago_sem_tiny ?? 0} · ${formatarMoeda(
      s.pago_sem_tiny_valor ?? 0,
    )}`,
    `Recebido sem baixa: ${s.recebido_ainda_sem_baixa ?? 0} · ${formatarMoeda(
      s.recebido_ainda_sem_baixa_valor ?? 0,
    )}`,
    `Alertas: ${plural(s.alertas_novos ?? 0, "novo", "novos")} · ${plural(
      s.alertas_altos ?? 0,
      "alto",
      "altos",
    )}`,
  ];
}

/** A última semana completa pelo extrato contra a média das anteriores (até 4). */
export default function SemanaPeloBanco({ semanas }: { semanas: Semana[] }) {
  const { ultima, media, corrente, anteriores } = comparacaoDaSemana(semanas);

  return (
    <Card>
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <CardTitle>Semana pelo banco</CardTitle>
        {ultima && (
          <span className="text-sm text-conteudo-muted">
            Semana de {diaEMes(ultima.semana)} a {diaEMes(ultima.semana_fim)}{" "}
            contra{" "}
            {anteriores === 1
              ? "a semana anterior"
              : `a média das ${anteriores} anteriores`}
          </span>
        )}
      </div>

      {!ultima ? (
        <p className="text-sm text-conteudo-muted">
          Ainda não há semana completa pelo banco.
        </p>
      ) : (
        <>
          {!media && (
            <p className="mb-4 text-sm text-conteudo-muted">
              Sem histórico para comparar.
            </p>
          )}
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Linha</TableHeaderCell>
                <TableHeaderCell>Semana</TableHeaderCell>
                <TableHeaderCell>Média</TableHeaderCell>
                <TableHeaderCell>Variação</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {CAMPOS_DA_SEMANA.map((campo) => {
                const atual = ultima[campo] ?? 0;
                const m = media ? media[campo] : null;
                return (
                  <TableRow key={campo}>
                    <TableCell>{ROTULOS[campo]}</TableCell>
                    <TableCell>{formatarMoeda(atual)}</TableCell>
                    <TableCell>{m === null ? "—" : formatarMoeda(m)}</TableCell>
                    <TableCell>
                      {textoDaVariacao(
                        m === null ? null : variacaoPercentual(atual, m),
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
          <ul className="mt-4 flex flex-col gap-1 text-sm text-conteudo">
            {pendencias(ultima).map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
          {corrente && (
            <p className="mt-2 text-sm text-conteudo-muted">
              Até agora (semana de {diaEMes(corrente.semana)}): entradas de
              clientes {formatarMoeda(corrente.entradas_clientes ?? 0)} · saídas
              operacionais {formatarMoeda(corrente.saidas_operacionais ?? 0)}
            </p>
          )}
        </>
      )}
    </Card>
  );
}
