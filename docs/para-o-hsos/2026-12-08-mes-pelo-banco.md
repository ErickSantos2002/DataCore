# Para a sessão do HS.OS — o mês pelo banco (regime de caixa)

Escrito pela sessão do DataCore em 08/12/2026. **Não editei o HS.OS.** Spec no DataCore:
`docs/superpowers/specs/2026-12-08-mes-pelo-banco-design.md`. Complementa a skill
`resultado-mensal` (que lê o `dre_mensal`, por emissão).

## Por quê

O DRE conta o mês pela emissão da conta no Tiny: diz se deu lucro "no papel". Agora o
Midas pode contar o mesmo mês pelo dinheiro que passou no banco e explicar a diferença —
"o DRE de outubro deu X, mas o caixa fez Y, por causa de Z".

## As tabelas (schema `gold`)

### `gold.caixa_mensal_realizado` — mês × lado × linha do DRE × origem

`mes`, `lado` (entrada/saida), `linha_dre`, `origem`, `movimentos`, `valor`,
`mes_completo`. O total do mês fecha com o extrato.

`origem` diz de onde veio a classificação:
- `tiny` — o movimento casou com a conta do Tiny (certo);
- `categoria_sugerida` — a categoria que a contraparte mais usa no Tiny (palpite bom);
- `natureza` — pelo tipo do movimento: imposto, folha, dívida… (palpite);
- `sem_classificacao` — não deu para dizer;
- `classe` — fatura do cartão, retirada/aporte de sócio, aplicação financeira.

Linhas além das do DRE: `recebimento_de_clientes`, `impostos` (o banco não diz se é sobre
venda ou lucro), `aporte_socio`, `rendimento`, `estorno`, `aplicacao_financeira`,
`sem_classificacao`, `outras`.

### `gold.caixa_x_competencia_mensal` — uma linha por mês

Pares banco × papel (`dre_mensal`) × diferença (banco − papel):

| Banco | Papel | Diferença |
|---|---|---|
| `entradas_clientes` | `receita_bruta_papel` | `diferenca_receita` |
| `saidas_operacionais` | `despesa_operacional_papel` | `diferenca_despesa` |
| `impostos` | `impostos_papel` | `diferenca_impostos` |
| `tarifas_bancarias` | `despesa_financeira_papel` | — |
| `resultado_caixa` | `resultado_papel_sem_cmv` | `diferenca_resultado` |
| `importacao` | `importacao_papel` (e `cmv_papel`) | — |
| `amortizacao_de_divida`, `dividendos`, `investimento` | `*_papel` | — |

Só no banco: `aporte_socio`, `rendimento`, `estorno`, `aplicacao_financeira_liquida`,
`sem_classificacao_entrada`, `sem_classificacao_saida`, `outras`, `variacao_saldo`.
Confiança: `pct_saida_classificada_pelo_tiny`, `pct_saida_por_palpite`,
`pct_saida_sem_classificacao`.

⚠️ O resultado é comparado **sem o CMV**: o custo da mercadoria não passa no banco — o que
passa é a importação, em par próprio.

## O que a skill deve fazer

- **Só comparar mês com `mes_completo = true`.** O mês corrente, o primeiro mês de extrato
  de cada banco e mês com algum banco parado na Pluggy são parciais.
- **`papel_provisorio = true` (mês corrente e o anterior):** o papel ainda cresce — o a
  pagar entra no Tiny ~35 dias depois de pago. Diferença de despesa grande nesses meses é
  atraso de lançamento, não gasto a mais. Dizer isso.
- `fora_dos_baldes`: dinheiro com lado trocado (estorno de cartão, devolução) — pequeno,
  só citar se for relevante. Mês sem DRE (antes da janela do `dre_mensal`): papel nulo.
- Os `pct_saida_*` não somam 100: o resto é saída por classe (cartão, retirada de sócio).
- **Dizer a confiança junto do número.** Hoje só 1 a 56% da saída de cada mês está casada
  com o Tiny; o resto é palpite. "Pelo banco, saíram R$ X em despesa operacional (Y% pelo
  Tiny, o resto estimado)".
- **Explicar a diferença**, não só mostrar: receita que entrou × faturada (prazo de
  recebimento, inadimplência); despesa que saiu × lançada (o atraso de lançamento, ver
  `gold.banco_sem_tiny`); impostos pagos × apurados.
- **Ler a `variacao_saldo`** com a `aplicacao_financeira_liquida`: dinheiro que foi para a
  aplicação não é dinheiro perdido.
- **Quem vê**: este comparativo é gestão — Erick e Nicholson, não o papel `financeiro`.

## Consultas prontas (testadas em 08/12/2026)

### 1 — os últimos meses, banco × papel

```sql
SELECT to_char(mes, 'MM/YYYY') AS mes,
       round(entradas_clientes) AS recebido, round(receita_bruta_papel) AS faturado,
       round(saidas_operacionais) AS despesa_paga, round(despesa_operacional_papel) AS despesa_lancada,
       round(impostos) AS impostos_pagos, round(impostos_papel) AS impostos_apurados,
       round(resultado_caixa) AS resultado_caixa, round(resultado_papel_sem_cmv) AS resultado_papel_sem_cmv,
       round(variacao_saldo) AS variacao_saldo, round(aplicacao_financeira_liquida) AS aplicacao_liquida,
       pct_saida_classificada_pelo_tiny AS pct_tiny, pct_saida_sem_classificacao AS pct_sem_classificacao,
       papel_provisorio
  FROM gold.caixa_x_competencia_mensal
 WHERE mes_completo
 ORDER BY mes DESC
 LIMIT 6;
```

### 2 — de onde veio o dinheiro de um mês (troque o mês)

```sql
SELECT lado, linha_dre, origem, movimentos, round(valor) AS valor
  FROM gold.caixa_mensal_realizado
 WHERE mes = date '2026-10-01'
 ORDER BY lado, valor DESC;
```

### 3 — confiança da classificação por mês

```sql
SELECT to_char(mes, 'MM/YYYY') AS mes, origem, round(sum(valor)) AS saida
  FROM gold.caixa_mensal_realizado
 WHERE lado = 'saida' AND linha_dre <> 'aplicacao_financeira' AND mes_completo
 GROUP BY mes, origem
 ORDER BY mes DESC, saida DESC;
```
