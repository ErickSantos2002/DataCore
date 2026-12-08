-- A semana fecha com o extrato: variação = soma dos baldes (com sinal), e a variação é a
-- mesma do silver de movimentos. Pega linha nova que não caia em balde nenhum.
{{ config(severity = 'error') }}

with s as (select * from {{ ref('semana_pelo_banco') }}),
extrato as (
    select semana, round(sum(case lado when 'entrada' then valor else -valor end), 2) as v
    from {{ ref('stg_movimentos_classificados') }} group by 1
)
select s.semana, s.variacao_extrato, e.v
from s
left join extrato e on e.semana = s.semana
where abs(s.variacao_extrato - coalesce(e.v, 0)) > 1
   or abs(s.variacao_extrato - (
       entradas_clientes + aporte_socio + rendimento + estorno + aplicacao_financeira_liquida
       + sem_classificacao_entrada + outras + fora_dos_baldes
       - saidas_operacionais - impostos - tarifas_bancarias - importacao - amortizacao_de_divida
       - dividendos - investimento - sem_classificacao_saida)) > 1
