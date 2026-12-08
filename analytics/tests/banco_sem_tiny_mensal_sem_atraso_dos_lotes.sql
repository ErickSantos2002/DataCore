-- Movimento de antes de 30/09/2026 não mede atraso de lançamento: a conta lançada em dia
-- tem `created_at` dos lotes de carga (05-06/09, 29/09) e fica de fora, então só as
-- lançadas com atraso sobrariam — a mediana desses meses pareceria pior do que foi.
{{ config(severity = 'error') }}

select mes, lado, natureza, mediana_dias_ate_lancar, valor_lancado_depois
from {{ ref('banco_sem_tiny_mensal') }}
where mes < date '2026-10-01'
  and (mediana_dias_ate_lancar is not null or valor_lancado_depois is not null)
