# Saídas fora do padrão — para o Midas

Frente 4 do Open Finance (08/12/2026). Tabela nova no DataCore: **`gold.saidas_fora_do_padrao`**
— alertas sobre as saídas do banco dos últimos 90 dias, um por linha. Recalculada a cada rodada do dbt (3 vezes ao dia).

**Gestão:** mostrar só ao Erick e ao Nicholson (o DataCore não filtra; é regra da skill).

## O que é cada alerta (`tipo`)

| tipo | quando aparece | gravidade |
|---|---|---|
| `duplicidade` | mesma contraparte, mesmo valor (≥ R$ 500), até 7 dias depois de outra saída igual; `relacionado_transacao_id` aponta a anterior | alta |
| `contraparte_nova` | primeira saída para a contraparte, ≥ R$ 5 mil, sem histórico no Tiny | alta se ≥ R$ 20 mil |
| `acima_do_normal` | ≥ 2× a mediana da contraparte nos 6 meses anteriores (≥ 3 pagamentos) e ≥ 1,5× o maior já pago | média |
| `pessoa_fisica_alta` | saída para CPF ≥ R$ 5 mil, fora da folha | alta |
| `recorrente_faltou` | pagou em ≥ 3 dos 4 meses anteriores e, neste mês, já passou 7 dias do dia de costume sem pagar — no máximo até o penúltimo dia do mês (some quando o mês vira) | média |
| `natureza_fora_da_curva` | soma do mês de uma natureza (folha, fornecedor, cartão…) ≥ 1,5× a mediana dos 6 meses anteriores e ≥ R$ 5 mil a mais (3 últimos meses fechados + o corrente depois do dia 20) | média |

Colunas: `alerta_id`, `tipo`, `gravidade`, `data`, `transacao_id`, `relacionado_transacao_id`,
`valor`, `contraparte_nome`, `contraparte_documento`, `natureza`, `banco`, `descricao`,
`normal` (o valor de referência), `desvio`, **`explicacao`** (frase pronta), `tem_conta_no_tiny`,
`relacionado_tem_conta_no_tiny` (na duplicidade: a perna anterior).

## O que a skill deve fazer

- **Alerta não é acusação.** Dizer "vale olhar", nunca "houve erro". Duplicidade com
  `tem_conta_no_tiny` e `relacionado_tem_conta_no_tiny` verdadeiros (as duas pernas) é mais provável de ser duas contas legítimas.
- Começar pelos de gravidade alta, mais recentes; citar a `explicacao`.
- Regras por contraparte só valem para movimento com CNPJ/CPF e ignoram imposto, folha,
  tarifa, dívida, importação e cartão — esses aparecem só no nível do mês.
- Não há "resolvido": um alerta já explicado continua na tabela até sair da janela.

## Consultas

Alertas abertos, mais graves e recentes primeiro:

```sql
SELECT tipo, gravidade, data, valor, explicacao, tem_conta_no_tiny
FROM gold.saidas_fora_do_padrao
ORDER BY (gravidade = 'alta') DESC, data DESC
LIMIT 30
```

Resumo por tipo:

```sql
SELECT tipo, gravidade, count(*) AS alertas, round(sum(valor)) AS valor
FROM gold.saidas_fora_do_padrao
GROUP BY 1, 2
ORDER BY 1
```

Possíveis duplicidades (`desvio` = dias entre os dois pagamentos):

```sql
SELECT data, valor, contraparte_nome, descricao, desvio AS dias_depois,
       transacao_id, relacionado_transacao_id, tem_conta_no_tiny,
       relacionado_tem_conta_no_tiny
FROM gold.saidas_fora_do_padrao
WHERE tipo = 'duplicidade'
ORDER BY data DESC
```
