import { useEffect, useMemo, useState } from "react";

import {
  Alert,
  Badge,
  Card,
  Checkbox,
  Icon,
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
  sugestaoOuNatureza,
} from "./lancarNoTiny";
import {
  fetchRecebidoSemConta,
  type FiltrosDeRecebido,
  type ItemRecebido,
  type RecebidoSemConta as Dados,
} from "../../services/recebidoSemConta";

const TITULO = "Recebido sem conta no Tiny";
const ERRO = "Não foi possível carregar as entradas sem conta no Tiny.";

const entradas = (n: number) => `${n} ${n === 1 ? "entrada" : "entradas"}`;

/** Busca por chave: trocar o filtro busca de novo e a lista anterior fica à mostra. */
function useRecebidoSemConta(filtros: FiltrosDeRecebido) {
  const chave = JSON.stringify(filtros);
  const [estado, setEstado] = useState<{
    chave: string;
    dado: Dados | null;
    erro: string | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchRecebidoSemConta(JSON.parse(chave))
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
 * O bloco do topo da Contas a Receber: as entradas de cliente que o banco mostra e o
 * Tiny não tem conta a receber, para o Financeiro lançar.
 *
 * Não é o `LancarNoTiny` parametrizado de propósito: a rota, o tipo (`receber` em vez de
 * `lancar`), o título provável (cliente, não fornecedor) e os textos são outros, e a lista
 * não tem filtro de semana (spec, parte 3). Parametrizar traria um `if` por campo; aqui
 * se reaproveitam as funções puras de `lancarNoTiny.ts`.
 */
export function RecebidoSemConta() {
  const [aberto, setAberto] = useState(true);
  const [incluirBaixa, setIncluirBaixa] = useState(false);

  const filtros = useMemo<FiltrosDeRecebido>(
    () => ({
      prioridade: incluirBaixa ? ["alta", "media", "baixa"] : ["alta", "media"],
    }),
    [incluirBaixa],
  );
  const { dado, erro, atualizando } = useRecebidoSemConta(filtros);

  const quantidade = dado?.totais.reduce((s, t) => s + t.quantidade, 0) ?? 0;
  const valor = dado?.totais.reduce((s, t) => s + t.valor, 0) ?? 0;

  return (
    <Card>
      <section
        aria-labelledby="recebido-sem-conta-titulo"
        className="flex flex-col gap-4"
      >
        <header className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h2
              id="recebido-sem-conta-titulo"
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
                {entradas(quantidade)} · {formatarDinheiroAbreviado(valor)} sem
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

        {dado?.bancos_parados.map((b) => (
          <Alert key={b.banco} variant="warning">
            {b.atualizado_em
              ? `${b.banco} sem dados desde ${diaEMesDeBrasilia(b.atualizado_em)} — entradas dele podem estar faltando.`
              : `${b.banco} sem dados — entradas dele podem estar faltando.`}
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
            </div>

            {!dado && !erro ? (
              <div className="flex justify-center py-4">
                <Spinner />
              </div>
            ) : null}

            {dado ? (
              dado.receber.length === 0 ? (
                <p className="py-4 text-center text-conteudo-muted">
                  Nenhuma entrada de cliente sem conta no Tiny.
                </p>
              ) : (
                <TabelaDeRecebido itens={dado.receber} />
              )
            ) : null}

            {dado && dado.talvez_lancadas.length > 0 ? (
              <section
                aria-labelledby="talvez-recebido-titulo"
                className="flex flex-col gap-2"
              >
                <h3
                  id="talvez-recebido-titulo"
                  className="text-sm font-semibold text-conteudo-heading"
                >
                  Talvez já lançadas — confira antes de lançar (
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

function Cliente({ item }: { item: ItemRecebido }) {
  return (
    <TableCell className="min-w-[200px]">
      <p className="font-medium">{item.contraparte ?? "—"}</p>
      {item.banco ? (
        <p className="text-xs text-conteudo-muted">{item.banco}</p>
      ) : null}
    </TableCell>
  );
}

function TabelaDeRecebido({ itens }: { itens: ItemRecebido[] }) {
  return (
    <Table>
      <TableHead>
        <TableRow>
          {[
            "Data",
            "Parado",
            "Valor",
            "Cliente",
            "Descrição",
            "Documento",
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
            <Cliente item={item} />
            <TableCell muted className="max-w-[280px] text-xs">
              <p className="line-clamp-2" title={item.descricao ?? undefined}>
                {item.descricao ?? "—"}
              </p>
            </TableCell>
            <TableCell muted className="whitespace-nowrap font-mono text-xs">
              {item.documento ?? "—"}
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

function TabelaDeTalvez({ itens }: { itens: ItemRecebido[] }) {
  return (
    <Table>
      <TableHead>
        <TableRow>
          {["Data", "Valor", "Cliente", "Conta provável no Tiny"].map((c) => (
            <TableHeaderCell key={c}>{c}</TableHeaderCell>
          ))}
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
              <Cliente item={item} />
              <TableCell muted className="text-xs">
                {t
                  ? `→ ${t.cliente ?? "conta"} ${t.id} de ${formatarMoeda(t.valor)}, venc. ${diaEMes(t.vencimento)}`
                  : "—"}
              </TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}
