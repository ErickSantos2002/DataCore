-- O comparativo fecha: o papel sem CMV é exatamente resultado + cmv do `dre_mensal`, e a
-- variação do saldo é a do `caixa_mensal_realizado`. `mes` é único.
{{ config(severity = 'error') }}

with realizado as (
    select mes, sum(case lado when 'entrada' then valor else -valor end) as variacao
    from {{ ref('caixa_mensal_realizado') }} group by 1
)
select c.mes, 'resultado_papel_sem_cmv' as problema
from {{ ref('caixa_x_competencia_mensal') }} c
join {{ ref('dre_mensal') }} d on d.mes = c.mes
where abs(c.resultado_papel_sem_cmv - (d.resultado + d.cmv)) > 0.01
union all
select c.mes, 'variacao_saldo'
from {{ ref('caixa_x_competencia_mensal') }} c
join realizado r on r.mes = c.mes
where abs(c.variacao_saldo - r.variacao) > 0.01
union all
select mes, 'mes repetido'
from {{ ref('caixa_x_competencia_mensal') }}
group by mes having count(*) > 1
