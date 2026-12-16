import { Fragment, useEffect, useState } from "react";

import {
  Alert,
  Card,
  CardTitle,
  KpiCard,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import {
  fetchResultado,
  type AnoDoResultado,
  type LinhaDeMargem,
  type MesDoResultado,
  type RespostaDoResultado,
} from "../../services/resultado";
import { MESES, formatarMoeda, type Ano } from "./financeiro";
import RodapeDoDbt from "./RodapeDoDbt";
import { SeletorDeAno } from "./SeletorDeAno";
import {
  GRUPOS_DA_DESPESA,
  LINHAS_DO_DRE,
  PRIMEIRA_ABAIXO_DA_LINHA,
  formatarPct,
  rotuloDaLinhaDeNegocio,
  rotuloDoEstado,
  type LinhaDoDre,
} from "./resultado";

const ERRO = "Não foi possível carregar o resultado.";

/** Linha + doze meses + ano. */
const COLUNAS = 14;

/** Célula compacta, como a do Balancete: são catorze colunas. */
const CELULA = "px-2 py-2 text-right font-mono tabular-nums";

const FRASE_DA_MARGEM =
  "Margem bruta sobre a receita bruta, antes dos impostos. Serviço não tem custo direto rastreado.";

export interface AbaResultadoProps {
  ano: number;
  onAno: (ano: Ano) => void;
}

/**
 * O Resultado de um ano, lido de `GET /financeiro/resultado`. O estado guarda
 * o ano de cada resposta: trocar de ano mostra o carregamento, e a resposta que
 * chega depois da troca é descartada.
 */
function useResultado(ano: number) {
  const [estado, setEstado] = useState<{
    ano: number;
    dado: RespostaDoResultado | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchResultado(ano)
      .then((dado) => vivo && setEstado({ ano, dado }))
      .catch((falha) => {
        console.error(ERRO, falha);
        if (vivo) setEstado({ ano, dado: null });
      });
    return () => {
      vivo = false;
    };
  }, [ano]);

  const atual = estado?.ano === ano ? estado : null;
  return { dado: atual?.dado ?? null, carregando: atual === null };
}

/** O DRE do ano (mês a mês) e a margem por linha de negócio, só para a diretoria. */
export default function AbaResultado({ ano, onAno }: AbaResultadoProps) {
  const { dado, carregando } = useResultado(ano);
  const seletor = (
    <Card>
      <SeletorDeAno ano={ano} onAno={onAno} />
    </Card>
  );
  if (carregando)
    return (
      <div className="flex flex-col gap-4">
        {seletor}
        <div className="flex justify-center py-12">
          <Spinner size="lg" />
        </div>
      </div>
    );
  if (!dado)
    return (
      <div className="flex flex-col gap-4">
        {seletor}
        <Alert variant="danger">{ERRO}</Alert>
      </div>
    );
  return (
    <div className="flex flex-col gap-4">
      {seletor}
      <NumerosDoAno ano={dado.total_do_ano} meses={dado.meses} />
      <TabelaDoDre dado={dado} ano={ano} />
      <Ressalvas meses={dado.meses} />
      <MargemPorLinha linhas={dado.margem} />
      <RodapeDoDbt dbtEm={dado.dbt_em} />
    </div>
  );
}

function tomDoValor(valor: number): "positivo" | "perigo" | "neutro" {
  if (valor < 0) return "perigo";
  return valor > 0 ? "positivo" : "neutro";
}

function NumerosDoAno({
  ano,
  meses,
}: {
  ano: AnoDoResultado;
  meses: MesDoResultado[];
}) {
  const nomeDo = (estado: MesDoResultado["estado"]) => {
    const m = meses.find((x) => x.estado === estado);
    return m ? MESES[m.mes_numero - 1] : null;
  };
  const emCurso = ano.inclui_mes_em_curso ? nomeDo("em_curso") : null;
  const provisorio = ano.inclui_provisorio ? nomeDo("provisorio") : null;
  const incluidos = [
    emCurso && `${emCurso} em curso`,
    provisorio && `${provisorio} provisório`,
  ].filter(Boolean);
  return (
    <>
      <section
        aria-label="Números do ano"
        className="grid grid-cols-[repeat(auto-fit,minmax(210px,1fr))] gap-4"
      >
        <KpiCard
          label="Receita bruta"
          value={formatarMoeda(ano.receita_bruta)}
          tone="acao"
        />
        <KpiCard
          label="Lucro bruto"
          value={formatarMoeda(ano.lucro_bruto)}
          tone={tomDoValor(ano.lucro_bruto)}
          note={`margem bruta ${formatarPct(ano.margem_bruta_pct)}`}
        />
        <KpiCard
          label="Resultado"
          value={formatarMoeda(ano.resultado)}
          tone={tomDoValor(ano.resultado)}
          note={`margem ${formatarPct(ano.margem_pct)}`}
        />
        <KpiCard
          label="Resultado após dívida"
          value={formatarMoeda(ano.resultado_apos_divida)}
          tone={tomDoValor(ano.resultado_apos_divida)}
        />
      </section>
      {incluidos.length > 0 && (
        <p className="text-xs text-conteudo-muted">
          O ano inclui {incluidos.join(" e ")}.
        </p>
      )}
    </>
  );
}

/** O valor de uma linha num mês; mês futuro é sempre travessão. */
function textoDoMes(linha: LinhaDoDre, mes: MesDoResultado): string {
  if (mes.estado === "futuro") return "—";
  const valor = mes[linha.chave] as number | null;
  if (linha.tipo === "pct") return formatarPct(valor);
  return formatarMoeda(valor ?? 0);
}

function textoDoAno(linha: LinhaDoDre, ano: AnoDoResultado): string {
  const valor = (ano as unknown as Record<string, number | null>)[linha.chave];
  if (linha.tipo === "pct") return formatarPct(valor ?? null);
  return formatarMoeda(valor ?? 0);
}

function tomDoTexto(linha: LinhaDoDre, valor: number | null): string {
  if (linha.tipo === "pct" || valor === null) return "text-conteudo-muted";
  return valor < 0 ? "text-danger" : "";
}

function TabelaDoDre({
  dado,
  ano,
}: {
  dado: RespostaDoResultado;
  ano: number;
}) {
  const [aberto, setAberto] = useState(false);
  const { meses, total_do_ano: total } = dado;
  const doAno = (chave: keyof MesDoResultado) =>
    meses
      .filter((m) => m.estado !== "futuro")
      .reduce((soma, m) => soma + (m[chave] as number), 0);
  const grupos = GRUPOS_DA_DESPESA.filter((g) => doAno(g.chave) !== 0);

  return (
    <Card padding="none">
      <CardTitle className="px-5 pt-5">Resultado — {ano}</CardTitle>
      <Table aria-label="DRE do ano">
        <TableHead>
          <TableRow>
            <TableHeaderCell className="min-w-[220px] px-3 py-2 text-left">
              Linha
            </TableHeaderCell>
            {meses.map((m) => {
              const selo = rotuloDoEstado(m.estado);
              return (
                <TableHeaderCell key={m.mes} className="px-2 py-2 text-right">
                  {MESES[m.mes_numero - 1]}/{String(ano).slice(2)}
                  {selo && (
                    <span className="ml-1 block text-[10px] font-normal normal-case text-on-tint-warning">
                      {selo}
                    </span>
                  )}
                </TableHeaderCell>
              );
            })}
            <TableHeaderCell className="px-3 py-2 text-right">
              Ano
            </TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {LINHAS_DO_DRE.map((linha) => {
            const negrito = linha.tipo === "subtotal" ? "font-bold" : "";
            const expansivel = linha.chave === "despesa_operacional";
            return (
              <Fragment key={linha.chave}>
                {linha.chave === PRIMEIRA_ABAIXO_DA_LINHA && (
                  <TableRow className="bg-surface-elevated">
                    <TableCell
                      colSpan={COLUNAS}
                      className="px-3 py-2 text-xs font-bold uppercase tracking-wide text-conteudo-muted"
                    >
                      Abaixo da linha
                    </TableCell>
                  </TableRow>
                )}
                <TableRow className={negrito}>
                  <TableCell className="px-3 py-2">
                    {expansivel ? (
                      <button
                        type="button"
                        aria-expanded={aberto}
                        onClick={() => setAberto((v) => !v)}
                        className="text-left hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-focus"
                      >
                        {aberto ? "▾" : "▸"} {linha.rotulo}
                      </button>
                    ) : (
                      linha.rotulo
                    )}
                  </TableCell>
                  {meses.map((m) => (
                    <TableCell
                      key={m.mes}
                      className={`${CELULA} ${tomDoTexto(
                        linha,
                        m.estado === "futuro"
                          ? null
                          : (m[linha.chave] as number | null),
                      )}`}
                    >
                      {textoDoMes(linha, m)}
                    </TableCell>
                  ))}
                  <TableCell
                    className={`${CELULA} px-3 font-semibold ${tomDoTexto(
                      linha,
                      (total as unknown as Record<string, number | null>)[
                        linha.chave
                      ] ?? null,
                    )}`}
                  >
                    {textoDoAno(linha, total)}
                  </TableCell>
                </TableRow>
                {expansivel &&
                  aberto &&
                  grupos.map((g) => (
                    <TableRow key={g.chave} className="text-conteudo-muted">
                      <TableCell className="py-2 pl-8 pr-3">
                        {g.rotulo}
                      </TableCell>
                      {meses.map((m) => (
                        <TableCell key={m.mes} className={CELULA}>
                          {m.estado === "futuro"
                            ? "—"
                            : formatarMoeda(m[g.chave] as number)}
                        </TableCell>
                      ))}
                      <TableCell className={`${CELULA} px-3`}>
                        {formatarMoeda(doAno(g.chave))}
                      </TableCell>
                    </TableRow>
                  ))}
              </Fragment>
            );
          })}
        </TableBody>
      </Table>
    </Card>
  );
}

function Ressalvas({ meses }: { meses: MesDoResultado[] }) {
  const itens = meses.flatMap((m) =>
    m.ressalvas.map((frase) => `${MESES[m.mes_numero - 1]} — ${frase}`),
  );
  if (itens.length === 0) return null;
  return (
    <Card>
      <CardTitle className="mb-2">Ressalvas</CardTitle>
      <ul className="list-disc pl-5 text-sm text-conteudo-muted">
        {itens.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </Card>
  );
}

function MargemPorLinha({ linhas }: { linhas: LinhaDeMargem[] }) {
  if (linhas.length === 0) return null;
  const direita = "px-3 py-2 text-right font-mono tabular-nums";
  return (
    <Card padding="none">
      <CardTitle className="px-5 pt-5">Margem por linha</CardTitle>
      <p className="px-5 pb-2 text-xs text-conteudo-muted">{FRASE_DA_MARGEM}</p>
      <Table aria-label="Margem por linha">
        <TableHead>
          <TableRow>
            <TableHeaderCell className="px-3 py-2 text-left">
              Linha
            </TableHeaderCell>
            {[
              "Receita",
              "Participação",
              "CMV",
              "Lucro bruto",
              "Margem bruta",
              "Cobertura do custo",
            ].map((titulo) => (
              <TableHeaderCell key={titulo} className="px-3 py-2 text-right">
                {titulo}
              </TableHeaderCell>
            ))}
          </TableRow>
        </TableHead>
        <TableBody>
          {linhas.map((l) => (
            <TableRow key={`${l.tipo}-${l.linha}`}>
              <TableCell className="px-3 py-2">
                {rotuloDaLinhaDeNegocio(l.linha)}
              </TableCell>
              <TableCell className={direita}>{formatarMoeda(l.receita)}</TableCell>
              <TableCell className={direita}>
                {formatarPct(l.participacao_pct)}
              </TableCell>
              {l.cmv === null ? (
                <TableCell
                  colSpan={4}
                  className="px-3 py-2 text-right text-conteudo-muted"
                >
                  sem custo direto rastreado
                </TableCell>
              ) : (
                <>
                  <TableCell className={direita}>{formatarMoeda(l.cmv)}</TableCell>
                  <TableCell className={direita}>
                    {formatarMoeda(l.lucro_bruto_com_custo ?? 0)}
                  </TableCell>
                  <TableCell className={direita}>
                    {formatarPct(l.margem_bruta_pct)}
                  </TableCell>
                  <TableCell className={direita}>
                    {formatarPct(l.cobertura_custo_pct)}
                  </TableCell>
                </>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Card>
  );
}
