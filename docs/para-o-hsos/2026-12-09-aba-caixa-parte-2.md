# Aba Caixa, parte 2 — para o Midas

Três rotas novas no DataCore, abertas ao token de agente. **Quem acessa:** só a diretoria
(ids 1, 3 e 4), no login e pelo token de agente da pessoa;
qualquer outro leva 403. Entram no espelho `app/datacore_consultas.py` do HS.OS e na lista
de `/agente/capacidades`.

As rotas só leem o que o dbt já calculou (`gold.semana_pelo_banco`,
`gold.caixa_x_competencia_mensal`, `gold.caixa_mensal_realizado`); sem gold, respondem
vazio (200), nunca erro. Todas trazem `dbt_em` (fim do último `dbt_build` com sucesso).

## `GET /financeiro/caixa/semana`

`semanas[]`, da mais nova para a mais velha (12 fechadas + a corrente). Cada uma: `semana`
(segunda), `semana_fim`, `semana_completa` (false = o extrato da semana ainda não está todo
lido), `movimentos`, `entradas_total`, `saidas_total`, `variacao_extrato`, os baldes por
natureza (`entradas_clientes`, `saidas_operacionais`, `impostos`, `tarifas_bancarias`,
`importacao`, `amortizacao_de_divida`, `dividendos`, `investimento`, `aporte_socio`,
`rendimento`, `estorno`, `aplicacao_financeira_liquida`, `sem_classificacao_entrada`,
`sem_classificacao_saida`, `outras`, `fora_dos_baldes`), `pct_saida_classificada_pelo_tiny`,
`saldo_fim` e `saldo_dia` (nulos se faltar foto de alguma conta), e o que ficou para trás:
`pago_sem_tiny` / `pago_sem_tiny_valor`, `recebido_ainda_sem_baixa` /
`recebido_ainda_sem_baixa_valor`, `alertas_novos`, `alertas_altos`.

## `GET /financeiro/caixa/mes`

`meses[]`, do mais novo para o mais velho: o caixa pelo banco contra a competência (papel
do Tiny). Cada mês: `mes`, `mes_completo`, `papel_provisorio` (true = o papel do mês ainda
não fechou), pares caixa/papel/diferença (`entradas_clientes`, `receita_bruta_papel`,
`diferenca_receita`; `saidas_operacionais`, `despesa_operacional_papel`,
`diferenca_despesa`; `impostos`, `impostos_papel`, `diferenca_impostos`), `resultado_caixa`,
`resultado_papel`, `resultado_papel_sem_cmv`, `diferenca_resultado`, os demais baldes (importação, dívida, dividendos,
investimento, aporte, rendimento, estorno, aplicação, sem classificação, outras),
`variacao_saldo` e os três `pct_saida_*` (quanto da saída foi classificada pelo Tiny, por
palpite ou ficou sem classificação).

## `GET /financeiro/caixa/realizado?ano=AAAA`

`ano` obrigatório (2000 a 2100; fora disso 422). `linhas[]` do balancete pelo caixa:
`mes`, `lado` (`entrada` ou `saida`), `linha_dre`, `valor`, `movimentos`, `mes_completo`
(false se alguma origem do mês está incompleta). Ordem: mês, lado, linha.

## O que a skill deve fazer

- "Como foi a semana?": usar `semana` mais recente com `semana_completa` true; dizer entradas,
  saídas, `saldo_fim` e o que ficou para trás (`pago_sem_tiny_valor`,
  `recebido_ainda_sem_baixa_valor`, `alertas_altos`). Se `saldo_fim` for nulo, dizer que falta foto.
- "Caixa ou competência?": comparar `resultado_caixa` com `resultado_papel_sem_cmv`
  (= `diferenca_resultado`), só meses com `mes_completo`, avisando quando `papel_provisorio`
  for verdadeiro.
- Citar sempre `dbt_em`.
