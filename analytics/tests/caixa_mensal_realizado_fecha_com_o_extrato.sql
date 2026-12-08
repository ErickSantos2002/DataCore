-- O mês pelo banco fecha com o extrato: por mês, entradas − saídas do realizado = soma do
-- `valor_caixa` das contas correntes dos itens escolhidos, fora o interno. Pega movimento
-- perdido na classificação e conta repartida que não soma o valor do movimento.
-- Tolerância de R$ 1 (arredondamento de centavos por grupo).
{{ config(severity = 'error') }}

with extrato as (
    select date_trunc('month', t.data)::date as mes, sum(t.valor_caixa) as valor
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c on c.conta_id = t.conta_id and c.tipo = 'BANK'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = t.item_id
    where t.classe <> 'interno'
    group by 1
),
realizado as (
    select mes, sum(case lado when 'entrada' then valor else -valor end) as valor
    from {{ ref('caixa_mensal_realizado') }}
    group by 1
)
select coalesce(e.mes, r.mes) as mes, e.valor as extrato, r.valor as realizado
from extrato e
full join realizado r on r.mes = e.mes
where abs(coalesce(e.valor, 0) - coalesce(r.valor, 0)) > 1
