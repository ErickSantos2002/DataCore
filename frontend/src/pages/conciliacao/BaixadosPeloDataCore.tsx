import React, { useEffect, useState } from "react";

import {
  Alert,
  Badge,
  Card,
  CardTitle,
  Input,
  Pagination,
  Select,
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
import {
  fetchBaixasDoDataCore,
  type BaixaDoDataCore,
  type FiltroDoResultado,
  type PaginaDeBaixas,
  type RecorteDasBaixas,
  type ResultadoDaBaixa,
} from "../../services/conciliacao";

const ROTULO_DO_RESULTADO: Record<ResultadoDaBaixa, string> = {
  baixado: "baixado",
  ja_pago_no_tiny: "já estava pago no Tiny",
  divergente: "divergente",
  erro: "erro",
};

const VARIANTE_DO_RESULTADO: Record<
  ResultadoDaBaixa,
  "success" | "muted" | "warning" | "danger"
> = {
  baixado: "success",
  ja_pago_no_tiny: "muted",
  divergente: "warning",
  erro: "danger",
};

const OPCOES_DO_FILTRO: { value: FiltroDoResultado; label: string }[] = [
  { value: "a_resolver", label: "Resolver no Tiny" },
  { value: "baixado", label: "Baixado" },
  { value: "ja_pago_no_tiny", label: "Já estava pago no Tiny" },
  { value: "divergente", label: "Divergente" },
  { value: "erro", label: "Erro" },
];

// Mesma cor do alerta de perigo: a linha que pede ação manual salta da lista.
const COR_DA_ACAO_MANUAL = "bg-tint-danger";

/** Dia da tentativa no horário de Brasília (é por ele que o período filtra). */
function diaDaTentativa(iso: string): string {
  return new Date(iso).toLocaleDateString("pt-BR", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    timeZone: "America/Sao_Paulo",
  });
}

function LinhaDaBaixa({
  baixa,
  diretoria,
}: {
  baixa: BaixaDoDataCore;
  diretoria: boolean;
}) {
  return (
    <TableRow
      className={baixa.precisa_acao ? COR_DA_ACAO_MANUAL : undefined}
      data-precisa-acao={baixa.precisa_acao ? "true" : undefined}
    >
      <TableCell>
        <div className="flex flex-col">
          <span>{baixa.cliente ?? "—"}</span>
          <span className="text-xs text-conteudo-muted">
            {baixa.numero ? `nº ${baixa.numero}` : `título ${baixa.titulo_id}`}
          </span>
        </div>
      </TableCell>
      <TableCell className="text-right tabular-nums">
        {formatarDinheiro(baixa.valor)}
      </TableCell>
      <TableCell muted>
        {baixa.data_baixa ? dataDeCalendario(baixa.data_baixa) : "—"}
      </TableCell>
      <TableCell muted>{diaDaTentativa(baixa.tentado_em)}</TableCell>
      <TableCell>{baixa.conta_destino ?? "—"}</TableCell>
      <TableCell>
        <div className="flex flex-col gap-1">
          <span className="inline-flex flex-wrap items-center gap-1">
            <Badge variant={VARIANTE_DO_RESULTADO[baixa.resultado]}>
              {ROTULO_DO_RESULTADO[baixa.resultado] ?? baixa.resultado}
            </Badge>
            {baixa.precisa_acao && (
              <Badge variant="danger">resolver no Tiny</Badge>
            )}
          </span>
          {baixa.detalhe && (
            <span className="text-xs text-conteudo-muted">{baixa.detalhe}</span>
          )}
        </div>
      </TableCell>
      {diretoria && (
        <>
          <TableCell muted title={baixa.transacao_id ?? undefined}>
            {baixa.criterio ?? "—"}
          </TableCell>
          <TableCell muted>{baixa.pedido_por ?? "—"}</TableCell>
        </>
      )}
    </TableRow>
  );
}

/**
 * "Baixados pelo DataCore" — o histórico de `operacao.baixas_tiny` (spec
 * 2026-12-15-plano-sistema-open-finance, Entrega 2). O destaque
 * (`precisa_acao`) vem da API e é por título: só a tentativa mais recente com
 * erro, sem baixa posterior. Divergente não pede ação (é a revalidação do job).
 * "Pagamento no banco" é a data do movimento, que vai ao Tiny como data da
 * baixa; o período filtra pela tentativa.
 * Financeiro e diretoria veem; critério e quem pediu só a diretoria — a API
 * nem manda para os outros.
 */
const BaixadosPeloDataCore: React.FC<{ diretoria: boolean }> = ({
  diretoria,
}) => {
  const [resultado, setResultado] = useState<FiltroDoResultado | "">("");
  const [de, setDe] = useState("");
  const [ate, setAte] = useState("");
  const [pagina, setPagina] = useState(1);
  const [lista, setLista] = useState<{
    chave: string;
    dados: PaginaDeBaixas | null;
  } | null>(null);

  const recorte: RecorteDasBaixas = {
    ...(resultado ? { resultado } : {}),
    ...(de ? { de } : {}),
    ...(ate ? { ate } : {}),
    pagina,
  };
  const chave = JSON.stringify(recorte);

  useEffect(() => {
    let vivo = true;
    fetchBaixasDoDataCore(JSON.parse(chave))
      .then((dados) => vivo && setLista({ chave, dados }))
      .catch((falha) => {
        console.error("Erro ao carregar as baixas do DataCore:", falha);
        if (vivo) setLista({ chave, dados: null });
      });
    return () => {
      vivo = false;
    };
  }, [chave]);

  // Filtro novo volta à primeira página, senão o recorte menor fica vazio.
  function filtrar(aplicar: () => void) {
    aplicar();
    setPagina(1);
  }

  const carregando = lista?.chave !== chave;
  const dados = carregando ? null : (lista?.dados ?? null);
  const falhou = !carregando && lista?.dados === null;
  const colunas = diretoria ? 8 : 6;
  const aResolver = dados?.a_resolver ?? 0;

  return (
    <Card padding="lg" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <CardTitle className="mr-auto">Baixados pelo DataCore</CardTitle>
        <Select
          aria-label="Resultado da baixa"
          value={resultado}
          placeholder="Todos os resultados"
          onChange={(e) =>
            filtrar(() =>
              setResultado(e.target.value as FiltroDoResultado | ""),
            )
          }
          options={OPCOES_DO_FILTRO}
        />
        <Input
          type="date"
          aria-label="Tentativas a partir de"
          value={de}
          onChange={(e) => filtrar(() => setDe(e.target.value))}
        />
        <Input
          type="date"
          aria-label="Tentativas até"
          value={ate}
          onChange={(e) => filtrar(() => setAte(e.target.value))}
        />
      </div>

      {aResolver > 0 && (
        <Alert variant="warning" title="Ação manual no Tiny">
          {aResolver === 1
            ? "1 título precisa de ação manual no Tiny"
            : `${aResolver} títulos precisam de ação manual no Tiny`}{" "}
          neste período: a última tentativa do DataCore deu erro e o resultado
          ficou incerto. Confira o título no Tiny e baixe à mão se o dinheiro
          entrou e a conta segue aberta.
        </Alert>
      )}

      {falhou && (
        <Alert variant="danger" title="As baixas não carregaram">
          Não foi possível buscar o histórico de baixas. Tente de novo em
          instantes.
        </Alert>
      )}

      <Table>
        <TableHead>
          <TableRow>
            <TableHeaderCell>Cliente</TableHeaderCell>
            <TableHeaderCell className="text-right">Valor</TableHeaderCell>
            <TableHeaderCell>Pagamento no banco</TableHeaderCell>
            <TableHeaderCell>Tentativa em</TableHeaderCell>
            <TableHeaderCell>Conta do Tiny</TableHeaderCell>
            <TableHeaderCell>Resultado</TableHeaderCell>
            {diretoria && (
              <>
                <TableHeaderCell>Critério</TableHeaderCell>
                <TableHeaderCell>Pedido por</TableHeaderCell>
              </>
            )}
          </TableRow>
        </TableHead>
        <TableBody>
          {carregando ? (
            <TableEmpty colSpan={colunas} message="Carregando baixas..." />
          ) : falhou ? (
            <TableEmpty
              colSpan={colunas}
              message="Não foi possível carregar as baixas."
            />
          ) : !dados || dados.itens.length === 0 ? (
            <TableEmpty
              colSpan={colunas}
              message="Nenhuma baixa neste recorte."
            />
          ) : (
            dados.itens.map((b) => (
              <LinhaDaBaixa key={b.id} baixa={b} diretoria={diretoria} />
            ))
          )}
        </TableBody>
      </Table>
      {dados && (
        <Pagination
          page={pagina}
          pageSize={dados.tamanho}
          total={dados.total}
          itemLabel="baixas"
          onPageChange={setPagina}
        />
      )}
    </Card>
  );
};

export default BaixadosPeloDataCore;
