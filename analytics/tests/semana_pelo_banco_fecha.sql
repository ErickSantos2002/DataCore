-- A semana fecha com o extrato: variação = soma dos baldes (com sinal), e a variação é a
-- mesma do silver de movimentos. Pega linha nova que não caia em balde nenhum.
-- A semana fecha com o extrato: a variação semanal bate com a soma do CRU
-- (`operacao.pluggy_transacoes`: contas BANK dos itens escolhidos, fora transferência entre
-- contas nossas, `valor_caixa <> 0`), independente do silver; e a variação é a soma dos baldes
-- (com sinal). Pega linha nova que não caia em balde nenhum.
{{ config(severity = 'error') }}

with s as (select * from {{ ref('semana_pelo_banco') }}),
extrato as (
    select date_trunc('week', t.data)::date as semana, round(sum(t.valor_caixa), 2) as v
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c
      on c.conta_id = t.conta_id and c.tipo = 'BANK'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = t.item_id
    where t.classe <> 'interno' and t.valor_caixa <> 0
    group by 1
)
select s.semana, s.variacao_extrato, e.v
from s
left join extrato e on e.semana = s.semana
where abs(s.variacao_extrato - coalesce(e.v, 0)) > 0.01
   or abs(s.variacao_extrato - (
       entradas_clientes + aporte_socio + rendimento + estorno + aplicacao_financeira_liquida
       + sem_classificacao_entrada + outras + fora_dos_baldes
       - saidas_operacionais - impostos - tarifas_bancarias - importacao - amortizacao_de_divida
       - dividendos - investimento - sem_classificacao_saida)) > 1
