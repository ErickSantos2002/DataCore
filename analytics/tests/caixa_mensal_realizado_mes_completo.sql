-- `mes_completo` nunca marca o mês corrente nem o primeiro mês de extrato de algum banco,
-- e é o mesmo em todas as linhas de um mês.
{{ config(severity = 'error') }}

with primeiro as (
    select min(date_trunc('month', t.data)::date) as mes
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = t.item_id
    group by e.banco
)
select mes, 'mes incompleto marcado completo' as problema
from {{ ref('caixa_mensal_realizado') }}
where mes_completo
  and (mes >= date_trunc('month', current_date)::date or mes in (select mes from primeiro))
union all
-- banco que não atualizou na Pluggy depois do fim do mês não fecha o mês
select r.mes, 'banco parado marcado completo'
from {{ ref('caixa_mensal_realizado') }} r
where r.mes_completo
  and exists (select 1 from {{ source('operacao', 'itens_escolhidos') }} e
               where e.atualizado_na_pluggy is null
                  or (e.atualizado_na_pluggy at time zone 'America/Sao_Paulo')::date
                     < (r.mes + interval '1 month')::date)
union all
select mes, 'mes_completo diverge no mes'
from {{ ref('caixa_mensal_realizado') }}
group by mes
having count(distinct mes_completo) > 1
