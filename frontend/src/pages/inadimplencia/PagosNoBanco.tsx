import { useState } from "react";

import {
  Alert, Badge, Button, Card, Select, Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow,
} from "../../design-system/ui";
import { dataDeCalendario, diaEMes } from "../../lib/datas";
import type { PagosNoBanco as Dados, TituloPagoNoBanco } from "../../services/inadimplencia";
import { formatarMoeda } from "../contas/contas";
import { diaEMesDeBrasilia } from "../contas/lancarNoTiny";
import { ETIQUETA_DO_MOTIVO, separarAntigos, semanasDosTitulos, segundaDaSemana, textoTinyLido } from "./pagosNoBanco";
import type { usePuxarBaixas } from "./usePuxarBaixas";

export const ROTULO_PAGOS_NO_BANCO = "Pago no banco, falta baixar no Tiny";

const titulos = (n: number) => `${n} ${n === 1 ? "título" : "títulos"}`;

/*
 * A lista fixa de baixas pendentes: títulos que o banco recebeu e o Tiny ainda deixa em aberto.
 * É a lista de trabalho do financeiro: filtro por semana, bloco de antigos e o botão que relê o Tiny.
 * Não segue os filtros da aba. Critério e extrato só aparecem quando a API manda (diretoria).
 * Spec: docs/superpowers/specs/2026-12-08-cobranca-pela-conciliacao-design.md
 */

/** Aviso de conciliação velha: com data só para a diretoria (a API manda `rodada_em` só a ela). */
export function AvisoDaConciliacao({ dados }: { dados: Dados }) {
  const { conciliacao } = dados;
  if (conciliacao.atualizada) return null;
  return (
    <Alert variant="warning">
      {conciliacao.rodada_em
        ? `Conciliação desatualizada desde ${diaEMes(conciliacao.rodada_em)}`
        : "Dados do banco desatualizados"}
    </Alert>
  );
}

/** Um aviso por banco cuja leitura do extrato está velha; o nome do banco vem da API. */
function AvisosDosBancos({ dados }: { dados: Dados }) {
  return (
    <>
      {dados.conciliacao.bancos_parados.map((b) => (
        <Alert key={b.banco} variant="warning">
          {b.atualizado_em
            ? `Banco ${b.banco} sem leitura desde ${diaEMesDeBrasilia(b.atualizado_em)}`
            : `Banco ${b.banco} sem leitura`}
        </Alert>
      ))}
    </>
  );
}

/** A tabela de baixas; critério e extrato só aparecem quando a API manda (diretoria). */
function TabelaDeBaixas({ titulos: linhas }: { titulos: TituloPagoNoBanco[] }) {
  const daGestao = linhas.some((t) => t.criterio !== null);
  return (
    <Table>
      <TableHead>
        <TableRow>
          {["Cliente", "Título", "Histórico", "Vencimento", "Valor", "Pago no banco",
            ...(daGestao ? ["Critério", "Contraparte no extrato"] : [])].map((c) => (
            <TableHeaderCell key={c}>{c}</TableHeaderCell>
          ))}
        </TableRow>
      </TableHead>
      <TableBody>
        {linhas.map((t) => (
          <TableRow key={t.id}>
            <TableCell className="min-w-[220px]">
              <p className="font-medium">{t.cliente}</p>
              {t.documento ? <p className="font-mono text-xs text-conteudo-muted">{t.documento}</p> : null}
            </TableCell>
            <TableCell className="whitespace-nowrap">
              <p className="font-mono text-xs">{t.numero ?? "—"}</p>
              {t.nota ? <Badge variant="info" className="mt-1">{t.nota}</Badge> : null}
            </TableCell>
            <TableCell muted className="max-w-[280px] text-xs">
              <p className="line-clamp-2" title={t.historico ?? undefined}>{t.historico ?? "—"}</p>
            </TableCell>
            <TableCell muted className="whitespace-nowrap font-mono text-xs">{dataDeCalendario(t.vencimento)}</TableCell>
            <TableCell className="whitespace-nowrap font-mono font-semibold text-action">{formatarMoeda(t.valor)}</TableCell>
            <TableCell className="whitespace-nowrap">
              <p className="font-mono text-xs">{dataDeCalendario(t.pago_em)}</p>
              <p className="text-xs text-conteudo-muted">{t.banco ?? "—"}</p>
              {t.fora_da_baixa_automatica ? (
                <Badge variant={ETIQUETA_DO_MOTIVO[t.fora_da_baixa_automatica].variante} className="mt-1">
                  {ETIQUETA_DO_MOTIVO[t.fora_da_baixa_automatica].texto}
                </Badge>
              ) : null}
            </TableCell>
            {daGestao ? (
              <>
                <TableCell muted className="font-mono text-xs">{t.criterio}</TableCell>
                <TableCell muted className="max-w-[220px] text-xs">{t.contraparte ?? t.descricao ?? "—"}</TableCell>
              </>
            ) : null}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

const soma = (linhas: TituloPagoNoBanco[]) => linhas.reduce((total, t) => total + t.valor, 0);

/** Os títulos com mais de 90 dias: recolhidos, porque costumam ser sobra de conciliação a conferir. */
function BlocoDeAntigos({ antigos }: { antigos: TituloPagoNoBanco[] }) {
  const [aberto, setAberto] = useState(false);
  if (antigos.length === 0) return null;
  return (
    <div className="flex flex-col gap-3 border-t border-borda pt-4">
      <button type="button" aria-expanded={aberto} onClick={() => setAberto((v) => !v)}
        className="self-start text-left text-sm font-semibold text-conteudo-heading focus-visible:outline-none focus-visible:ring-2">
        {`Antigos — mais de 90 dias, conferir (${antigos.length} · ${formatarMoeda(soma(antigos))})`}
      </button>
      {aberto ? <TabelaDeBaixas titulos={antigos} /> : null}
    </div>
  );
}

/** A lista de baixas: o que o financeiro precisa para dar a baixa no Tiny. Recolhe pelo título. */
export function ListaPagosNoBanco({ dados, puxar }: {
  dados: Dados; puxar: Pick<ReturnType<typeof usePuxarBaixas>, "aberto" | "enviando" | "pedir">;
}) {
  const [recolhida, setRecolhida] = useState(false);
  const [semana, setSemana] = useState("");
  const agora = new Date();
  const { principais, antigos } = separarAntigos(dados.titulos, agora);
  const semanas = semanasDosTitulos(principais);
  // Depois de uma baixa a semana escolhida pode esvaziar: ela segue no seletor para a lista
  // dizer "nada nesta semana" em vez de o seletor trocar de valor sozinho.
  const opcoes = semana && !semanas.some((s) => s.value === semana)
    ? [{ value: semana, label: `Semana de ${diaEMes(semana)}` }, ...semanas] : semanas;
  const visiveis = semana ? principais.filter((t) => segundaDaSemana(t.pago_em) === semana) : principais;
  const puxando = puxar.aberto || puxar.enviando;

  return (
    <Card>
      <section aria-label={ROTULO_PAGOS_NO_BANCO} className="flex flex-col gap-4">
        <header className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h3 className="text-sm font-semibold text-conteudo-heading">
              <button type="button" aria-expanded={!recolhida} onClick={() => setRecolhida((v) => !v)}
                className="text-left focus-visible:outline-none focus-visible:ring-2">
                {ROTULO_PAGOS_NO_BANCO}
              </button>
            </h3>
            <p className="text-xs text-conteudo-muted">
              O dinheiro já entrou no banco e o título segue aberto no Tiny. Dê a baixa com a data e o banco abaixo.
            </p>
            <p className="text-xs text-conteudo-muted">{textoTinyLido(dados.tiny_lido_em, agora)}</p>
          </div>
          <div className="flex flex-col items-end gap-2">
            <span className="font-mono text-sm font-semibold">
              {titulos(visiveis.length)} · {formatarMoeda(soma(visiveis))}
            </span>
            <Button type="button" variant="secondary" size="sm" disabled={puxando} onClick={() => void puxar.pedir()}>
              {puxando ? "Puxando do Tiny…" : "Puxar baixas do Tiny"}
            </Button>
          </div>
        </header>

        {recolhida ? null : (
          <>
            <AvisosDosBancos dados={dados} />
            {semanas.length > 0 || semana ? (
              <div className="w-48">
                <Select label="Semana" placeholder="Todas as semanas" options={opcoes} value={semana}
                  onChange={(e) => setSemana(e.target.value)} />
              </div>
            ) : null}
            {visiveis.length === 0 ? (
              <p className="py-4 text-center text-conteudo-muted">
                {semana
                  ? "Nenhum título pago no banco esperando baixa nesta semana."
                  : "Nenhum título pago no banco esperando baixa."}
              </p>
            ) : (
              <TabelaDeBaixas titulos={visiveis} />
            )}
            <BlocoDeAntigos antigos={antigos} />
          </>
        )}
      </section>
    </Card>
  );
}
