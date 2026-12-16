import React, { useEffect, useState } from "react";
import { Search } from "lucide-react";

import {
  Alert,
  Badge,
  Card,
  CardTitle,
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
import { dataDeCalendario } from "../../lib/datas";
import { formatarDinheiro } from "../../lib/dinheiro";
import BaixadosPeloDataCore from "./BaixadosPeloDataCore";
import BaixarNoTiny from "./BaixarNoTiny";
import SerieDaQualidade from "./SerieDaQualidade";
import { COR_DO_POSSIVEL_PAGAMENTO } from "../inadimplencia/TabelaDeEmpresas";
import {
  fetchPendencias,
  fetchResumoConciliacao,
  fetchSocio,
  type ItemDePendencia,
  type LadoDaQualidade,
  type QuantidadeEValor,
  type PaginaDePendencias,
  type Palpite,
  type RecorteDePendencias,
  type ResumoConciliacao,
  type RetiradasDoSocio,
  type TipoDaDiretoria,
  type TipoPendencia,
} from "../../services/conciliacao";

const COLUNAS_DA_TABELA = 4;

const ROTULO_DO_TIPO: Record<TipoPendencia, string> = {
  recebido_aberto: "Recebido, aberto no Tiny",
  pago_aberto: "Pago, aberto no Tiny",
  faturado_nao_recebido: "Faturado e não recebido",
  receber_em_aberto: "A receber em aberto",
  nota_sem_titulo: "Nota sem título",
  entrada_sem_titulo: "Entrada sem título",
  saida_sem_titulo: "Saída sem título",
  baixado_sem_movimento: "Baixado sem movimento",
};

// Extrato bruto (inclui aporte e retirada): fora da diretoria a API nem manda.
const TIPOS_DA_DIRETORIA: readonly TipoDaDiretoria[] = [
  "entrada_sem_titulo",
  "saida_sem_titulo",
];

function tiposVisiveis(diretoria: boolean): TipoPendencia[] {
  return (Object.keys(ROTULO_DO_TIPO) as TipoPendencia[]).filter(
    (t) => diretoria || !(TIPOS_DA_DIRETORIA as readonly string[]).includes(t),
  );
}

const CRITERIOS_DE_ENTRADA: [string, string][] = [
  ["R1", "mesmo CNPJ, valor e data"],
  ["R1R", "filial pela raiz do CNPJ"],
  ["R2", "um pagamento, vários títulos"],
  ["R2R", "vários títulos, pela raiz"],
  ["R3", "boleto sem CNPJ (provável)"],
];

const CRITERIOS_DE_SAIDA: [string, string][] = [
  ["P1", "mesmo CNPJ, valor e data"],
  ["P1R", "pela raiz do CNPJ"],
  ["P3", "imposto: valor e data, guia única"],
  ["P2", "valor e data, sem CNPJ (provável)"],
  ["P4", "lote de folha: soma dos salários do dia"],
];

const LEGENDA_DO_CRITERIO: Record<string, string> = Object.fromEntries([
  ...CRITERIOS_DE_ENTRADA,
  ...CRITERIOS_DE_SAIDA,
]);

// Só estes tipos têm movimento: nos outros o filtro de banco não se aplica.
const TIPOS_COM_MOVIMENTO: TipoPendencia[] = [
  "recebido_aberto",
  "pago_aberto",
  "entrada_sem_titulo",
  "saida_sem_titulo",
];

/** "07/12/2026, 13:15" (horário de Brasília) a partir do instante ISO da API. */
function quando(iso: string): string {
  return new Date(iso).toLocaleString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "America/Sao_Paulo",
  });
}

/** Quanto do valor do extrato foi casado; sem valor no lado, não há o que medir. */
function percentual(lado: LadoDaQualidade): string {
  if (!lado.valor) return "—";
  return `${Math.round((lado.valor_casado / lado.valor) * 100)}%`;
}

/** A contagem do tipo no resumo; os tipos da diretoria faltam no resumo cortado. */
function contagem(
  resumo: ResumoConciliacao,
  tipo: TipoPendencia,
): QuantidadeEValor | undefined {
  return (
    resumo.pendencias as Partial<Record<TipoPendencia, QuantidadeEValor>>
  )[tipo];
}

function soma(
  resumo: ResumoConciliacao,
  tipos: TipoPendencia[],
): { quantidade: number; valor: number } {
  return tipos.reduce(
    (acc, t) => ({
      quantidade: acc.quantidade + (contagem(resumo, t)?.quantidade ?? 0),
      valor: acc.valor + (contagem(resumo, t)?.valor ?? 0),
    }),
    { quantidade: 0, valor: 0 },
  );
}

function CardDePendencia({
  rotulo,
  total,
  note,
  regua,
}: {
  rotulo: string;
  total: { quantidade: number; valor: number };
  note?: string;
  /** Linha extra abaixo do card: a régua usada na contagem. */
  regua?: string;
}) {
  const card = (
    <KpiCard
      label={rotulo}
      value={formatarDinheiro(total.valor)}
      note={`${total.quantidade} ${total.quantidade === 1 ? "item" : "itens"}${note ? ` · ${note}` : ""}`}
    />
  );
  if (!regua) return card;
  return (
    <div className="flex flex-col gap-1">
      {card}
      <p className="text-xs text-conteudo-muted">{regua}</p>
    </div>
  );
}

function TabelaDeQualidade({
  titulo,
  lado,
  criterios,
}: {
  titulo: string;
  lado: LadoDaQualidade;
  criterios: [string, string][];
}) {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-sm font-medium">
        {titulo}: {percentual(lado)} casado ({lado.casados} de {lado.movimentos}{" "}
        movimentos)
      </p>
      <Table>
        <TableHead>
          <TableRow>
            <TableHeaderCell>Critério</TableHeaderCell>
            <TableHeaderCell>O que significa</TableHeaderCell>
            <TableHeaderCell className="text-right">Quantidade</TableHeaderCell>
            <TableHeaderCell className="text-right">Valor</TableHeaderCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {criterios.map(([codigo, texto]) => {
            const c = lado.por_criterio[codigo];
            return (
              <TableRow key={codigo}>
                <TableCell>{codigo}</TableCell>
                <TableCell muted>{texto}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {c?.qtd ?? 0}
                </TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatarDinheiro(c?.valor ?? 0)}
                </TableCell>
              </TableRow>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}

function LinhaDoPalpite({ palpite }: { palpite: Palpite }) {
  const categoria = palpite.categoria_sugerida
    ? palpite.categoria_sugerida_peso !== null
      ? `${palpite.categoria_sugerida} (${Math.round(palpite.categoria_sugerida_peso)}%)`
      : palpite.categoria_sugerida
    : null;
  return (
    <span className="flex flex-wrap items-center gap-1 text-xs text-conteudo-muted">
      <span>
        {[palpite.natureza, categoria, `prioridade ${palpite.prioridade}`]
          .filter(Boolean)
          .join(" · ")}
      </span>
      {palpite.recorrente && <Badge variant="muted">recorrente</Badge>}
      {palpite.na_lista_do_financeiro && (
        <Badge variant="warning">na lista do Financeiro</Badge>
      )}
    </span>
  );
}

function LinhaDaPendencia({
  item,
  pintarTodoAchado,
}: {
  item: ItemDePendencia;
  pintarTodoAchado: boolean;
}) {
  const { titulo, movimento } = item;
  // provável: bateu, falta conferir — a API já o manda para o fim da lista. No a receber
  // em aberto (pedido do Nicholson), tudo que já bateu no banco ganha a cor, forte
  // também: ali a cor separa o que baixar do que cobrar.
  const pintada = pintarTodoAchado
    ? item.forca !== null
    : item.forca === "provavel";
  return (
    <TableRow className={pintada ? COR_DO_POSSIVEL_PAGAMENTO : undefined}>
      <TableCell>
        {titulo ? (
          <div className="flex flex-col">
            <span>{titulo.nome ?? "—"}</span>
            <span className="text-xs text-conteudo-muted">
              {[
                titulo.documento,
                titulo.numero ? `nº ${titulo.numero}` : null,
                titulo.vencimento ? dataDeCalendario(titulo.vencimento) : null,
                titulo.liquidacao
                  ? `liquidado ${dataDeCalendario(titulo.liquidacao)}`
                  : null,
              ]
                .filter(Boolean)
                .join(" · ")}
            </span>
          </div>
        ) : (
          "—"
        )}
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {titulo ? formatarDinheiro(titulo.valor) : "—"}
      </TableCell>
      <TableCell>
        {movimento ? (
          <div className="flex flex-col">
            <span>
              {dataDeCalendario(movimento.data)} · {movimento.banco} ·{" "}
              {formatarDinheiro(movimento.valor)}
            </span>
            <span className="text-xs text-conteudo-muted">
              {[movimento.contraparte, movimento.descricao]
                .filter(Boolean)
                .join(" · ")}
            </span>
            {item.palpite && <LinhaDoPalpite palpite={item.palpite} />}
          </div>
        ) : (
          "—"
        )}
      </TableCell>
      <TableCell>
        <span className="inline-flex flex-wrap items-center gap-1">
          {item.forca === "provavel" && (
            <Badge variant="warning">conferir</Badge>
          )}
          {item.forca === "forte" && <Badge variant="muted">forte</Badge>}
          {item.criterio && (
            <span
              className="text-xs text-conteudo-muted"
              title={LEGENDA_DO_CRITERIO[item.criterio] ?? item.criterio}
            >
              {item.criterio}
            </span>
          )}
          {item.vencido && <Badge variant="danger">vencido</Badge>}
        </span>
      </TableCell>
    </TableRow>
  );
}

/**
 * Conciliação — o extrato dos bancos (Open Finance) conferido contra os
 * títulos e as notas do Tiny. Busca os próprios dados ao montar.
 *
 * `diretoria` decide o recorte (spec 2026-12-15-conciliacao-pagina-propria):
 * fora dela não há percentual casado, card Movimento sem título, os tipos
 * entrada/saída sem título, a baixa no Tiny, as retiradas do sócio nem a
 * qualidade do casamento — e as rotas que dariam 403 nem são chamadas. A API
 * corta o mesmo; isto aqui só não pede o que não vai receber.
 */
const AbaConciliacao: React.FC<{ diretoria: boolean }> = ({ diretoria }) => {
  const [resumo, setResumo] = useState<ResumoConciliacao | null>(null);
  const [resumoFalhou, setResumoFalhou] = useState(false);

  const [tipo, setTipo] = useState<TipoPendencia>("recebido_aberto");
  const [banco, setBanco] = useState("");
  const [de, setDe] = useState("");
  const [ate, setAte] = useState("");
  const [digitado, setDigitado] = useState("");
  const [busca, setBusca] = useState("");
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<{
    chave: string;
    dados: PaginaDePendencias | null;
  } | null>(null);
  const [socio, setSocio] = useState<{
    chave: string;
    dados: RetiradasDoSocio | null;
  } | null>(null);

  useEffect(() => {
    let vivo = true;
    fetchResumoConciliacao()
      .then((dados) => vivo && setResumo(dados))
      .catch((falha) => {
        console.error("Erro ao carregar o resumo da conciliação:", falha);
        if (vivo) setResumoFalhou(true);
      });
    return () => {
      vivo = false;
    };
  }, []);

  const temMovimento = TIPOS_COM_MOVIMENTO.includes(tipo);
  const recorte: RecorteDePendencias = {
    tipo,
    banco: (temMovimento && banco) || undefined,
    de: de || undefined,
    ate: ate || undefined,
    busca: busca || undefined,
    pagina,
  };
  const chaveDaLista = JSON.stringify(recorte);

  useEffect(() => {
    let vivo = true;
    fetchPendencias(JSON.parse(chaveDaLista))
      .then((dados) => vivo && setLista({ chave: chaveDaLista, dados }))
      .catch((falha) => {
        console.error("Erro ao carregar as pendências:", falha);
        if (vivo) setLista({ chave: chaveDaLista, dados: null });
      });
    return () => {
      vivo = false;
    };
  }, [chaveDaLista]);

  const chaveDoSocio = JSON.stringify({ de: de || null, ate: ate || null });
  useEffect(() => {
    if (!diretoria) return;
    let vivo = true;
    const filtro = JSON.parse(chaveDoSocio) as {
      de: string | null;
      ate: string | null;
    };
    fetchSocio({ de: filtro.de ?? undefined, ate: filtro.ate ?? undefined })
      .then((dados) => vivo && setSocio({ chave: chaveDoSocio, dados }))
      .catch((falha) => {
        console.error("Erro ao carregar as retiradas do sócio:", falha);
        if (vivo) setSocio({ chave: chaveDoSocio, dados: null });
      });
    return () => {
      vivo = false;
    };
  }, [chaveDoSocio, diretoria]);

  // Todo filtro novo volta à primeira página, senão o recorte menor fica vazio.
  function filtrar(aplicar: () => void) {
    aplicar();
    setPagina(1);
  }

  const carregandoLista = lista?.chave !== chaveDaLista;
  const dadosDaLista = carregandoLista ? null : (lista?.dados ?? null);
  const listaFalhou = !carregandoLista && lista?.dados === null;
  const carregandoSocio = socio?.chave !== chaveDoSocio;
  const dadosDoSocio = carregandoSocio ? null : (socio?.dados ?? null);
  const socioFalhou = !carregandoSocio && socio?.dados === null;

  const rodada = resumo?.rodada ?? null;
  const naListaDoFinanceiro = diretoria
    ? resumo?.pendencias.saida_sem_titulo_na_lista_do_financeiro
    : undefined;
  const qualidade = diretoria ? (rodada?.qualidade ?? null) : null;

  return (
    <div className="flex flex-col gap-4">
      {resumoFalhou && (
        <Alert variant="danger" title="A conciliação não carregou">
          Não foi possível buscar o resumo da conciliação. Tente de novo em
          instantes.
        </Alert>
      )}

      {!resumo && !resumoFalhou && (
        <div className="flex justify-center p-8">
          <Spinner size="lg" />
        </div>
      )}

      {resumo && (
        <>
          <Card padding="lg">
            <p className="text-sm text-conteudo-muted">
              {rodada ? (
                <>
                  Conciliado em {quando(rodada.iniciada_em)}
                  {qualidade && (
                    <>
                      {" · "}
                      {percentual(qualidade.receber)} do dinheiro que entrou e{" "}
                      {percentual(qualidade.pagar)} do que saiu casados com o
                      Tiny
                    </>
                  )}
                </>
              ) : (
                "Ainda não conciliado."
              )}
            </p>
          </Card>

          <div className="grid grid-cols-[repeat(auto-fit,minmax(210px,1fr))] gap-4">
            <CardDePendencia
              rotulo="Baixar no Tiny"
              total={soma(resumo, ["recebido_aberto", "pago_aberto"])}
              note="o dinheiro já passou pelo banco"
            />
            <CardDePendencia
              rotulo="Faturado e não recebido"
              total={resumo.pendencias.faturado_nao_recebido}
              note={`${resumo.pendencias.faturado_nao_recebido_vencido.quantidade} vencidos`}
            />
            <CardDePendencia
              rotulo="Nota sem título"
              total={resumo.pendencias.nota_sem_titulo}
              note={
                resumo.pendencias.nfse_sem_rps?.quantidade
                  ? `${resumo.pendencias.nfse_sem_rps.quantidade} NFS-e sem RPS fora da lista`
                  : undefined
              }
            />
            {diretoria && (
              <CardDePendencia
                rotulo="Movimento sem título"
                total={soma(resumo, ["entrada_sem_titulo", "saida_sem_titulo"])}
                note="entradas e saídas do banco"
                regua={`Sem conta firme no Tiny, últimos 180 dias${resumo.gold_em ? ` · dado do dbt de ${quando(resumo.gold_em)}` : ""}`}
              />
            )}
          </div>
        </>
      )}

      {diretoria && <BaixarNoTiny />}

      {/* financeiro também: o que o job não baixou é ele quem resolve no Tiny */}
      <BaixadosPeloDataCore diretoria={diretoria} />

      <Card padding="lg" className="flex flex-col gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <CardTitle className="mr-auto">Pendências</CardTitle>
          <Select
            aria-label="Tipo de pendência"
            value={tipo}
            onChange={(e) =>
              filtrar(() => setTipo(e.target.value as TipoPendencia))
            }
            options={tiposVisiveis(diretoria).map((value) => {
              const label = ROTULO_DO_TIPO[value];
              const c = resumo ? contagem(resumo, value) : undefined;
              return { value, label: c ? `${label} (${c.quantidade})` : label };
            })}
          />
          <span
            title={
              temMovimento
                ? undefined
                : "Este tipo não tem movimento no banco: o filtro de banco não se aplica"
            }
          >
            <Select
              aria-label="Banco"
              value={banco}
              placeholder="Todos os bancos"
              disabled={!temMovimento}
              onChange={(e) => filtrar(() => setBanco(e.target.value))}
              options={(resumo?.bancos ?? []).map((b) => ({
                value: b,
                label: b,
              }))}
            />
          </span>
          <Input
            type="date"
            aria-label="A partir de"
            value={de}
            onChange={(e) => filtrar(() => setDe(e.target.value))}
          />
          <Input
            type="date"
            aria-label="Até"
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
              aria-label="Buscar pendência"
              placeholder="Nome, documento, nº ou descrição — Enter"
              icon={<Search size={16} />}
              value={digitado}
              onChange={(e) => {
                setDigitado(e.target.value);
                // apagou tudo: o filtro sai sem precisar de Enter
                if (!e.target.value.trim() && busca)
                  filtrar(() => setBusca(""));
              }}
            />
          </form>
        </div>

        {tipo === "saida_sem_titulo" &&
        naListaDoFinanceiro &&
        naListaDoFinanceiro.quantidade > 0 ? (
          <p className="text-sm text-conteudo-muted">
            {naListaDoFinanceiro.quantidade === 1
              ? "Do total, 1 está na lista Lançar no Tiny do Financeiro."
              : `Do total, ${naListaDoFinanceiro.quantidade} estão na lista Lançar no Tiny do Financeiro.`}
          </p>
        ) : null}

        {listaFalhou && (
          <Alert variant="danger" title="As pendências não carregaram">
            Não foi possível buscar a lista. Tente de novo em instantes.
          </Alert>
        )}

        <Table>
          <TableHead>
            <TableRow>
              <TableHeaderCell>Título ou nota</TableHeaderCell>
              <TableHeaderCell className="text-right">Valor</TableHeaderCell>
              <TableHeaderCell>Movimento no banco</TableHeaderCell>
              <TableHeaderCell>Situação</TableHeaderCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {carregandoLista ? (
              <TableEmpty
                colSpan={COLUNAS_DA_TABELA}
                message="Carregando pendências..."
              />
            ) : listaFalhou ? (
              <TableEmpty
                colSpan={COLUNAS_DA_TABELA}
                message="Não foi possível carregar as pendências."
              />
            ) : !dadosDaLista || dadosDaLista.itens.length === 0 ? (
              <TableEmpty
                colSpan={COLUNAS_DA_TABELA}
                message="Nenhuma pendência neste recorte."
              />
            ) : (
              dadosDaLista.itens.map((item, i) => (
                <LinhaDaPendencia
                  key={`${item.titulo?.id ?? item.movimento?.transacao_id ?? "x"}-${i}`}
                  item={item}
                  pintarTodoAchado={tipo === "receber_em_aberto"}
                />
              ))
            )}
          </TableBody>
        </Table>
        {dadosDaLista && (
          <Pagination
            page={pagina}
            pageSize={dadosDaLista.tamanho}
            total={dadosDaLista.total}
            itemLabel="pendências"
            onPageChange={setPagina}
          />
        )}
      </Card>

      {diretoria && (
        <Card padding="lg" className="flex flex-col gap-4">
          <div className="flex flex-wrap items-baseline justify-between gap-2">
            <CardTitle>Retiradas do sócio</CardTitle>
            {dadosDoSocio && (
              <span className="text-lg font-semibold tabular-nums">
                {formatarDinheiro(dadosDoSocio.total)}
              </span>
            )}
          </div>
          {socioFalhou && (
            <Alert
              variant="danger"
              title="As retiradas do sócio não carregaram"
            >
              Não foi possível buscar a lista. Tente de novo em instantes.
            </Alert>
          )}
          <Table>
            <TableHead>
              <TableRow>
                <TableHeaderCell>Data</TableHeaderCell>
                <TableHeaderCell>Banco</TableHeaderCell>
                <TableHeaderCell>Descrição</TableHeaderCell>
                <TableHeaderCell className="text-right">Valor</TableHeaderCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {!dadosDoSocio || dadosDoSocio.itens.length === 0 ? (
                <TableEmpty
                  colSpan={COLUNAS_DA_TABELA}
                  message={
                    carregandoSocio
                      ? "Carregando retiradas..."
                      : "Nenhuma retirada no período."
                  }
                />
              ) : (
                dadosDoSocio.itens.map((m) => (
                  <TableRow key={m.transacao_id}>
                    <TableCell muted>{dataDeCalendario(m.data)}</TableCell>
                    <TableCell>{m.banco}</TableCell>
                    <TableCell>
                      {[m.contraparte, m.descricao]
                        .filter(Boolean)
                        .join(" · ") || "—"}
                    </TableCell>
                    <TableCell className="text-right tabular-nums">
                      {formatarDinheiro(m.valor)}
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </Card>
      )}

      {qualidade && (
        <Card padding="lg" className="flex flex-col gap-4">
          <CardTitle>Qualidade do casamento</CardTitle>
          <TabelaDeQualidade
            titulo="Dinheiro que entrou"
            lado={qualidade.receber}
            criterios={CRITERIOS_DE_ENTRADA}
          />
          <TabelaDeQualidade
            titulo="Dinheiro que saiu"
            lado={qualidade.pagar}
            criterios={CRITERIOS_DE_SAIDA}
          />
          <SerieDaQualidade />
        </Card>
      )}
    </div>
  );
};

export default AbaConciliacao;
