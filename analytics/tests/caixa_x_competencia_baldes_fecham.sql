-- Todo o dinheiro do mês cai num balde do comparativo: a soma dos baldes (com sinal) é a
-- variação do saldo. Pega linha nova (p.ex. de exceção) que não caia em balde nenhum.
{{ config(severity = 'error') }}

select mes, variacao_saldo,
       entradas_clientes + aporte_socio + rendimento + estorno + aplicacao_financeira_liquida
       + sem_classificacao_entrada + outras + fora_dos_baldes
       - saidas_operacionais - impostos - tarifas_bancarias - importacao - amortizacao_de_divida
       - dividendos - investimento - sem_classificacao_saida as soma_dos_baldes
from {{ ref('caixa_x_competencia_mensal') }}
where abs(variacao_saldo - (
       entradas_clientes + aporte_socio + rendimento + estorno + aplicacao_financeira_liquida
       + sem_classificacao_entrada + outras + fora_dos_baldes
       - saidas_operacionais - impostos - tarifas_bancarias - importacao - amortizacao_de_divida
       - dividendos - investimento - sem_classificacao_saida)) > 1
