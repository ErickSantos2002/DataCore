import { useEffect, useMemo, useState } from "react";

import {
  Alert,
  Badge,
  Card,
  Checkbox,
  Icon,
  Select,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { formatarDinheiroAbreviado } from "../../lib/dinheiro";
import { diaEMes } from "../../lib/datas";
import { formatarMoeda } from "./contas";
import {
  ROTULO_DA_PRIORIDADE,
  diaEHora,
  diaEMesDeBrasilia,
  semanasDaLista,
  sugestaoOuNatureza,
} from "./lancarNoTiny";
import {
  fetchLancarNoTiny,
  type FiltrosDeLancar,
  type ItemParaLancar,
  type LancarNoTiny as Dados,
} from "../../services/lancarNoTiny";

const TITULO = "Lançar no Tiny";
const ERRO = "Não foi possível carregar o que falta lançar no Tiny.";

const saidas = (n: number) => `${n} ${n === 1 ? "saída" : "saídas"}`;

/**
 * Busca por chave, como o `useBusca` da Inadimplência: trocar o filtro busca de novo e a
 * lista anterior fica à mostra enquanto a nova chega (o bloco não pisca vazio a cada clique).
 * `atualizando` diz que a lista à mostra é a do filtro anterior — sem isso, marcar
 * "incluir baixa" parecia não ter feito nada até a resposta chegar.
 */
function useLancarNoTiny(filtros: FiltrosDeLancar) {
  const chave = JSON.stringify(filtros);
  const [estado, setEstado] = useState<{
    chave: string;
    dado: Dados | null;
    erro: string | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchLancarNoTiny(JSON.parse(chave))
      .then((dado) => vivo && setEstado({ chave, dado, erro: null }))
      .catch((falha) => {
        console.error(ERRO, falha);
        if (vivo) setEstado({ chave, dado: null, erro: ERRO });
      });
    return () => {
      vivo = false;
    };
  }, [chave]);

  return {
    dado: estado?.dado ?? null,
    erro: estado?.chave === chave ? estado.erro : null,
    atualizando: estado !== null && estado.chave !== chave,
  };
}

/**
 * O bloco do topo da Contas a Pagar: as saídas que o banco mostra e o Tiny não tem conta,
 * para o Financeiro lançar. Fica aqui, e não no Gerenciamento Financeiro, porque o papel
 * financeiro não enxerga aquela tela.
 * Spec: docs/superpowers/specs/2026-12-09-lancar-no-tiny-design.md (Parte 3).
 */
export function LancarNoTiny() {
  const [aberto, setAberto] = useState(true);
  const [incluirBaixa, setIncluirBaixa] = useState(false);
  const [semana, setSemana] = useState("");
  const semanas = useMemo(() => semanasDaLista(new Date()), []);

  const filtros = useMemo<FiltrosDeLancar>(
    () => ({
      prioridade: incluirBaixa ? ["alta", "media", "baixa"] : ["alta", "media"],
      ...(semana ? { semana } : {}),
    }),
    [incluirBaixa, semana],
  );
  const { dado, erro, atualizando } = useLancarNoTiny(filtros);

  const quantidade = dado?.totais.reduce((s, t) => s + t.quantidade, 0) ?? 0;
  const valor = dado?.totais.reduce((s, t) => s + t.valor, 0) ?? 0;

  return (
    <Card>
      <section
        aria-labelledby="lancar-no-tiny-titulo"
        className="flex flex-col gap-4"
      >
        <header className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2
              id="lancar-no-tiny-titulo"
              className="text-base font-semibold text-conteudo-heading"
            >
              <button
                type="button"
                aria-expanded={aberto}
                onClick={() => setAberto((a) => !a)}
                className="inline-flex items-center gap-1 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-focus"
              >
                <Icon
                  name="chevronDown"
                  size={16}
                  className={aberto ? "" : "-rotate-90"}
                />
                {TITULO}
              </button>
            </h2>
            {dado ? (
              <p className="text-sm text-conteudo-muted">
                {saidas(quantidade)} · {formatarDinheiroAbreviado(valor)} sem
                conta no Tiny
              </p>
            ) : null}
          </div>
          <div className="flex items-baseline gap-3">
            {atualizando && dado ? (
              <span role="status" className="text-xs text-conteudo-muted">
                Atualizando…
              </span>
            ) : null}
            {dado?.conciliacao_rodada_em ? (
              <span className="text-xs text-conteudo-muted">
                atualizado na conciliação de{" "}
                {diaEHora(dado.conciliacao_rodada_em)}
              </span>
            ) : null}
          </div>
        </header>

        {erro ? <Alert variant="danger">{erro}</Alert> : null}

        {/* Banco parado deixa a lista "limpa" sem estar: o aviso vem antes dela. */}
        {dado?.bancos_parados.map((b) => (
          <Alert key={b.banco} variant="warning">
            {b.atualizado_em
              ? `${b.banco} sem dados desde ${diaEMesDeBrasilia(b.atualizado_em)} — saídas dele podem estar faltando.`
              : `${b.banco} sem dados — saídas dele podem estar faltando.`}
          </Alert>
        ))}

        {aberto ? (
          <>
            <div className="flex flex-wrap items-end gap-3">
              {dado?.totais.map((t) => (
                <Badge
                  key={t.prioridade}
                  variant={
                    t.prioridade === "alta"
                      ? "danger"
                      : t.prioridade === "media"
                        ? "warning"
                        : "muted"
                  }
                >
                  {`${ROTULO_DA_PRIORIDADE[t.prioridade]} (${t.quantidade} · ${formatarDinheiroAbreviado(t.valor)})`}
                </Badge>
              ))}
              <Checkbox
                label="incluir baixa"
                checked={incluirBaixa}
                onChange={setIncluirBaixa}
              />
              <div className="w-48">
                <Select
                  label="Semana"
                  placeholder="Todas as semanas"
                  options={semanas}
                  value={semana}
                  onChange={(e) => setSemana(e.target.value)}
                />
              </div>
            </div>

            {!dado && !erro ? (
              <div className="flex justify-center py-4">
                <Spinner />
              </div>
            ) : null}

            {dado ? (
              dado.lancar.length === 0 ? (
                <p className="py-4 text-center text-conteudo-muted">
                  Nada para lançar.
                </p>
              ) : (
                <TabelaDeLancar itens={dado.lancar} />
              )
            ) : null}

            {dado && dado.talvez_lancadas.length > 0 ? (
              <section
                aria-labelledby="talvez-lancado-titulo"
                className="flex flex-col gap-2"
              >
                <h3
                  id="talvez-lancado-titulo"
                  className="text-sm font-semibold text-conteudo-heading"
                >
                  Talvez já lançado — confira antes de lançar (
                  {dado.talvez_lancadas.length})
                </h3>
                <TabelaDeTalvez itens={dado.talvez_lancadas} />
              </section>
            ) : null}
          </>
        ) : null}
      </section>
    </Card>
  );
}

function Contraparte({ item }: { item: ItemParaLancar }) {
  return (
    <TableCell className="min-w-[200px]">
      <p className="font-medium">{item.contraparte ?? "—"}</p>
      {item.banco ? (
        <p className="text-xs text-conteudo-muted">{item.banco}</p>
      ) : null}
    </TableCell>
  );
}

function TabelaDeLancar({ itens }: { itens: ItemParaLancar[] }) {
  return (
    <Table>
      <TableHead>
        <TableRow>
          {[
            "Data",
            "Parado",
            "Valor",
            "Contraparte",
            "Descrição",
            "Natureza",
          ].map((c) => (
            <TableHeaderCell key={c}>{c}</TableHeaderCell>
          ))}
        </TableRow>
      </TableHead>
      <TableBody>
        {itens.map((item) => (
          <TableRow key={item.transacao_id}>
            <TableCell muted className="whitespace-nowrap font-mono text-xs">
              {diaEMes(item.data)}
            </TableCell>
            <TableCell muted className="whitespace-nowrap font-mono text-xs">
              {item.dias_parado}d
            </TableCell>
            <TableCell className="whitespace-nowrap font-mono font-semibold text-action">
              {formatarMoeda(item.valor)}
            </TableCell>
            <Contraparte item={item} />
            <TableCell muted className="max-w-[280px] text-xs">
              <p className="line-clamp-2" title={item.descricao ?? undefined}>
                {item.descricao ?? "—"}
              </p>
            </TableCell>
            <TableCell className="text-xs">
              {sugestaoOuNatureza(item)}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function TabelaDeTalvez({ itens }: { itens: ItemParaLancar[] }) {
  return (
    <Table>
      <TableHead>
        <TableRow>
          {["Data", "Valor", "Contraparte", "Conta provável no Tiny"].map(
            (c) => (
              <TableHeaderCell key={c}>{c}</TableHeaderCell>
            ),
          )}
        </TableRow>
      </TableHead>
      <TableBody>
        {itens.map((item) => {
          const t = item.titulo_provavel;
          return (
            <TableRow key={item.transacao_id}>
              <TableCell muted className="whitespace-nowrap font-mono text-xs">
                {diaEMes(item.data)}
              </TableCell>
              <TableCell className="whitespace-nowrap font-mono font-semibold">
                {formatarMoeda(item.valor)}
              </TableCell>
              <Contraparte item={item} />
              <TableCell muted className="text-xs">
                {t
                  ? `→ conta ${t.id} de ${formatarMoeda(t.valor)}${t.vencimento ? `, venc. ${diaEMes(t.vencimento)}` : ""}`
                  : "—"}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
