-- "Pago sem Tiny" é só SAÍDA (o banco_sem_tiny tem os dois lados): entrada de cliente sem
-- casamento não pode virar "saiu dinheiro sem conta a pagar".
{{ config(severity = 'error') }}

with esperado as (
    select date_trunc('week', data)::date as semana, count(*) as n
    from {{ ref('banco_sem_tiny') }}
    where lado = 'pagar' and not ainda_nao_conciliado
    group by 1
)
select s.semana, s.pago_sem_tiny, e.n
from {{ ref('semana_pelo_banco') }} s
left join esperado e on e.semana = s.semana
where s.pago_sem_tiny <> coalesce(e.n, 0)
