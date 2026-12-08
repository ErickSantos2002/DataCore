# Cobrança do dia e semana pelo banco — para o Midas

Frente 5 do Open Finance (08/12/2026). Duas coisas novas no DataCore:

1. **`GET /inadimplencia/fila-do-dia`** (API, token de agente com o `sub` do Nicholson) —
   quem cobrar hoje e por quê.
2. **`gold.semana_pelo_banco`** (tabela) — a semana pelo banco, para o resumo de segunda.

**Gestão:** a semana pelo banco é para o Erick e o Nicholson (o DataCore não filtra; é
regra da skill). A fila é operacional: pode ir ao Financeiro.

## 1. Fila de cobrança do dia

Mesma régua da tela de Inadimplência (inclusive: título pago no banco já sai). Até 15
empresas, cada uma uma vez, nesta ordem:

| motivo | quando |
|---|---|
| `promessa_hoje` | prometeu pagar hoje |
| `promessa_quebrada` | promessa venceu sem pagamento nos últimos 7 dias |
| `virou_inadimplente` | passou de 30 dias de atraso desde o último dia útil (seg–sex) |
| `sem_contato` | inadimplente e sem contato há mais de 7 dias (ou nunca), pelos maiores valores |

`sem_contato` não vale para empresa em `promessa` (futura), `negociacao`, `contestado`,
`juridico` ou `perda`; `virou_inadimplente` não vale para `contestado`, `juridico` ou
`perda` (em negociação, título novo que vira inadimplente entra). Promessa vencida conta
como quebrada mesmo antes do sistema mudar o status. Resposta: `dia`, `total_candidatos` (quantas cairiam sem o
limite) e `itens[]` com `empresa`, `nome`, `documento`, `motivo`, **`explicacao`** (frase
pronta), `valor_vencido`, `valor_inadimplente`, `titulos`, `maior_atraso`, `status`,
`promessa_data`, `ultimo_contato`, `fone`, `email`.

**O que a skill deve fazer:** quando perguntarem "quem eu cobro hoje?" ou no resumo diário,
listar a fila com a `explicacao` e o contato. Dizer `total_candidatos` ("15 de 148"). Se a
fila só tem `sem_contato`, dizer que ninguém está registrando contato no ciclo de cobrança
— é informação para o Nicholson. Não registrar nada (a rota é só leitura; o agente não
escreve no ciclo).

## 2. Semana pelo banco

Uma linha por semana (segunda a domingo): 12 fechadas + a corrente.

- `semana_completa`: o domingo passou e todo banco atualizou depois. **No resumo de
  segunda, usar a última semana com `semana_completa`.**
- Baldes (como no mês pelo banco): `entradas_clientes`, `saidas_operacionais`, `impostos`,
  `tarifas_bancarias`, `importacao`, `amortizacao_de_divida`, `dividendos`, `investimento`,
  `aporte_socio`, `rendimento`, `estorno`, `aplicacao_financeira_liquida`,
  `sem_classificacao_*`, `outras`, `fora_dos_baldes`; `variacao_extrato` fecha com eles.
- `pct_saida_classificada_pelo_tiny`: a confiança da classificação — dizer junto.
- `saldo_fim` / `saldo_dia`: disponível no fim da semana. **Nulo antes de 07/12/2026**
  (não havia foto) — dizer "sem saldo registrado", nunca estimar.
- `pago_sem_tiny` (+ `_valor`): saídas da semana sem conta no Tiny (fora as posteriores à
  última conciliação, que ainda não tiveram chance).
- `recebido_ainda_sem_baixa` (+ `_valor`): entradas da semana que pagaram título que o Tiny
  ainda tem em aberto hoje — o Financeiro precisa baixar.
- `alertas_novos` / `alertas_altos`: alertas de saída da semana (detalhe em
  `gold.saidas_fora_do_padrao`).

### Consultas

A semana passada contra a média das 4 anteriores:

```sql
WITH s AS (SELECT * FROM gold.semana_pelo_banco WHERE semana_completa ORDER BY semana DESC LIMIT 5)
SELECT semana, entradas_clientes, saidas_operacionais, impostos, variacao_extrato, saldo_fim,
       pct_saida_classificada_pelo_tiny, pago_sem_tiny, pago_sem_tiny_valor,
       recebido_ainda_sem_baixa, recebido_ainda_sem_baixa_valor, alertas_novos, alertas_altos,
       avg(entradas_clientes) OVER (ORDER BY semana ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS media_entradas_4s,
       avg(saidas_operacionais) OVER (ORDER BY semana ROWS BETWEEN 4 PRECEDING AND 1 PRECEDING) AS media_saidas_4s
FROM s
ORDER BY semana DESC
LIMIT 1
```

As 13 semanas para tendência:

```sql
SELECT semana, semana_completa, entradas_total, saidas_total, variacao_extrato, saldo_fim
FROM gold.semana_pelo_banco
ORDER BY semana
```

Se as frentes anteriores ainda não foram aplicadas no Midas, os recados estão na mesma
pasta (`2026-12-08-*.md`).
