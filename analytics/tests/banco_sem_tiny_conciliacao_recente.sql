-- Conciliação sem rodada há mais de 3 dias: o `banco_sem_tiny` usa os casamentos velhos e
-- os movimentos novos aparecem todos como sem Tiny. Avisa (o Midas vê pela
-- `conciliacao_rodada_em`).
{{ config(severity = 'warn') }}

select max(iniciada_em) as ultima_rodada
from {{ source('operacao', 'conciliacao_rodadas') }}
having coalesce(max(iniciada_em) < now() - interval '3 days', true)
