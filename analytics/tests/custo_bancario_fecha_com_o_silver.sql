-- O custo bancário mensal fecha com o silver: por mês, a soma do modelo é a soma das saídas
-- de tarifa e de IOF (regra `categoria Pluggy IOF`, a mesma de `REGRA_IOF` em
-- `app/core/conciliacao_sql.py`) do `stg_movimentos_banco`. E (mes, banco, tipo_custo) é único.
{{ config(severity = 'error') }}

with silver as (
    select date_trunc('month', data)::date as mes, sum(abs(valor)) as valor
    from {{ ref('stg_movimentos_banco') }}
    where lado = 'pagar'
      and (natureza = 'tarifa'
           or (natureza = 'imposto' and natureza_regra = 'categoria Pluggy IOF'))
    group by 1
),
modelo as (
    select mes, sum(valor) as valor
    from {{ ref('custo_bancario_mensal') }}
    group by 1
)
select coalesce(s.mes, m.mes) as mes, s.valor as valor_silver, m.valor as valor_modelo
from silver s
full join modelo m on m.mes = s.mes
where abs(coalesce(s.valor, 0) - coalesce(m.valor, 0)) > 0.01
union all
select mes, count(*), null
from {{ ref('custo_bancario_mensal') }}
group by mes, banco, tipo_custo
having count(*) > 1
union all
-- nenhuma linha `iof` vem de movimento de outra regra: o iof do modelo = o das saídas com a regra do IOF
select coalesce(m.mes, s.mes), s.valor, m.valor
from (select mes, sum(valor) as valor from {{ ref('custo_bancario_mensal') }}
      where tipo_custo = 'iof' group by 1) m
full join (select date_trunc('month', data)::date as mes, sum(abs(valor)) as valor
           from {{ ref('stg_movimentos_banco') }}
           where lado = 'pagar' and natureza_regra = 'categoria Pluggy IOF'
           group by 1) s on s.mes = m.mes
where abs(coalesce(s.valor, 0) - coalesce(m.valor, 0)) > 0.01
