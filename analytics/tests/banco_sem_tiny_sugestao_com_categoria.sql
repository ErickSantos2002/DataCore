-- Peso da categoria sugerida sem a categoria não diz nada ("60% em —").
{{ config(severity = 'error') }}

select transacao_id, categoria_sugerida, categoria_sugerida_peso
from {{ ref('banco_sem_tiny') }}
where (categoria_sugerida is null) <> (categoria_sugerida_peso is null)
