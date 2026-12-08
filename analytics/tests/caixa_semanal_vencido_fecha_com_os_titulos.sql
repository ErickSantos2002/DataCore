{#
  O vencido em aberto da semana 0 do `caixa_semanal` fecha com os títulos, recalculado
  direto da bronze: saldo do a pagar em aberto (fora excluídas, canceladas e as
  desconsideradas pelo seed de exceções) com vencimento antes de hoje, separado em até 7
  dias de atraso e mais de 7. Liquidado hoje conta pelo valor, como no macro.

  E as semanas 1 a 12 não carregam vencido nenhum.

  Desde 08/12/2026 a data é a de referência da projeção (`caixa_saldo_inicial.inicio_projecao`)
  e o título já pago no banco (casamento forte) sai dos dois lados, como no macro.
#}

{{ config(severity = 'error') }}

{% set ref_data = '(select inicio_projecao from ' ~ ref('caixa_saldo_inicial') ~ ')' %}

with titulos as (

    select
        {{ ref_data }} - p.vencimento > 7                                   as antigo,
        case when p.liquidacao is not null then p.valor else p.saldo end as valor
    from {{ source('tiny', 'contas_pagar') }} p
    where (lower(p.situacao) in ('aberto', 'pendente', 'parcial') and p.liquidacao is null
           or p.liquidacao >= {{ ref_data }} and lower(p.situacao) <> 'cancelada')
      and p.excluida_na_origem_em is null
      and p.id not in ({{ titulos_pagos_no_banco('pagar') }})
      and p.vencimento < {{ ref_data }}
      and p.id not in (select sk_conta from {{ ref('fato_contas_pagar') }} where natureza = 'desconsiderada')

),

esperado as (

    select
        coalesce(sum(valor), 0)                               as total,
        count(*)                                              as titulos,
        coalesce(sum(valor) filter (where not antigo), 0)     as recente,
        coalesce(sum(valor) filter (where antigo), 0)         as antigo,
        count(*) filter (where antigo)                        as titulos_antigos
    from titulos

)

select c.semana, c.saida_vencida_em_aberto, c.titulos_vencidos_em_aberto,
       c.saida_vencida_recente, c.saida_vencida_antiga, c.titulos_vencidos_antigos, e.*
from {{ ref('caixa_semanal') }} c
cross join esperado e
where (c.semana = 0 and (   abs(c.saida_vencida_em_aberto - e.total)  > 0.01
                         or abs(c.saida_vencida_recente  - e.recente) > 0.01
                         or abs(c.saida_vencida_antiga   - e.antigo)  > 0.01
                         or c.titulos_vencidos_em_aberto <> e.titulos
                         or c.titulos_vencidos_antigos   <> e.titulos_antigos))
   or (c.semana > 0 and (c.saida_vencida_em_aberto <> 0 or c.titulos_vencidos_em_aberto <> 0))
