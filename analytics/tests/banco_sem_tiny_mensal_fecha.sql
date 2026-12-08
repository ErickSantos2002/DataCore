-- O sem Tiny do resumo mensal fecha com o detalhe (`banco_sem_tiny`) nos meses que a
-- janela de 180 dias do detalhe cobre inteiros. E (mes, lado, natureza) é único.
{{ config(severity = 'error') }}

with detalhe as (
    select date_trunc('month', data)::date as mes, lado, natureza, sum(valor) as valor
    from {{ ref('banco_sem_tiny') }}
    group by 1, 2, 3
),
mensal as (
    select * from {{ ref('banco_sem_tiny_mensal') }}
    where mes >= current_date - 180
)
select m.mes, m.lado, m.natureza, m.valor_sem_tiny, d.valor
from mensal m
left join detalhe d using (mes, lado, natureza)
where abs(m.valor_sem_tiny - coalesce(d.valor, 0)) > 0.01
union all
select mes, lado, natureza, count(*), null
from {{ ref('banco_sem_tiny_mensal') }}
group by 1, 2, 3
having count(*) > 1
