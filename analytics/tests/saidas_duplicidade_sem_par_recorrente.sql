-- Par que se repete todo mês não é duplicidade: se a (contraparte, valor) já teve 2+
-- saídas no mesmo dia em 2+ meses ANTERIORES ao do movimento (duas apólices, dois
-- boletos), o alerta não pode existir. O primeiro mês de um par (sem histórico) continua
-- sendo alerta.
{{ config(severity = 'error') }}

with saidas as (

    -- mesmo universo do modelo (`saidas` + `por_contraparte`): janela de 12 meses e fora
    -- das naturezas que o modelo não vigia por contraparte
    select coalesce(contraparte_raiz, contraparte_documento) as chave, valor, data
    from {{ ref('stg_movimentos_banco') }}
    where lado = 'pagar'
      and data >= {{ hoje_sp() }} - interval '12 months'
      and natureza not in ('imposto', 'folha', 'tarifa', 'divida', 'importacao', 'cartao')

),

meses_com_par as (

    select chave, valor, date_trunc('month', data) as mes
    from saidas
    where chave is not null
    group by chave, valor, data, date_trunc('month', data)
    having count(*) >= 2

)

select a.alerta_id, a.tipo, 'duplicidade de par recorrente' as problema
from {{ ref('saidas_fora_do_padrao') }} a
join {{ ref('stg_movimentos_banco') }} m on m.transacao_id = a.transacao_id
where a.tipo = 'duplicidade'
  and (
      select count(distinct p.mes)
      from meses_com_par p
      where p.chave = coalesce(m.contraparte_raiz, m.contraparte_documento)
        and p.valor = m.valor
        and p.mes < date_trunc('month', m.data)
  ) >= 2
