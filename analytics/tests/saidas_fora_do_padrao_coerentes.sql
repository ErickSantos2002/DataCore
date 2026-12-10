-- Coerência dos alertas: duplicidade sempre aponta a saída anterior; alerta de mês nunca
-- tem movimento; alerta de movimento sempre tem.
{{ config(severity = 'error') }}

select alerta_id, tipo, 'duplicidade sem relacionado' as problema
from {{ ref('saidas_fora_do_padrao') }}
where tipo = 'duplicidade' and relacionado_transacao_id is null
union all
select alerta_id, tipo, 'alerta de mês com movimento'
from {{ ref('saidas_fora_do_padrao') }}
where tipo in ('recorrente_faltou', 'natureza_fora_da_curva') and transacao_id is not null
union all
select alerta_id, tipo, 'alerta de movimento sem movimento'
from {{ ref('saidas_fora_do_padrao') }}
where tipo not in ('recorrente_faltou', 'natureza_fora_da_curva') and transacao_id is null
union all
select alerta_id, tipo, 'duplicidade sem a flag do Tiny da perna anterior'
from {{ ref('saidas_fora_do_padrao') }}
where tipo = 'duplicidade' and relacionado_tem_conta_no_tiny is null
union all
select a.alerta_id, a.tipo, 'duplicidade com chave, valor, ordem ou distância incoerente'
from {{ ref('saidas_fora_do_padrao') }} a
join {{ ref('stg_movimentos_banco') }} m on m.transacao_id = a.transacao_id
join {{ ref('stg_movimentos_banco') }} r on r.transacao_id = a.relacionado_transacao_id
where a.tipo = 'duplicidade'
  and (
      coalesce(m.contraparte_raiz, m.contraparte_documento)
          is distinct from coalesce(r.contraparte_raiz, r.contraparte_documento)
      or m.valor <> r.valor
      or r.data > m.data
      or (r.data = m.data and r.transacao_id >= m.transacao_id)
      or m.data - r.data > 7
  )
