import React, { useCallback, useEffect, useMemo, useState } from "react";

import {
  Alert,
  Card,
  CardTitle,
  Input,
  Select,
  Spinner,
} from "../../design-system/ui";
import { diaLocal } from "../../lib/datas";
import {
  converterParaNumero,
  formatarDinheiro,
  mascaraDeDinheiro,
} from "../../lib/dinheiro";
import { baixarPlanilha } from "../../lib/planilha";
import {
  fetchDadosDaComissao,
  type DadosDaComissaoAPI,
} from "../../services/comissao";
import {
  calcularComissoes,
  lerVendedorDigitado,
  vendedorDigitadoVazio,
  type VendedorDigitado,
} from "./comissaoDeVendas";
import {
  calcularComissaoDeServico,
  equipeDasRegras,
} from "./comissaoDeServico";
import { ComissaoDeServico, type PessoaDigitada } from "./ComissaoDeServico";
import {
  camposDoVendedor,
  lerChaveDoMes,
  mesPadrao,
  mesesDoSeletor,
  paraTexto,
  semCanalDoMes,
  vendedoresDoMes,
} from "./preenchimentoDaComissao";
import { fracaoParaTexto } from "./formularioDeRegras";
import { REGRAS_PADRAO, type RegrasDeComissao } from "./regrasDeComissao";
import { TabelaDeVendedores } from "./TabelaDeVendedores";

/** Os papéis de serviço das regras, já em texto para os campos. */
function equipeInicial(regras: RegrasDeComissao): PessoaDigitada[] {
  return equipeDasRegras(regras.servico).map((pessoa) => ({
    id: pessoa.id,
    nome: pessoa.nome,
    percentual: fracaoParaTexto(pessoa.percentual),
  }));
}

/** "1%", "0,75%" — percentual das regras como a pessoa lê. */
function pct(fracao: number): string {
  return `${fracaoParaTexto(fracao)}%`;
}

export interface AbaComissaoProps {
  /** As regras vigentes (aba "Regras"). Sem elas, as padrão. */
  regras?: RegrasDeComissao;
}

/** Identificador de linha — só precisa ser único dentro da sessão. */
function novoId(): string {
  return `l${Date.now()}${Math.random().toString(36).slice(2, 7)}`;
}

/** O estado de uma busca do mês. */
interface Busca {
  dados: DadosDaComissaoAPI | null;
  carregando: boolean;
  erro: string | null;
}

const MENSAGEM_DE_ERRO =
  "Não foi possível buscar os valores do mês. Os campos continuam liberados para digitar.";

/**
 * Calculadora de Comissão — o fechamento do mês.
 *
 * Desde 03/12/2026 ela se preenche sozinha: escolhido o mês, a tela busca as
 * vendas de cada vendedor por canal, o faturamento da equipe de vendas e o de serviços
 * (`GET /comissao/mes`). Tudo continua editável, porque nota faturada no
 * nome do vendedor errado acontece e o Financeiro corrige à mão.
 *
 * Vendas e serviço têm cada um o seu seletor de mês: os dois fechamentos são
 * independentes, e quem confere um não deveria perder o que ajustou no outro.
 *
 * Nada é gravado: sair da tela perde o que foi digitado, e é por isso que a
 * exportação para Excel existe.
 */
const AbaComissao: React.FC<AbaComissaoProps> = ({
  regras = REGRAS_PADRAO,
}) => {
  const meses = useMemo(() => mesesDoSeletor(new Date()), []);
  const [mesVendas, setMesVendas] = useState(() => mesPadrao(new Date()));
  const [mesServico, setMesServico] = useState(() => mesPadrao(new Date()));

  const [buscaVendas, setBuscaVendas] = useState<Busca>({
    dados: null,
    carregando: true,
    erro: null,
  });
  const [buscaServico, setBuscaServico] = useState<Busca>({
    dados: null,
    carregando: true,
    erro: null,
  });

  const [faturamentoTotal, setFaturamentoTotal] = useState("");
  const [vendedores, setVendedores] = useState<VendedorDigitado[]>([]);
  const [faturamentoServico, setFaturamentoServico] = useState("");
  const [pessoas, setPessoas] = useState<PessoaDigitada[]>(() =>
    equipeInicial(regras),
  );

  // Gravaram percentuais de papel novos na aba Regras: as linhas dos papéis
  // acompanham (as acrescentadas à mão ficam como estão). Ajuste durante a
  // renderização, com o valor anterior guardado — o padrão do React para
  // estado que deriva de prop, sem efeito.
  const chaveDosPapeis = regras.servico.percentuais_dos_papeis.join("|");
  const [papeisAnteriores, setPapeisAnteriores] = useState(chaveDosPapeis);
  if (chaveDosPapeis !== papeisAnteriores) {
    setPapeisAnteriores(chaveDosPapeis);
    const novos = equipeInicial(regras);
    setPessoas((atuais) => {
      const porId = new Map(atuais.map((p) => [p.id, p]));
      const papeis = novos.map((n) => ({
        ...n,
        nome: porId.get(n.id)?.nome ?? "",
      }));
      const extras = atuais.filter((p) => !p.id.startsWith("papel-"));
      return [...papeis, ...extras];
    });
  }

  /**
   * Busca o mês das vendas e SUBSTITUI o fechamento de vendas por ele.
   *
   * Trocar o mês é começar outro fechamento: manter as linhas ajustadas do
   * mês anterior misturaria dois meses na mesma folha.
   */
  const carregarVendas = useCallback(
    (chave: string) =>
      fetchDadosDaComissao(lerChaveDoMes(chave).ano, lerChaveDoMes(chave).mes)
        .then((dados) => {
          setBuscaVendas({ dados, carregando: false, erro: null });
          setFaturamentoTotal(paraTexto(dados.faturamento_vendas));
          setVendedores(vendedoresDoMes(dados, novoId));
        })
        .catch((falha) => {
          console.error("Erro ao buscar a comissão do mês:", falha);
          setBuscaVendas({
            dados: null,
            carregando: false,
            erro: MENSAGEM_DE_ERRO,
          });
        }),
    [],
  );

  /** Busca o mês de serviço; só o faturamento muda — quem ocupa cada papel fica. */
  const carregarServico = useCallback(
    (chave: string) =>
      fetchDadosDaComissao(lerChaveDoMes(chave).ano, lerChaveDoMes(chave).mes)
        .then((dados) => {
          setBuscaServico({ dados, carregando: false, erro: null });
          setFaturamentoServico(paraTexto(dados.faturamento_servicos));
        })
        .catch((falha) => {
          console.error("Erro ao buscar o faturamento de serviços:", falha);
          setBuscaServico({
            dados: null,
            carregando: false,
            erro: MENSAGEM_DE_ERRO,
          });
        }),
    [],
  );

  // A busca da montagem não liga `carregando` (já começa ligado); os setters
  // moram no `.then`, que é o que a regra `set-state-in-effect` aceita.
  // Só na montagem, com o mês padrão: a troca de mês busca pelo próprio handler.
  useEffect(() => {
    const inicial = mesPadrao(new Date());
    void carregarVendas(inicial);
    void carregarServico(inicial);
  }, [carregarVendas, carregarServico]);

  function trocarMesVendas(chave: string) {
    setMesVendas(chave);
    setBuscaVendas((atual) => ({ ...atual, carregando: true, erro: null }));
    void carregarVendas(chave);
  }

  function trocarMesServico(chave: string) {
    setMesServico(chave);
    setBuscaServico((atual) => ({ ...atual, carregando: true, erro: null }));
    void carregarServico(chave);
  }

  const fechamentoDeVendas = useMemo(
    () =>
      calcularComissoes(
        vendedores.map(lerVendedorDigitado),
        converterParaNumero(faturamentoTotal),
        { regras: regras.vendas },
      ),
    [vendedores, faturamentoTotal, regras.vendas],
  );

  // Quem leva o piso de fato. Alcançar o mínimo só dá DIREITO ao piso: quem
  // já ganha mais de comissão recebe a comissão, e o rateio não sai do caixa.
  // Antes a tela dizia "pago a 2 de 5" num mês em que ninguém levava o piso.
  const pagosPeloRateio = fechamentoDeVendas.linhas.filter(
    (linha) => linha.peloRateio,
  ).length;

  const fechamentoDeServico = useMemo(
    () =>
      calcularComissaoDeServico(
        converterParaNumero(faturamentoServico),
        pessoas.map((pessoa) => ({
          id: pessoa.id,
          nome: pessoa.nome,
          percentual: converterParaNumero(pessoa.percentual) / 100,
        })),
        regras.servico,
      ),
    [faturamentoServico, pessoas, regras.servico],
  );

  /** O que ainda falta classificar no mês — soma do que está nas linhas. */
  const semCanal = useMemo(
    () =>
      vendedores.reduce(
        (soma, v) => ({
          valor: soma.valor + (v.semCanal ?? 0),
          notas: soma.notas + (v.notasSemCanal ?? 0),
        }),
        { valor: 0, notas: 0 },
      ),
    [vendedores],
  );

  /** Vendedores do mês que não estão em linha nenhuma (alguém removeu). */
  const semCanalForaDaTabela = useMemo(() => {
    if (!buscaVendas.dados) return 0;
    return semCanalDoMes(buscaVendas.dados).valor - semCanal.valor;
  }, [buscaVendas.dados, semCanal.valor]);

  function mudarVendedor(id: string, mudanca: Partial<VendedorDigitado>) {
    setVendedores((atuais) =>
      atuais.map((v) => (v.id === id ? { ...v, ...mudanca } : v)),
    );
  }

  /**
   * Escolher o nome preenche os canais com o que esse vendedor vendeu no mês.
   * Quem não vendeu no mês fica com os campos zerados, prontos para digitar.
   */
  function escolherVendedor(id: string, nome: string) {
    const doMes = buscaVendas.dados?.vendedores.find((v) => v.nome === nome);
    mudarVendedor(id, {
      nome,
      ...(doMes
        ? camposDoVendedor(doMes)
        : {
            inbound: "",
            recompra: "",
            outbound: "",
            semCanal: 0,
            notasSemCanal: 0,
          }),
    });
  }

  function mudarPessoa(id: string, mudanca: Partial<PessoaDigitada>) {
    setPessoas((atuais) =>
      atuais.map((p) => (p.id === id ? { ...p, ...mudanca } : p)),
    );
  }

  /** A lista do seletor de nome: os conhecidos e quem já está na tabela. */
  const opcoesDeVendedor = useMemo(() => {
    const nomes = new Set(buscaVendas.dados?.vendedores_conhecidos ?? []);
    for (const v of buscaVendas.dados?.vendedores ?? []) nomes.add(v.nome);
    for (const v of vendedores) if (v.nome) nomes.add(v.nome);
    return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [buscaVendas.dados, vendedores]);

  const opcoesDeEquipe = useMemo(() => {
    const nomes = new Set(
      (buscaServico.dados?.equipe_servicos ?? []).map((p) => p.nome),
    );
    for (const p of pessoas) if (p.nome) nomes.add(p.nome);
    return [...nomes].sort((a, b) => a.localeCompare(b, "pt-BR"));
  }, [buscaServico.dados, pessoas]);

  /**
   * A planilha do fechamento, com número de verdade nas células de valor.
   *
   * Exportar "R$ 7.750,00" como texto daria uma coluna que o Excel não soma —
   * e somar a coluna é a primeira coisa que alguém faz com o arquivo.
   */
  function exportar() {
    baixarPlanilha(
      [
        {
          nome: "Vendas",
          linhas: fechamentoDeVendas.linhas.map((linha, i) => ({
            Mês: mesVendas,
            Vendedor: linha.nome,
            "Total faturado": linha.total,
            "Sem canal (fora da conta)": vendedores[i]?.semCanal ?? 0,
            "Alíquota inbound": linha.aliquotas.inbound,
            "Alíquota recompra": linha.aliquotas.recompra,
            "Alíquota outbound": linha.aliquotas.outbound,
            Comissão: linha.comissao,
            Bônus: linha.bonus,
            "No rateio": linha.noRateio ? "sim" : "não",
            Rateio: linha.rateio,
            Recebe: linha.recebe,
            "Pelo mínimo garantido": linha.peloRateio ? "sim" : "não",
          })),
        },
        {
          nome: "Serviço",
          linhas: fechamentoDeServico.linhas.map((linha) => ({
            Mês: mesServico,
            Pessoa: linha.nome,
            "% do papel": linha.percentual,
            Valor: linha.valor,
          })),
        },
      ],
      `comissao-${mesVendas}-${diaLocal(new Date())}.xlsx`,
    );
  }

  const opcoesDeMes = meses.map((m) => ({ value: m.valor, label: m.rotulo }));

  return (
    <div className="flex flex-col gap-4">
      <Card>
        <CardTitle>Comissão de vendas</CardTitle>
        <p className="mb-4 mt-1 text-sm text-conteudo-muted">
          Escolha o mês e a tela preenche as vendas de cada vendedor por canal e
          o faturamento da equipe de vendas (NF-e). Tudo pode ser corrigido à
          mão. O rateio de {pct(regras.vendas.rateio_percentual)} é dividido por
          todos os vendedores da lista, é piso e não acréscimo, e só é pago a
          quem faturou ao menos{" "}
          {formatarDinheiro(regras.vendas.rateio_minimo_vendedor)} no mês.
        </p>
        <div className="flex flex-wrap items-end gap-6">
          <div className="w-52">
            <Select
              label="Mês das vendas"
              options={opcoesDeMes}
              value={mesVendas}
              onChange={(e) => trocarMesVendas(e.target.value)}
            />
          </div>
          <Input
            label="Faturamento total da equipe de vendas (base do rateio)"
            placeholder="0,00"
            className="w-64 text-right"
            value={faturamentoTotal}
            onChange={(e) =>
              setFaturamentoTotal(mascaraDeDinheiro(e.target.value))
            }
          />
          <p className="pb-2 text-sm text-conteudo-muted">
            Rateio por vendedor:{" "}
            <strong className="font-mono text-conteudo-heading">
              {formatarDinheiro(fechamentoDeVendas.rateio)}
            </strong>{" "}
            <span className="text-conteudo-faint">
              ({pct(regras.vendas.rateio_percentual)} ÷ {vendedores.length}{" "}
              {vendedores.length === 1 ? "vendedor" : "vendedores"};{" "}
              {fechamentoDeVendas.quantidadeNoRateio} de {vendedores.length}{" "}
              {fechamentoDeVendas.quantidadeNoRateio === 1
                ? "alcançou"
                : "alcançaram"}{" "}
              {formatarDinheiro(regras.vendas.rateio_minimo_vendedor)};{" "}
              {pagosPeloRateio === 0
                ? "ninguém recebe pelo rateio, a comissão já passa do piso"
                : `${pagosPeloRateio} ${pagosPeloRateio === 1 ? "recebe" : "recebem"} pelo rateio`}
              )
            </span>
          </p>
          {faturamentoTotal !== "" &&
            converterParaNumero(faturamentoTotal) <
              regras.vendas.rateio_minimo_equipe && (
              <p className="pb-2 text-sm text-conteudo-muted">
                Sem rateio: faturamento abaixo de{" "}
                {formatarDinheiro(regras.vendas.rateio_minimo_equipe)}.
              </p>
            )}
          {buscaVendas.carregando && (
            <span className="flex items-center gap-2 pb-2 text-sm text-conteudo-muted">
              <Spinner size="sm" /> Buscando o mês...
            </span>
          )}
        </div>
      </Card>

      {buscaVendas.erro && (
        <Alert variant="danger" title="Valores do mês não carregaram">
          {buscaVendas.erro}
        </Alert>
      )}

      {semCanal.valor + Math.max(semCanalForaDaTabela, 0) > 0 && (
        <Alert variant="warning" title="Notas sem canal marcado">
          {formatarDinheiro(semCanal.valor + Math.max(semCanalForaDaTabela, 0))}{" "}
          em vendas do mês ainda não têm o canal (Inbound, Recompra ou Outbound)
          marcado
          {semCanal.notas > 0 &&
            ` — ${semCanal.notas} ${semCanal.notas === 1 ? "nota" : "notas"}`}
          . Esse valor <strong>não entra na comissão</strong> até alguém
          distribuir. Peça aos vendedores para marcar o tipo na tela de
          Vendedores e escolha o mês de novo, ou distribua à mão nas colunas. A
          coluna “Sem canal” mostra de quem é cada parte.
        </Alert>
      )}

      {!regras.vendas.incentivos_ativos && (
        <Alert variant="info" title="Dois incentivos ainda inativos">
          <strong>Inbound Plus</strong> (+
          {pct(regras.vendas.adicional_inbound_plus)} sobre a parcela negociada)
          e <strong>Recompra Ativa</strong> (+
          {formatarDinheiro(regras.vendas.premio_recompra_ativa)} por venda
          ativada) fazem parte do modelo de comissionamento, mas estão{" "}
          <strong>inativos</strong>: a regra de quando cada um vale ainda não
          foi confirmada. Os campos aparecem na tabela desabilitados; ligá-los é
          marcar "Incentivos ativos" na aba Regras.
        </Alert>
      )}

      <TabelaDeVendedores
        vendedores={vendedores}
        linhas={fechamentoDeVendas.linhas}
        totalAPagar={fechamentoDeVendas.totalAPagar}
        incentivosAtivos={regras.vendas.incentivos_ativos}
        opcoesDeNome={opcoesDeVendedor}
        onEscolherNome={escolherVendedor}
        onMudar={mudarVendedor}
        onAdicionar={() =>
          setVendedores((atuais) => [
            ...atuais,
            vendedorDigitadoVazio(novoId()),
          ])
        }
        onRemover={(id) =>
          setVendedores((atuais) => atuais.filter((v) => v.id !== id))
        }
        onExportar={exportar}
      />

      <ComissaoDeServico
        meses={opcoesDeMes}
        mes={mesServico}
        onMes={trocarMesServico}
        carregando={buscaServico.carregando}
        erro={buscaServico.erro}
        opcoesDeNome={opcoesDeEquipe}
        faturamento={faturamentoServico}
        onFaturamento={setFaturamentoServico}
        pessoas={pessoas}
        fechamento={fechamentoDeServico}
        onMudarPessoa={mudarPessoa}
        onAdicionarPessoa={() =>
          setPessoas((atuais) => [
            ...atuais,
            { id: novoId(), nome: "", percentual: "100" },
          ])
        }
        onRemoverPessoa={(id) =>
          setPessoas((atuais) => atuais.filter((p) => p.id !== id))
        }
      />
    </div>
  );
};

export default AbaComissao;
