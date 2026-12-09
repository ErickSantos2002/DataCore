import React, { useEffect, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Search } from "lucide-react";

import {
  Alert,
  Badge,
  Card,
  CardTitle,
  ChartEmpty,
  Input,
  KpiCard,
  Pagination,
  Select,
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableEmpty,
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
import {
  formatarDinheiro,
  formatarDinheiroAbreviado,
} from "../../lib/dinheiro";
import {
  fetchExtrato,
  fetchPosicaoBancaria,
  fetchSaldoDiario,
  type BancoDaPosicao,
  type PaginaDoExtrato,
  type PosicaoBancaria,
  type RecorteDoExtrato,
  type SaldoDoDia,
} from "../../services/bancos";
import { ROTULO_DA_CLASSE, avisosDaPosicao, rotuloDaCategoria } from "./bancos";

const ALTURA_DO_GRAFICO = 300;
const DIAS_DO_GRAFICO = [30, 90, 180, 365];
const COLUNAS_DO_EXTRATO = 6;

/** Nulo é "não informado" e sai como travessão; zero é valor e sai como R$ 0,00. */
function dinheiroOuTravessao(valor: number | null | undefined): string {
  return valor === null || valor === undefined ? "—" : formatarDinheiro(valor);
}

/** "uso / limite" do cheque especial; só vira R$ 0,00 quando o banco informou. */
function usoSobreLimite(uso: number | null, limite: number | null): string {
  if (uso === null && limite === null) return "—";
  return `${dinheiroOuTravessao(uso)} / ${dinheiroOuTravessao(limite)}`;
}

function rotuloDoDia(dia: string): string {
  return dataDeCalendario(dia).slice(0, 5);
}

function LinhaDoBanco({ b }: { b: BancoDaPosicao }) {
  if (!b.conectado) {
    return (
      <TableRow>
        <TableCell>{b.banco}</TableCell>
        <TableCell muted colSpan={7}>
          Banco não conectado.
        </TableCell>
      </TableRow>
    );
  }
  return (
    <TableRow>
      <TableCell>{b.banco}</TableCell>
      <TableCell className="text-right tabular-nums">
        {dinheiroOuTravessao(b.conta_corrente)}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {b.aplicacao_entra_no_disponivel
          ? dinheiroOuTravessao(b.aplicacao_automatica)
          : "—"}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {dinheiroOuTravessao(b.investido)}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {usoSobreLimite(b.cheque_especial_usado, b.cheque_especial_limite)}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {usoSobreLimite(b.cartao_fatura, b.cartao_limite)}
      </TableCell>
      <TableCell muted>
        {b.atualizado_na_pluggy
          ? new Date(b.atualizado_na_pluggy).toLocaleString("pt-BR")
          : "—"}
        {b.desatualizado && (
          <Badge variant="warning" className="ml-2">
            desatualizado
          </Badge>
        )}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {b.total === null ? (
          <span className="inline-flex flex-wrap items-center justify-end gap-2">
            —<Badge variant="warning">fora do total</Badge>
          </span>
        ) : (
          dinheiroOuTravessao(b.total)
        )}
      </TableCell>
    </TableRow>
  );
}

/** Uma linha por dia; banco sem lançamento no dia fica sem chave, e `total` nulo vira lacuna. */
function linhasDoGrafico(saldos: SaldoDoDia[]) {
  return saldos.map((s) => ({
    rotulo: rotuloDoDia(s.dia),
    total: s.total,
    ...s.bancos,
  }));
}

function SaldoPorDia({ saldos }: { saldos: SaldoDoDia[] }) {
  const nomes = Array.from(
    new Set(saldos.flatMap((s) => Object.keys(s.bancos))),
  );
  return (
    <ResponsiveContainer width="100%" height={ALTURA_DO_GRAFICO}>
      <LineChart
        data={linhasDoGrafico(saldos)}
        margin={{ top: 5, right: 10, left: 10, bottom: 5 }}
      >
        <CartesianGrid
          strokeDasharray="3 3"
          stroke={chartTheme.grid.stroke}
          vertical={false}
        />
        <XAxis
          dataKey="rotulo"
          tick={{ fill: chartTheme.axis.stroke, fontSize: 12 }}
          axisLine={{ stroke: chartTheme.grid.stroke }}
        />
        <YAxis
          tickFormatter={formatarDinheiroAbreviado}
          tick={{ fill: chartTheme.axis.stroke, fontSize: 12 }}
          width={80}
          axisLine={{ stroke: chartTheme.grid.stroke }}
        />
        <Tooltip
          contentStyle={chartTheme.tooltip}
          itemStyle={chartTheme.tooltipItem}
          formatter={(valor) => formatarDinheiro(Number(valor))}
        />
        <Legend />
        {nomes.map((nome, i) => (
          <Line
            key={nome}
            type="monotone"
            dataKey={nome}
            name={nome}
            stroke={corDaSerie(i + 1)}
            strokeWidth={1.5}
            dot={false}
            connectNulls={false}
          />
        ))}
        {/* connectNulls falso: dia sem total (banco faltando) é lacuna, não zero. */}
        <Line
          type="monotone"
          dataKey="total"
          name="Total"
          stroke={corDaSerie(0)}
          strokeWidth={3}
          dot={false}
          connectNulls={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

/**
 * Bancos — a base bancária vinda do Open Finance (Pluggy): posição por banco,
 * saldo disponível por dia e extrato unificado. Busca os próprios dados ao
 * montar e não depende do carregamento das outras abas. `filtroInicial` só vale
 * na montagem (quem quiser outro filtro remonta a aba com outra `key`).
 */
export interface FiltroInicialDoExtrato {
  de?: string;
  ate?: string;
  busca?: string;
  banco?: string;
}

const AbaBancos: React.FC<{ filtroInicial?: FiltroInicialDoExtrato }> = ({
  filtroInicial,
}) => {
  useTemaDoGrafico();
  const [posicao, setPosicao] = useState<PosicaoBancaria | null>(null);
  const [posicaoFalhou, setPosicaoFalhou] = useState(false);
  const [dias, setDias] = useState(90);
  const [saldos, setSaldos] = useState<{
    dias: number;
    dados: SaldoDoDia[] | null;
  } | null>(null);

  const [banco, setBanco] = useState(filtroInicial?.banco ?? "");
  const [sentido, setSentido] = useState("");
  const [de, setDe] = useState(filtroInicial?.de ?? "");
  const [ate, setAte] = useState(filtroInicial?.ate ?? "");
  const [digitado, setDigitado] = useState(filtroInicial?.busca ?? "");
  const [busca, setBusca] = useState(filtroInicial?.busca ?? "");
  const [pagina, setPagina] = useState(1);
  const [extrato, setExtrato] = useState<{
    chave: string;
    dados: PaginaDoExtrato | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchPosicaoBancaria()
      .then((dados) => vivo && setPosicao(dados))
      .catch((falha) => {
        console.error("Erro ao carregar a posição bancária:", falha);
        if (vivo) setPosicaoFalhou(true);
      });
    return () => {
      vivo = false;
    };
  }, []);

  useEffect(() => {
    let vivo = true;
    fetchSaldoDiario(dias)
      .then((dados) => vivo && setSaldos({ dias, dados }))
      .catch((falha) => {
        console.error("Erro ao carregar o saldo diário:", falha);
        if (vivo) setSaldos({ dias, dados: null });
      });
    return () => {
      vivo = false;
    };
  }, [dias]);

  const recorte: RecorteDoExtrato = {
    banco: banco || undefined,
    sentido: (sentido || undefined) as RecorteDoExtrato["sentido"],
    de: de || undefined,
    ate: ate || undefined,
    busca: busca || undefined,
    pagina,
  };
  const chaveDoExtrato = JSON.stringify(recorte);

  useEffect(() => {
    let vivo = true;
    fetchExtrato(JSON.parse(chaveDoExtrato))
      .then((dados) => vivo && setExtrato({ chave: chaveDoExtrato, dados }))
      .catch((falha) => {
        console.error("Erro ao carregar o extrato:", falha);
        if (vivo) setExtrato({ chave: chaveDoExtrato, dados: null });
      });
    return () => {
      vivo = false;
    };
  }, [chaveDoExtrato]);

  // Todo filtro novo volta à primeira página, senão o recorte menor fica vazio.
  function filtrar(aplicar: () => void) {
    aplicar();
    setPagina(1);
  }

  const carregandoSaldos = saldos?.dias !== dias;
  const carregandoExtrato = extrato?.chave !== chaveDoExtrato;
  const dadosDoExtrato = carregandoExtrato ? null : (extrato?.dados ?? null);
  const extratoFalhou = !carregandoExtrato && extrato?.dados === null;
  const saldosFalharam = !carregandoSaldos && saldos?.dados === null;
  const avisos = posicao ? avisosDaPosicao(posicao, new Date()) : [];
  const foraDoTotal = new Set(posicao?.totais.bancos_fora_do_total ?? []);
  const opcoesDeBanco = (posicao?.bancos ?? [])
    .filter((b) => b.conectado)
    .map((b) => ({ value: b.banco, label: b.banco }));

  return (
    <div className="flex flex-col gap-4">
      {posicaoFalhou && (
        <Alert variant="danger" title="A posição bancária não carregou">
          Não foi possível buscar os saldos dos bancos. Tente de novo em
          instantes.
        </Alert>
      )}

      {!posicao && !posicaoFalhou && (
        <div className="flex justify-center p-8">
          <Spinner size="lg" />
        </div>
      )}

      {posicao && (
        <>
          <Card padding="lg" className="flex flex-col gap-2">
            <p className="text-sm text-conteudo-muted">
              {posicao.atualizado_em
                ? `Atualizado em ${new Date(posicao.atualizado_em).toLocaleString("pt-BR")}`
                : "Ainda sem atualização."}
              {" · "}
              {posicao.bancos
                .map(
                  (b) =>
                    `${b.banco} ${b.conectado ? (b.erro ? "com erro" : "conectado") : "não conectado"}`,
                )
                .join(" · ")}
            </p>
            {avisos.map((aviso) => (
              <Alert key={aviso} variant="warning">
                {aviso}
              </Alert>
            ))}
          </Card>

          <div className="grid grid-cols-[repeat(auto-fit,minmax(210px,1fr))] gap-4">
            <KpiCard
              label="Disponível"
              value={formatarDinheiro(posicao.totais.disponivel)}
              tone="acao"
              note="Saldo em conta (no Santander, com a aplicação automática)"
            />
            <KpiCard
              label="Investido"
              value={formatarDinheiro(posicao.totais.investido)}
              note="CDB, fundos e similares"
            />
            <KpiCard
              label="Faturas de cartão"
              value={formatarDinheiro(posicao.totais.faturas)}
              tone="alerta"
              note="A pagar"
            />
            <KpiCard
              label="Posição líquida"
              value={formatarDinheiro(posicao.totais.posicao_liquida)}
              tone="positivo"
              note="Disponível + investido − faturas"
            />
          </div>

          <Card padding="lg" className="flex flex-col gap-4">
            <CardTitle>Por banco</CardTitle>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Banco</TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Conta
                  </TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Aplic. autom.
                  </TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Investido
                  </TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Cheque esp. (uso / limite)
                  </TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Cartão (fatura / limite)
                  </TableHeaderCell>
                  <TableHeaderCell>Atualizado em</TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Total
                  </TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {posicao.bancos.map((b) => (
                  <LinhaDoBanco key={b.banco} b={b} />
                ))}
              </TableBody>
            </Table>
          </Card>
        </>
      )}

      <Card padding="lg">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-4">
          <CardTitle>Saldo disponível por dia</CardTitle>
          <Select
            aria-label="Período do gráfico"
            value={String(dias)}
            onChange={(e) => setDias(Number(e.target.value))}
            options={DIAS_DO_GRAFICO.map((d) => ({
              value: String(d),
              label: `Últimos ${d} dias`,
            }))}
          />
        </div>
        {saldosFalharam ? (
          <Alert variant="danger" title="O saldo diário não carregou">
            Não foi possível buscar o histórico de saldos. Tente de novo em
            instantes.
          </Alert>
        ) : carregandoSaldos ? (
          <div className="flex justify-center p-8">
            <Spinner />
          </div>
        ) : !saldos?.dados?.length ? (
          <ChartEmpty
            height={ALTURA_DO_GRAFICO}
            message="Ainda sem histórico: o gráfico começa no dia em que a sincronização entrou no ar."
          />
        ) : (
          <SaldoPorDia saldos={saldos.dados} />
        )}
      </Card>

      <Card padding="lg" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <CardTitle className="mr-auto">Extrato</CardTitle>
          <Select
            aria-label="Banco do extrato"
            value={banco}
            placeholder="Todos os bancos"
            onChange={(e) => filtrar(() => setBanco(e.target.value))}
            options={opcoesDeBanco}
          />
          <Select
            aria-label="Sentido do extrato"
            value={sentido}
            placeholder="Entradas e saídas"
            onChange={(e) => filtrar(() => setSentido(e.target.value))}
            options={[
              { value: "entrada", label: "Entradas" },
              { value: "saida", label: "Saídas" },
            ]}
          />
          <Input
            type="date"
            aria-label="Extrato a partir de"
            value={de}
            onChange={(e) => filtrar(() => setDe(e.target.value))}
          />
          <Input
            type="date"
            aria-label="Extrato até"
            value={ate}
            onChange={(e) => filtrar(() => setAte(e.target.value))}
          />
          <form
            className="w-full max-w-xs"
            onSubmit={(evento) => {
              evento.preventDefault();
              filtrar(() => setBusca(digitado.trim()));
            }}
          >
            <Input
              aria-label="Buscar no extrato"
              placeholder="Descrição ou contraparte — Enter"
              icon={<Search size={16} />}
              value={digitado}
              onChange={(e) => setDigitado(e.target.value)}
            />
          </form>
        </div>

        {extratoFalhou && (
          <Alert variant="danger" title="O extrato não carregou">
            Não foi possível buscar os lançamentos. Tente de novo em instantes.
          </Alert>
        )}

        <Table>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Data</TableHeaderCell>
              <TableHeaderCell>Banco</TableHeaderCell>
              <TableHeaderCell>Descrição</TableHeaderCell>
              <TableHeaderCell>Contraparte</TableHeaderCell>
              <TableHeaderCell>Categoria</TableHeaderCell>
              <TableHeaderCell className="text-right">Valor</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {carregandoExtrato ? (
              <TableEmpty
                colSpan={COLUNAS_DO_EXTRATO}
                message="Carregando extrato..."
              />
            ) : extratoFalhou ? (
              <TableEmpty
                colSpan={COLUNAS_DO_EXTRATO}
                message="Não foi possível carregar o extrato."
              />
            ) : !dadosDoExtrato || dadosDoExtrato.itens.length === 0 ? (
              <TableEmpty
                colSpan={COLUNAS_DO_EXTRATO}
                message="Nenhum lançamento encontrado."
              />
            ) : (
              dadosDoExtrato.itens.map((l, i) => {
                const interno = l.classe === "interno";
                return (
                  <TableRow key={`${l.data}-${i}`}>
                    <TableCell muted>{dataDeCalendario(l.data)}</TableCell>
                    <TableCell muted={interno}>{l.banco}</TableCell>
                    <TableCell muted={interno}>{l.descricao ?? "—"}</TableCell>
                    <TableCell muted={interno}>
                      {l.contraparte_nome ?? "—"}
                    </TableCell>
                    <TableCell muted={interno}>
                      <span className="inline-flex flex-wrap items-center gap-1">
                        {rotuloDaCategoria(l.categoria)}
                        {l.classe && l.classe !== "externo" && (
                          <Badge variant="muted">
                            {ROTULO_DA_CLASSE[l.classe]}
                          </Badge>
                        )}
                      </span>
                    </TableCell>
                    <TableCell
                      muted={interno}
                      className="text-right tabular-nums"
                    >
                      {dinheiroOuTravessao(l.valor_caixa)}
                    </TableCell>
                  </TableRow>
                );
              })
            )}
          </TableBody>
        </Table>
        {dadosDoExtrato && (
          <Pagination
            page={pagina}
            pageSize={dadosDoExtrato.por_pagina}
            total={dadosDoExtrato.total}
            itemLabel="lançamentos"
            onPageChange={setPagina}
          />
        )}
      </Card>

      {posicao && (
        <>
          <Card padding="lg" className="flex flex-col gap-4">
            <CardTitle>Investimentos</CardTitle>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Banco</TableHeaderCell>
                  <TableHeaderCell>Aplicação</TableHeaderCell>
                  <TableHeaderCell>Emissor</TableHeaderCell>
                  <TableHeaderCell>Vencimento</TableHeaderCell>
                  <TableHeaderCell className="text-right">Taxa</TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Saldo
                  </TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {posicao.investimentos.length === 0 ? (
                  <TableEmpty colSpan={6} message="Nenhum investimento." />
                ) : (
                  posicao.investimentos.map((inv, i) => (
                    <TableRow key={`${inv.banco}-${i}`}>
                      <TableCell>
                        {inv.banco}
                        {foraDoTotal.has(inv.banco) && (
                          <Badge variant="warning" className="ml-2">
                            fora do total
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell>{inv.nome ?? inv.tipo ?? "—"}</TableCell>
                      <TableCell muted>{inv.emissor ?? "—"}</TableCell>
                      <TableCell muted>
                        {dataDeCalendario(inv.vencimento?.slice(0, 10))}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {inv.taxa === null ? "—" : `${inv.taxa}%`}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {dinheiroOuTravessao(inv.saldo)}
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </Card>

          <Card padding="lg" className="flex flex-col gap-4">
            <CardTitle>Empréstimos</CardTitle>
            <Alert variant="info">
              Lista incompleta: a dívida oficial está no balancete.
            </Alert>
            <Table>
              <TableHead>
                <TableRow>
                  <TableHeaderCell>Banco</TableHeaderCell>
                  <TableHeaderCell>Produto</TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Contratado
                  </TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Saldo devedor
                  </TableHeaderCell>
                  <TableHeaderCell className="text-right">
                    Parcelas
                  </TableHeaderCell>
                  <TableHeaderCell>Vencimento final</TableHeaderCell>
                </TableRow>
              </TableHead>
              <TableBody>
                {posicao.emprestimos.length === 0 ? (
                  <TableEmpty
                    colSpan={6}
                    message="Nenhum empréstimo listado."
                  />
                ) : (
                  posicao.emprestimos.map((e, i) => (
                    <TableRow key={`${e.banco}-${i}`}>
                      <TableCell>
                        {e.banco}
                        {foraDoTotal.has(e.banco) && (
                          <Badge variant="warning" className="ml-2">
                            fora do total
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell>{e.produto ?? "—"}</TableCell>
                      <TableCell className="text-right tabular-nums">
                        {dinheiroOuTravessao(e.valor_contratado)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {dinheiroOuTravessao(e.saldo_devedor)}
                      </TableCell>
                      <TableCell className="text-right tabular-nums">
                        {e.parcelas_total === null
                          ? "—"
                          : `${e.parcelas_pagas ?? 0} / ${e.parcelas_total}`}
                      </TableCell>
                      <TableCell muted>
                        {dataDeCalendario(e.vencimento_final?.slice(0, 10))}
                      </TableCell>
                    </TableRow>
                  ))
                )}
              </TableBody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
};

export default AbaBancos;
