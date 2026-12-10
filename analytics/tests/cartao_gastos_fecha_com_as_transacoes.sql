-- Os gastos do cartão fecham com as transações CREDIT `externo` cruas (saída − estorno),
-- por cartão e mês; nenhum cartão dos dois modelos fica fora de item escolhido; e
-- (mes, conta, categoria) é único.
{{ config(severity = 'error') }}

with cru as (
    select t.conta_id, date_trunc('month', t.data)::date as mes, -sum(t.valor_caixa) as valor
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c on c.conta_id = t.conta_id and c.tipo = 'CREDIT'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
    where t.classe = 'externo' and t.valor_caixa <> 0
    group by 1, 2
),
modelo as (
    select conta_id, mes, sum(valor) as valor
    from {{ ref('cartao_gastos_mensal') }}
    group by 1, 2
)
select coalesce(c.conta_id, m.conta_id) as conta_id, coalesce(c.mes, m.mes) as mes,
       c.valor as valor_cru, m.valor as valor_modelo
from cru c
full join modelo m on m.conta_id = c.conta_id and m.mes = c.mes
where abs(coalesce(c.valor, 0) - coalesce(m.valor, 0)) > 0.01
union all
select conta_id, mes, count(*), null
from {{ ref('cartao_gastos_mensal') }}
group by conta_id, mes, categoria_pluggy
having count(*) > 1
union all
select conta_id, null, null, null
from (select conta_id from {{ ref('cartao_gastos_mensal') }}
      union all select conta_id from {{ ref('cartao_posicao') }}) x
where conta_id not in (
    select c.conta_id from {{ source('operacao', 'pluggy_contas') }} c
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
    where c.tipo = 'CREDIT')
union all
-- estorno nunca vira linha isolada (compras = 0) se a conta teve compra no mês
select m.conta_id, m.mes, m.valor, null
from {{ ref('cartao_gastos_mensal') }} m
where m.compras = 0
  and exists (select 1 from {{ ref('cartao_gastos_mensal') }} o
              where o.conta_id = m.conta_id and o.mes = m.mes and o.compras > 0)
