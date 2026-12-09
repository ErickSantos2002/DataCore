import { useEffect, useState } from "react";

import {
  Alert,
  Card,
  CardTitle,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "../../design-system/ui";
import { fetchRealizado, type LinhaRealizada } from "../../services/caixa";
import { SeletorDeAno } from "./SeletorDeAno";
import {
  MESES,
  formatarMoeda,
  rotuloDaLinhaDoBanco,
  type Ano,
} from "./financeiro";

/** Categoria + doze meses + total. */
const COLUNAS = 14;

/** Célula compacta: são catorze colunas, o padding do primitivo não cabe. */
const CELULA = "px-2 py-2 text-right font-mono tabular-nums";

export interface BalancetePeloBancoProps {
  ano: number;
  onAno: (ano: Ano) => void;
}

interface LinhaDaTabela {
  chave: string;
  valores: number[];
}

const somar = (valores: number[]) => valores.reduce((s, v) => s + v, 0);

/** Uma linha por `linha_dre` do lado pedido, com o valor de cada mês. */
function montarLado(linhas: LinhaRealizada[], lado: string): LinhaDaTabela[] {
  const porChave = new Map<string, number[]>();
  for (const l of linhas) {
    if (l.lado !== lado) continue;
    const mes = Number(l.mes.slice(5, 7)) - 1;
    if (mes < 0 || mes > 11) continue;
    const valores = porChave.get(l.linha_dre) ?? Array(12).fill(0);
    valores[mes] += l.valor;
    porChave.set(l.linha_dre, valores);
  }
  return [...porChave.entries()]
    .map(([chave, valores]) => ({ chave, valores }))
    .sort((a, b) => Math.abs(somar(b.valores)) - Math.abs(somar(a.valores)));
}

/**
 * O balancete do ano pelo extrato: o que entrou e saiu das contas, por linha
 * do DRE e por mês. Mês ainda aberto leva "(parcial)" no cabeçalho.
 */
export function BalancetePeloBanco({ ano, onAno }: BalancetePeloBancoProps) {
  // O resultado guarda o ano a que pertence: ao trocar o ano, o que está no
  // estado deixa de valer e a tela volta a "carregando" sem setState no efeito.
  const [resultado, setResultado] = useState<{
    ano: number;
    linhas: LinhaRealizada[] | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchRealizado(ano)
      .then((r) => vivo && setResultado({ ano, linhas: r.linhas }))
      .catch(() => vivo && setResultado({ ano, linhas: null }));
    return () => {
      vivo = false;
    };
  }, [ano]);

  const atual = resultado?.ano === ano ? resultado : null;
  const linhas = atual?.linhas ?? null;
  const falhou = atual !== null && atual.linhas === null;

  const parcial = new Set<number>();
  for (const l of linhas ?? []) {
    if (!l.mes_completo) parcial.add(Number(l.mes.slice(5, 7)) - 1);
  }

  const entradas = montarLado(linhas ?? [], "entrada");
  const saidas = montarLado(linhas ?? [], "saida");
  const totalDe = (lado: LinhaDaTabela[]) =>
    MESES.map((_, mes) => somar(lado.map((l) => l.valores[mes])));
  const totalEntradas = totalDe(entradas);
  const totalSaidas = totalDe(saidas);

  return (
    <div className="flex flex-col gap-4">
      <Card className="flex flex-wrap items-center gap-4">
        <SeletorDeAno ano={ano} onAno={onAno} />
      </Card>

      {falhou ? (
        <Alert variant="danger">
          Não foi possível carregar o balancete pelo banco. Tente de novo em
          instantes.
        </Alert>
      ) : linhas === null ? (
        <Spinner />
      ) : linhas.length === 0 ? (
        <Card>
          <p className="text-sm text-conteudo-muted">
            Sem extrato bancário neste ano.
          </p>
        </Card>
      ) : (
        <Card padding="none">
          <CardTitle className="px-5 pt-5">
            Balancete pelo banco — {ano}
          </CardTitle>
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell className="min-w-[260px] px-3 py-2 text-left">
                  Linha
                </TableHeaderCell>
                {MESES.map((mes, i) => (
                  <TableHeaderCell key={mes} className="px-2 py-2 text-right">
                    {mes}/{String(ano).slice(2)}
                    {parcial.has(i) ? " (parcial)" : ""}
                  </TableHeaderCell>
                ))}
                <TableHeaderCell className="px-3 py-2 text-right">
                  Total
                </TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              <Secao
                titulo="Entradas"
                tintura="success"
                linhas={entradas}
                totais={totalEntradas}
              />
              <Secao
                titulo="Saídas"
                tintura="danger"
                linhas={saidas}
                totais={totalSaidas}
              />
            </TableBody>
          </Table>
        </Card>
      )}
    </div>
  );
}

function Secao({
  titulo,
  tintura,
  linhas,
  totais,
}: {
  titulo: "Entradas" | "Saídas";
  tintura: "success" | "danger";
  linhas: LinhaDaTabela[];
  totais: number[];
}) {
  const tom = tintura === "success" ? "text-success" : "text-danger";
  const fundo = tintura === "success" ? "bg-tint-success" : "bg-tint-danger";
  const sobre =
    tintura === "success" ? "text-on-tint-success" : "text-on-tint-danger";
  return (
    <>
      <TableRow className={fundo}>
        <TableCell
          colSpan={COLUNAS}
          className={`px-3 py-2 text-sm font-bold uppercase tracking-wide ${sobre}`}
        >
          {titulo}
        </TableCell>
      </TableRow>
      {linhas.map(({ chave, valores }) => (
        <TableRow key={chave}>
          <TableCell className="px-3 py-2">
            {rotuloDaLinhaDoBanco(chave)}
          </TableCell>
          {valores.map((valor, mes) => (
            <TableCell key={mes} className={CELULA}>
              {formatarMoeda(valor)}
            </TableCell>
          ))}
          <TableCell className={`${CELULA} px-3 font-semibold ${tom}`}>
            {formatarMoeda(somar(valores))}
          </TableCell>
        </TableRow>
      ))}
      <TableRow className={`${fundo} font-bold`}>
        <TableCell className={`px-3 py-2 text-sm ${sobre}`}>
          Total de {titulo.toLowerCase()}
        </TableCell>
        {totais.map((valor, mes) => (
          <TableCell key={mes} className={`${CELULA} ${tom}`}>
            {formatarMoeda(valor)}
          </TableCell>
        ))}
        <TableCell className={`${CELULA} px-3 ${tom}`}>
          {formatarMoeda(somar(totais))}
        </TableCell>
      </TableRow>
    </>
  );
}
