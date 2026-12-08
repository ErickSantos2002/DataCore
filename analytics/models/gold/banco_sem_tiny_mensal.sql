{#
  `banco_sem_tiny_mensal` — por mês do movimento, lado e natureza: quanto passou pelo
  banco, quanto segue sem conta no Tiny, e quanto foi lançado DEPOIS de pagar/receber, com
  quantos dias de atraso. É a medida de se o atraso de lançamento está caindo (08/12/2026:
  mediana de ~35 dias no a pagar). Frente 2 do Open Finance; spec
  docs/superpowers/specs/2026-12-08-banco-sem-tiny-design.md

  - Universo e natureza: `stg_movimentos_banco` (o da conciliação).
  - Sem Tiny = sem casamento forte hoje (a mesma regra do `banco_sem_tiny`).
  - Lançado depois = casamento forte cuja conta foi criada no Tiny depois do movimento.
    ⚠️ Só para movimentos de out/2026 em diante (antes, nulo):
    a conta lançada em dia antes disso tem o `created_at` dos lotes de carga (05–06/09 e
    29/09/2026) e não serve; sobrariam só as lançadas com atraso, e a mediana daqueles
    meses pareceria pior do que foi (revisão de 08/12/2026).
  - 6 meses completos + o corrente. O mês corrente ainda está aberto.
#}

with

titulos as (

    select 'pagar' as lado, id, created_at::date as criada_em
    from {{ source('tiny', 'contas_pagar') }}
    union all
    select 'receber', id, created_at::date
    from {{ source('tiny', 'contas_receber') }}

),

movimentos as (

    select
        date_trunc('month', m.data)::date                               as mes,
        m.lado,
        m.natureza,
        m.valor,
        m.forte_titulo_id is null                                       as sem_tiny,
        case
            when t.criada_em > m.data and m.data >= date '2026-10-01'
                then t.criada_em - m.data
        end                                                             as dias_ate_lancar
    from {{ ref('stg_movimentos_banco') }} m
    left join titulos t on t.lado = m.lado and t.id = m.forte_titulo_id
    where m.data >= date_trunc('month', current_date) - interval '6 months'

)

select
    mes,
    lado,
    natureza,
    count(*)                                                            as movimentos,
    round(sum(valor), 2)                                                as valor_total,
    count(*) filter (where sem_tiny)                                    as movimentos_sem_tiny,
    round(coalesce(sum(valor) filter (where sem_tiny), 0), 2)           as valor_sem_tiny,
    case when mes >= date '2026-10-01' then
        round(coalesce(sum(valor) filter (where dias_ate_lancar is not null), 0), 2)
    end                                                                 as valor_lancado_depois,
    percentile_cont(0.5) within group (order by dias_ate_lancar)
        filter (where dias_ate_lancar is not null)                      as mediana_dias_ate_lancar,
    round(100 * coalesce(sum(valor) filter (where sem_tiny), 0) / nullif(sum(valor), 0), 1)
                                                                        as pct_sem_tiny
from movimentos
group by 1, 2, 3
