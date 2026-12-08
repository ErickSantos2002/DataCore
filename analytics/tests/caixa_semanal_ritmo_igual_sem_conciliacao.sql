{#
  O ritmo de pagamento não depende da conciliação: com ou sem os títulos pagos no banco,
  `ritmo_saida` de cada semana é o mesmo, e a saída estimada nunca passa do ritmo.
  Pega o "fan-out" de quando a mesma chave e semana tem conta paga no banco e conta ainda
  aberta (revisão de 08/12/2026).
#}

{{ config(severity = 'error') }}

{% set ref_data = '(select inicio_projecao from ' ~ ref('caixa_saldo_inicial') ~ ')' %}

with sem as (

    {{ caixa_projetado(ref_data) }}

)

select c.semana, c.ritmo_saida, s.ritmo_saida as ritmo_sem_conciliacao, c.saida_estimada
from {{ ref('caixa_semanal') }} c
join sem s on s.semana = c.semana
where abs(c.ritmo_saida - s.ritmo_saida) > 0.01
   or c.saida_estimada > c.ritmo_saida + 0.01
