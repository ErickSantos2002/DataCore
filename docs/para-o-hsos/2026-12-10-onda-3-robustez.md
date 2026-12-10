# Onda 3 (robustez) — para o Midas

Nenhuma rota nova e nenhuma rota removida. O que muda para quem lê o DataCore:

## Números do passado mudam de linha (tarifa bancária)

Desde 10/12/2026, débito com descrição começando por `TARIFA ` é natureza `tarifa`.
Antes, parte vinha da Pluggy rotulada como IOF e caía em **impostos** (tarifa de título
vencido, envio de ordem ao exterior) e parte caía em **sem classificação** (tarifas de PIX,
transferência, câmbio). São 560 saídas em 12 meses, ~R$ 9 mil no total.

Efeito, **inclusive nos meses já fechados**:
- `gold.caixa_mensal_realizado` e `GET /financeiro/caixa/realizado`: o valor sai de
  `impostos` / `sem_classificacao` e entra em `tarifas_bancarias`.
- `gold.semana_pelo_banco` e `GET /financeiro/caixa/semana`: os baldes `impostos` e
  `sem_classificacao_saida` caem, `tarifas_bancarias` sobe. O total da semana não muda.
- `gold.caixa_x_competencia_mensal` e `GET /financeiro/caixa/mes`: `impostos` (caixa) cai;
  a diferença contra o papel muda junto.
- `gold.banco_sem_tiny`: essas saídas saem da lista (tarifa não vira conta no Tiny) e o
  `natureza_regra` delas passa a ser `descricao TARIFA (tarifa bancaria; a Pluggy as vezes
  rotula como IOF)`.
- `GET /contas_pagar/lancar-no-tiny`: as ~311 tarifas que estavam como "outros" saem da lista.

Se o Midas guardou números de meses passados, eles não batem mais com o DataCore a partir
desta data — e não é erro.

## Alertas de saída (`gold.saidas_fora_do_padrao`, `GET /financeiro/caixa/alertas`)

- **Duplicidade** deixa de ser apontada quando o mesmo fornecedor paga o mesmo valor duas
  vezes no mesmo dia **todo mês** (2+ meses anteriores com o par): é contrato em par, não
  pagamento em dobro. Os 3 alertas de duplicidade de hoje eram assim e somem.
- A razão no texto vem com vírgula: "9,0× a mediana" (antes "9.0×").
- "Hoje" dos alertas é o dia de São Paulo, não o de UTC.

## Atualização do dbt

- Data de emissão/liquidação futura digitada no Tiny não trava mais o gold inteiro: até
  hoje + 30 dias vira aviso; além disso (erro de ano, tipo 2062) continua travando.
- O registro do `dbt_build` em `operacao.execucoes_job` ganhou `contagens.nos_com_aviso`
  (lista com o nome de cada teste que deu aviso).

## Fila do dia (`GET /inadimplencia/fila-do-dia`)

Mesma saída, mais rápida (~0,3 s). O `nome` da empresa nunca vem vazio: se o título aberto
mais novo não tiver nome, vale o mais novo que tiver.
