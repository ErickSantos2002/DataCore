{% macro hoje_sp() %}
{#-
  "Hoje" no fuso de Sao Paulo. O banco roda em UTC e o Tiny grava datas de SP; depois das
  21h em SP, `current_date` ja e o dia seguinte e faz uma data de hoje parecer futura.
-#}
((now() AT TIME ZONE 'America/Sao_Paulo')::date)
{%- endmacro %}
