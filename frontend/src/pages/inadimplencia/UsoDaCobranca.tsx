import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { chartTheme, useTemaDoGrafico } from "../../design-system/chartTheme";
import { Alert, Card, CardTitle, ChartEmpty, KpiCard, Spinner } from "../../design-system/ui";
import { useUsoDaCobranca } from "./useInadimplencia";

/** "AAAA-MM-DD" -> "dd/mm", pelas partes do texto (new Date de ISO é UTC e desloca o dia). */
function diaMes(iso: string): string {
  const [, mes, dia] = iso.split("-");
  return `${dia}/${mes}`;
}

/**
 * O uso da fila de cobrança: o retrato de hoje e o ritmo das últimas semanas.
 * Não segue os filtros da aba — mede a equipe, não os títulos.
 */
export function UsoDaCobranca({ ativo }: { ativo: boolean }) {
  useTemaDoGrafico();
  const { dado: uso, carregando, erro } = useUsoDaCobranca(ativo);

  const dados = (uso?.semanas ?? []).map((s) => ({
    ...s, rotulo: s.parcial ? `${diaMes(s.semana)} (até agora)` : diaMes(s.semana),
  }));
  const naSemana = uso?.semanas.find((s) => s.parcial)?.contatos ?? 0;

  return (
    <div className="flex flex-col gap-4">
      <div>
        <h2 className="text-lg font-semibold">Uso da fila de cobrança</h2>
        <p className="text-xs text-conteudo-muted">
          Como a equipe está usando a cobrança. Esta parte não segue os filtros acima.
        </p>
      </div>
      {carregando && !uso ? <div className="flex justify-center py-8"><Spinner size="lg" /></div> : null}
      {erro ? <Alert variant="danger">{erro}</Alert> : null}
      {uso ? (
        <>
          <div className="grid grid-cols-[repeat(auto-fit,minmax(210px,1fr))] gap-4">
            <KpiCard label="Cobranças abertas sem nenhum contato" value={String(uso.hoje.nunca_contatadas)} tone="perigo"
              note={`de ${uso.hoje.abertas} abertas`} />
            <KpiCard label="Sem contato há mais de 7 dias" value={String(uso.hoje.sem_contato_7_dias)} tone="acao" />
            <KpiCard label="Contatos nesta semana" value={String(naSemana)} />
          </div>
          <Card>
            <CardTitle>Contatos por semana</CardTitle>
            <p className="mb-4 text-xs text-conteudo-muted">
              Cada barra é uma semana (a data é a segunda-feira). A última ainda está em andamento.
            </p>
            {dados.length === 0 ? <ChartEmpty height={256} message="Sem semanas para mostrar." /> : (
              <div className="h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={dados} margin={{ top: 5, right: 10, left: 10, bottom: 5 }}>
                    <CartesianGrid vertical={false} strokeDasharray="3 3" stroke={chartTheme.grid.stroke} />
                    <XAxis dataKey="rotulo" tick={{ fill: chartTheme.axis.stroke, fontSize: 12 }} axisLine={{ stroke: chartTheme.grid.stroke }} />
                    <YAxis allowDecimals={false} tick={{ fill: chartTheme.axis.stroke, fontSize: 12 }} axisLine={{ stroke: chartTheme.grid.stroke }} />
                    <Tooltip separator="" contentStyle={chartTheme.tooltip} itemStyle={chartTheme.tooltipItem}
                      formatter={(_v, _n, p: { payload?: (typeof dados)[number] }) => [
                        p.payload ? `${p.payload.contatos} contatos · ${p.payload.empresas_contatadas} empresas · ${p.payload.promessas} promessas` : "", ""]} />
                    <Bar dataKey="contatos" radius={[3, 3, 0, 0]}>
                      {dados.map((s) => <Cell key={s.semana} fill="var(--action)" fillOpacity={s.parcial ? 0.45 : 1} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            )}
          </Card>
        </>
      ) : null}
    </div>
  );
}
