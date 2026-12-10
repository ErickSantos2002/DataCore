-- O custo bancário mensal fecha com as fontes, por mês:
-- - lado BANK (tipos tarifa_conta, juros, iof) = saídas de tarifa e de IOF (regra
--   `categoria Pluggy IOF`, a mesma de `REGRA_IOF` em `app/core/conciliacao_sql.py`) do
--   `stg_movimentos_banco`, sem a categoria Pluggy `Credit card fees` (fatura do cartão);
-- - lado CREDIT (tipos tarifa_cartao, iof_cartao) = saídas cruas de `pluggy_transacoes` em
--   conta CREDIT de item escolhido, classe externo, categorias `Credit card fees` e
--   `Tax on financial operations`.
-- E (mes, banco, tipo_custo) é único.
{{ config(severity = 'error') }}

with silver as (
    select date_trunc('month', data)::date as mes, sum(abs(valor)) as valor
    from {{ ref('stg_movimentos_banco') }}
    where lado = 'pagar'
      and categoria_pluggy is distinct from 'Credit card fees'
      and (natureza = 'tarifa'
           or (natureza = 'imposto' and natureza_regra = 'categoria Pluggy IOF'))
    group by 1
),
cru_cartao as (
    select date_trunc('month', t.data)::date as mes, sum(-t.valor_caixa) as valor
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c
      on c.conta_id = t.conta_id and c.tipo = 'CREDIT'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
    where t.classe = 'externo' and t.valor_caixa < 0
      and t.categoria in ('Credit card fees', 'Tax on financial operations')
    group by 1
),
modelo_conta as (
    select mes, sum(valor) as valor
    from {{ ref('custo_bancario_mensal') }}
    where tipo_custo in ('tarifa_conta', 'juros', 'iof')
    group by 1
),
modelo_cartao as (
    select mes, sum(valor) as valor
    from {{ ref('custo_bancario_mensal') }}
    where tipo_custo in ('tarifa_cartao', 'iof_cartao')
    group by 1
)
select coalesce(s.mes, m.mes) as mes, s.valor as valor_fonte, m.valor as valor_modelo
from silver s
full join modelo_conta m on m.mes = s.mes
where abs(coalesce(s.valor, 0) - coalesce(m.valor, 0)) > 0.01
union all
select coalesce(s.mes, m.mes), s.valor, m.valor
from cru_cartao s
full join modelo_cartao m on m.mes = s.mes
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
             and categoria_pluggy is distinct from 'Credit card fees'
           group by 1) s on s.mes = m.mes
where abs(coalesce(s.valor, 0) - coalesce(m.valor, 0)) > 0.01
