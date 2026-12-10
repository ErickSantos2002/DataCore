-- Cada movimento classificado fecha com o extrato: a soma das partes (uma por linha do DRE)
-- é o valor do movimento no cru, e nenhuma parte é negativa. Falha se uma reparte (casamento
-- forte com vários títulos) perder ou inventar dinheiro. O valor vem de `pluggy_transacoes`,
-- não do silver, para o teste não herdar o erro do modelo.
{{ config(severity = 'error') }}

with partes as (
    select transacao_id, sum(valor) as soma, min(valor) as menor_parte
    from {{ ref('stg_movimentos_classificados') }}
    group by 1
)
select p.transacao_id, p.soma, abs(t.valor_caixa) as valor_no_extrato, p.menor_parte
from partes p
left join {{ source('operacao', 'pluggy_transacoes') }} t on t.transacao_id = p.transacao_id
where t.transacao_id is null
   or abs(p.soma - abs(t.valor_caixa)) > 0.01
   or p.menor_parte < 0
