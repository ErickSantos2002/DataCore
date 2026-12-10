import { Badge, Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "../../design-system/ui";
import { dataDeCalendario, diaEMes } from "../../lib/datas";
import type { TituloDaCobranca } from "../../services/inadimplencia";
import { formatarMoeda } from "../contas/contas";
import { SeloDeSituacao } from "../contas/TabelaDeContas";
import { diasDeAtraso } from "./inadimplencia";
import { ROTULO_PAGOS_NO_BANCO } from "./PagosNoBanco";
import { COR_DO_POSSIVEL_PAGAMENTO } from "./TabelaDeEmpresas";

const DIALETO = { chaveQuitado: "recebido" };
const CABECALHO = ["ID Tiny", "Vencimento", "Emissão", "Cliente", "Categoria", "Valor", "Saldo", "Situação", "Atraso"];

/**
 * Os títulos em aberto da empresa, agrupados por filial, com as colunas da tabela
 * de Contas a Receber e mais o Atraso. Os a vencer vão juntos no fim, à parte, e os
 * pagos no banco sem baixa no Tiny por último, riscados e fora dos subtotais.
 */
export function TitulosDaEmpresa({ titulos, hoje }: { titulos: TituloDaCobranca[]; hoje: Date }) {
  const pagos = titulos.filter((t) => t.pago_no_banco_em);
  const abertos = titulos.filter((t) => !t.pago_no_banco_em);
  const vencidos = abertos.filter((t) => diasDeAtraso(t.vencimento, hoje) > 0);
  const aVencer = abertos.filter((t) => diasDeAtraso(t.vencimento, hoje) === 0);
  const porFilial = new Map<string, TituloDaCobranca[]>();
  for (const t of vencidos) {
    // a mesma filial pode vir com o CNPJ pontuado e sem pontuação: agrupa pelos dígitos
    const chave = (t.cliente_cpf_cnpj ?? "").replace(/\D/g, "") || (t.cliente_nome ?? "");
    porFilial.set(chave, [...(porFilial.get(chave) ?? []), t]);
  }
  // dentro da filial, o possível pagamento (bateu, falta conferir) vai para o fim; o sort é estável
  for (const [chave, g] of porFilial) {
    porFilial.set(chave, [...g].sort((a, b) => Number(!!a.possivel_pagamento_em) - Number(!!b.possivel_pagamento_em)));
  }
  const grupos = [...porFilial.entries()].sort(
    (a, b) => b[1].reduce((s, t) => s + t.saldo, 0) - a[1].reduce((s, t) => s + t.saldo, 0),
  );

  if (titulos.length === 0) return <p className="py-8 text-center text-conteudo-muted">Nenhum título em aberto.</p>;
  return (
    <div className="flex flex-col gap-6">
      {grupos.map(([chave, g]) => (
        <Grupo key={chave} titulo={`${g[0].cliente_nome} · ${g[0].cliente_cpf_cnpj ?? ""}`} titulos={g} hoje={hoje} />
      ))}
      {aVencer.length ? <Grupo titulo="A vencer" titulos={aVencer} hoje={hoje} /> : null}
      {pagos.length ? <Grupo titulo={ROTULO_PAGOS_NO_BANCO} titulos={pagos} hoje={hoje} pagos /> : null}
    </div>
  );
}

function Grupo({ titulo, titulos, hoje, pagos = false }: {
  titulo: string; titulos: TituloDaCobranca[]; hoje: Date; pagos?: boolean;
}) {
  // o pago no banco tem saldo no Tiny (falta a baixa), mas não é devido: soma o valor, à parte
  const subtotal = titulos.reduce((s, t) => s + (pagos ? t.valor : t.saldo), 0);
  return (
    <section>
      <div className="mb-2 flex items-baseline justify-between gap-4">
        <h3 className="text-sm font-semibold text-conteudo-heading">{titulo}</h3>
        <span className="font-mono text-sm font-semibold">{formatarMoeda(subtotal)}</span>
      </div>
      <Table>
        <TableHead>
          <TableRow>{CABECALHO.map((c) => <TableHeaderCell key={c}>{c}</TableHeaderCell>)}</TableRow>
        </TableHead>
        <TableBody>
          {titulos.map((t) => {
            const dias = pagos ? 0 : diasDeAtraso(t.vencimento, hoje);
            return (
              <TableRow
                key={t.id}
                className={pagos ? "text-conteudo-muted line-through"
                  : t.possivel_pagamento_em ? COR_DO_POSSIVEL_PAGAMENTO : undefined}
              >
                <TableCell muted className="font-mono text-xs">{t.id_tiny}</TableCell>
                <TableCell muted className="whitespace-nowrap font-mono text-xs">{dataDeCalendario(t.vencimento)}</TableCell>
                <TableCell muted className="whitespace-nowrap font-mono text-xs">{dataDeCalendario(t.emissao)}</TableCell>
                <TableCell className="min-w-[180px]">
                  <p className="font-medium">{t.cliente_nome}</p>
                  {t.cliente_cpf_cnpj ? <p className="font-mono text-xs text-conteudo-muted">{t.cliente_cpf_cnpj}</p> : null}
                </TableCell>
                <TableCell muted>{t.categoria ?? "-"}</TableCell>
                <TableCell className="whitespace-nowrap font-mono font-semibold text-action">{formatarMoeda(t.valor)}</TableCell>
                <TableCell className="whitespace-nowrap font-mono font-semibold">{formatarMoeda(t.saldo)}</TableCell>
                <TableCell>
                  {pagos ? (
                    <span className="inline-block whitespace-nowrap text-xs">pago no banco em {diaEMes(t.pago_no_banco_em)}</span>
                  ) : (
                    <SeloDeSituacao conta={t} dialeto={DIALETO} />
                  )}
                  {t.possivel_pagamento_em ? (
                    <p className="mt-1 whitespace-nowrap text-xs text-conteudo-muted">possível pagamento (banco) em {diaEMes(t.possivel_pagamento_em)}</p>
                  ) : null}
                </TableCell>
                <TableCell>{dias > 0 ? <Badge variant={dias > 30 ? "danger" : "warning"}>{dias} dias</Badge> : "—"}</TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </section>
  );
}
