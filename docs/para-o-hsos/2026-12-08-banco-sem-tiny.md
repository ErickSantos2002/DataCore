# Para a sessão do HS.OS — banco sem Tiny (o que passou pelo banco e não está lançado)

Escrito pela sessão do DataCore em 08/12/2026. **Não editei o HS.OS**: isto é o pedido para
o Midas ganhar uma skill nova (ou estender uma existente — decisão de vocês). Spec no
DataCore: `docs/superpowers/specs/2026-12-08-banco-sem-tiny-design.md`.

## Por quê

O a pagar entra no Tiny, em mediana, ~35 dias depois de sair do banco. Enquanto não entra,
o dinheiro some do DRE, do Balancete, da margem e do ritmo do caixa. O Erick quer que o
Midas leia isso e diga a ele, ao Nicholson e ao Financeiro **o que lançar, onde e para
quem pedir** — "quanto mais dados melhor".

## As tabelas (schema `gold`, atualizadas no build do dbt: 05:00, 17:45, 20:15 UTC)

### `gold.banco_sem_tiny` — uma linha por movimento sem conta no Tiny (últimos 180 dias)

| Coluna | O que é |
|---|---|
| `transacao_id`, `data`, `dias_desde`, `banco` | o movimento |
| `lado` | `pagar` (saiu do banco) ou `receber` (entrou) |
| `valor` | sempre positivo |
| `descricao`, `contraparte_nome`, `contraparte_documento`, `contraparte_raiz` | de quem / para quem (raiz = 8 dígitos do CNPJ) |
| `categoria_pluggy`, `metodo` | o que o banco diz (PIX, boleto…) |
| `natureza` + `natureza_regra` | **palpite**: folha, imposto, tarifa, divida, importacao, cartao, fornecedor, outros (pagar); cliente, cobranca_boleto, rendimento, estorno, outros (receber). A regra que bateu vem escrita. |
| `contas_no_tiny_12m`, `ultima_conta_no_tiny` | histórico da contraparte no Tiny, no mesmo lado |
| `categoria_sugerida`, `grupo_dre_sugerido`, `categoria_sugerida_peso` | **palpite** de onde lançar: a categoria que a contraparte mais usou em 12 meses e a % das contas dela nessa categoria |
| `meses_com_movimento_6m`, `recorrente`, `valor_medio_6m` | se repete (≥ 3 dos últimos 6 meses) |
| `casamento_provavel_titulo_id`, `_criterio`, `_valor` | a conciliação achou uma conta provável — talvez já esteja no Tiny, falta confirmar |
| `prioridade` | alta (≥ R$ 10 mil, ou ≥ R$ 1 mil há mais de 45 dias), media (≥ R$ 1 mil), baixa |
| `conciliacao_rodada_em`, `ainda_nao_conciliado` | de quando é a conciliação; movimento posterior a ela ainda não foi conferido |

### `gold.banco_sem_tiny_mensal` — por mês, lado e natureza (6 meses + o corrente)

`movimentos`, `valor_total` (tudo que passou pelo banco), `movimentos_sem_tiny`,
`valor_sem_tiny`, `pct_sem_tiny`, `valor_lancado_depois`, `mediana_dias_ate_lancar`
(dias entre o movimento e a criação da conta no Tiny). ⚠️ Os dois últimos são nulos antes
de out/2026: as cargas em lote de set/2026 apagaram a data real de lançamento. A tendência
do atraso começa em out/2026.

## O que a skill deve fazer

- **Pendências por prioridade** (Consulta 1): dizer o que lançar, com valor, data,
  contraparte e **onde** (`categoria_sugerida`, citando o peso: "100% das 11 contas desse
  fornecedor estão em 6.8 Serviços Aduaneiros"). Sem histórico, dizer que não há sugestão.
- **Separar o que talvez nunca vá ao Tiny de propósito** (folha, imposto, tarifa, dívida,
  cartão) do que parece esquecimento (fornecedor, outros). Para o primeiro grupo, a
  pergunta é "isso deveria estar no Tiny?" — o Erick e o Nicholson decidem uma vez.
- **Com casamento provável**: pedir confirmação, não lançamento ("a conta 8703 parece ser
  este pagamento — confirmar").
- **Recorrentes**: sugerir lançar como conta recorrente no Tiny.
- **Tendência** (Consulta 3): o `pct_sem_tiny` e a `mediana_dias_ate_lancar` mês a mês —
  o atraso está caindo?
- **Lado receber**: `cobranca_boleto` é crédito de cobrança em lote (sem pagador); o resto
  é dinheiro que entrou sem conta a receber — perguntar de quem é.
- **Frescor**: se `conciliacao_rodada_em` tem mais de 3 dias, avisar que a lista está
  inflada (movimentos novos não foram conferidos).
- **Quem vê o quê**: o papel `financeiro` só recebe o operacional (o que lançar e onde);
  totais, tendência e decisões de "deveria estar no Tiny" são do Erick e do Nicholson.

## Consultas prontas (testadas em 08/12/2026)

### 1 — pendências

```sql
SELECT to_char(data, 'DD/MM') AS data, dias_desde, lado, round(valor) AS valor,
       coalesce(contraparte_nome, descricao) AS quem, natureza,
       categoria_sugerida, categoria_sugerida_peso AS peso_pct, contas_no_tiny_12m,
       recorrente, casamento_provavel_titulo_id AS conta_provavel, prioridade
  FROM gold.banco_sem_tiny
 ORDER BY CASE prioridade WHEN 'alta' THEN 1 WHEN 'media' THEN 2 ELSE 3 END, valor DESC
 LIMIT 30;
```

### 2 — resumo por natureza (o que falta, em que grupo)

```sql
SELECT lado, natureza, count(*) AS movimentos, round(sum(valor)) AS valor,
       count(*) FILTER (WHERE casamento_provavel_titulo_id IS NOT NULL) AS com_conta_provavel,
       count(*) FILTER (WHERE recorrente) AS recorrentes,
       round(sum(valor) FILTER (WHERE dias_desde > 30)) AS valor_ha_mais_de_30_dias,
       max(conciliacao_rodada_em) AS conciliacao_de
  FROM gold.banco_sem_tiny
 GROUP BY 1, 2
 ORDER BY 1, 4 DESC;
```

### 3 — tendência mensal

```sql
SELECT to_char(mes, 'MM/YYYY') AS mes, lado,
       round(sum(valor_total)) AS passou_pelo_banco,
       round(sum(valor_sem_tiny)) AS sem_tiny,
       round(100 * sum(valor_sem_tiny) / nullif(sum(valor_total), 0)) AS pct_sem_tiny,
       round(sum(valor_lancado_depois)) AS lancado_depois,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY mediana_dias_ate_lancar)
         FILTER (WHERE mediana_dias_ate_lancar IS NOT NULL) AS mediana_dias_ate_lancar_aprox
  FROM gold.banco_sem_tiny_mensal
 GROUP BY mes, lado
 ORDER BY lado, mes;
```

⚠️ Na 3, a mediana agregada é a mediana das medianas por natureza (aproximação); para a
mediana exata de um grupo, filtrar `natureza` e ler a coluna direto.

## Números de 08/12/2026 (para calibrar a primeira resposta)

- A pagar sem conta no Tiny (180 dias): R$ 3,71 mi — fornecedor R$ 1,26 mi, imposto
  R$ 1,14 mi, dívida R$ 407 mil, folha R$ 324 mil, câmbio de importação R$ 205 mil,
  cartão R$ 176 mil, outros R$ 197 mil. R$ 3,38 mi é prioridade alta.
- A maior pendência de fornecedor é um pagamento de logística de importação de nov, com
  sugestão 6.8 Serviços Aduaneiros (100% do histórico dele) — rodar a Consulta 1.
- Mediana de dias até lançar: só mensurável de out/2026 em diante (ver acima).
