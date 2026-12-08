{#
  `caixa_x_competencia_mensal` — uma linha por mês do extrato: o mesmo mês no BANCO
  (`caixa_mensal_realizado`) e no PAPEL (`dre_mensal`, por emissão), em pares que medem a
  mesma coisa, e a diferença (banco − papel). Para o Midas dizer "o DRE de outubro deu X,
  mas o caixa fez Y, por causa de Z". Frente 3 do Open Finance; spec
  docs/superpowers/specs/2026-12-08-mes-pelo-banco-design.md

  O `resultado` do DRE desconta o CMV, que não passa no banco; a contrapartida de caixa do
  estoque é a importação. Por isso o par do resultado é `resultado_caixa` ×
  `resultado_papel_sem_cmv` (= resultado + cmv), e importação × importação fica à parte,
  com o CMV ao lado só para informação.

  ⚠️ Só compare mês com `mes_completo`. E leia junto o `pct_saida_*`: o lado banco é em
  boa parte palpite (o a pagar entra no Tiny ~35 dias depois de pago).
#}

with

r as (

    select r.*, r.natureza_dre as natureza_linha
    from {{ ref('caixa_mensal_realizado') }} r

),

banco as (

    select
        mes,
        bool_and(mes_completo)                                                    as mes_completo,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'entrada_cliente')   as entradas_clientes,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'operacional')         as saidas_operacionais,
        sum(valor) filter (where lado = 'saida'
                             and natureza_linha in ('imposto', 'imposto_venda', 'imposto_lucro')) as impostos,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'financeiro')          as tarifas_bancarias,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'importacao')          as importacao,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'divida')              as amortizacao_de_divida,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'dividendo')           as dividendos,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'investimento')        as investimento,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'aporte')            as aporte_socio,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'rendimento')        as rendimento,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where natureza_linha = 'estorno')                                       as estorno,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where natureza_linha = 'aplicacao')                                     as aplicacao_financeira_liquida,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'sem_classificacao') as sem_classificacao_entrada,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'sem_classificacao')   as sem_classificacao_saida,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where natureza_linha = 'outras')                                        as outras,
        -- o que não caiu em balde nenhum (lado trocado: estorno de fornecedor, devolução
        -- a cliente…); testado para ser pequeno, nunca escondido
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where (lado = 'entrada' and natureza_linha not in
                               ('entrada_cliente', 'aporte', 'rendimento', 'estorno',
                                'aplicacao', 'sem_classificacao', 'outras'))
                       or (lado = 'saida' and natureza_linha in ('entrada_cliente', 'aporte',
                               'rendimento')))                                    as fora_dos_baldes,
        sum(case lado when 'entrada' then valor else -valor end)                            as variacao_saldo,
        sum(valor) filter (where lado = 'saida' and linha_dre <> 'aplicacao_financeira')    as saida_total,
        sum(valor) filter (where lado = 'saida' and origem = 'tiny')                        as saida_tiny,
        sum(valor) filter (where lado = 'saida' and origem in ('categoria_sugerida', 'natureza')) as saida_palpite,
        sum(valor) filter (where lado = 'saida' and origem = 'sem_classificacao')           as saida_sem_classificacao
    from r
    group by 1

)

select
    b.mes,
    b.mes_completo,

    -- pares: banco × papel × diferença (banco − papel)
    round(coalesce(b.entradas_clientes, 0), 2)                         as entradas_clientes,
    d.receita_bruta                                                    as receita_bruta_papel,
    round(coalesce(b.entradas_clientes, 0) - d.receita_bruta, 2)       as diferenca_receita,

    round(coalesce(b.saidas_operacionais, 0), 2)                       as saidas_operacionais,
    d.despesa_operacional                                              as despesa_operacional_papel,
    round(coalesce(b.saidas_operacionais, 0) - d.despesa_operacional, 2) as diferenca_despesa,

    round(coalesce(b.impostos, 0), 2)                                  as impostos,
    d.impostos_sobre_venda + d.impostos_sobre_lucro                    as impostos_papel,
    round(coalesce(b.impostos, 0) - (d.impostos_sobre_venda + d.impostos_sobre_lucro), 2)
                                                                       as diferenca_impostos,

    round(coalesce(b.tarifas_bancarias, 0), 2)                         as tarifas_bancarias,
    d.despesa_financeira                                               as despesa_financeira_papel,

    round(coalesce(b.entradas_clientes, 0) - coalesce(b.saidas_operacionais, 0)
          - coalesce(b.impostos, 0) - coalesce(b.tarifas_bancarias, 0), 2) as resultado_caixa,
    d.resultado + d.cmv                                                as resultado_papel_sem_cmv,
    round(coalesce(b.entradas_clientes, 0) - coalesce(b.saidas_operacionais, 0)
          - coalesce(b.impostos, 0) - coalesce(b.tarifas_bancarias, 0)
          - (d.resultado + d.cmv), 2)                                  as diferenca_resultado,
    d.resultado                                                        as resultado_papel,

    round(coalesce(b.importacao, 0), 2)                                as importacao,
    d.importacao                                                       as importacao_papel,
    d.cmv                                                              as cmv_papel,

    round(coalesce(b.amortizacao_de_divida, 0), 2)                     as amortizacao_de_divida,
    d.amortizacao_de_divida                                            as amortizacao_de_divida_papel,
    round(coalesce(b.dividendos, 0), 2)                                as dividendos,
    d.dividendos                                                       as dividendos_papel,
    round(coalesce(b.investimento, 0), 2)                              as investimento,
    d.investimento                                                     as investimento_papel,

    -- só no banco
    round(coalesce(b.aporte_socio, 0), 2)                              as aporte_socio,
    round(coalesce(b.rendimento, 0), 2)                                as rendimento,
    round(coalesce(b.estorno, 0), 2)                                   as estorno,
    round(coalesce(b.aplicacao_financeira_liquida, 0), 2)              as aplicacao_financeira_liquida,
    round(coalesce(b.sem_classificacao_entrada, 0), 2)                 as sem_classificacao_entrada,
    round(coalesce(b.sem_classificacao_saida, 0), 2)                   as sem_classificacao_saida,
    round(coalesce(b.outras, 0), 2)                                    as outras,
    round(coalesce(b.fora_dos_baldes, 0), 2)                           as fora_dos_baldes,
    round(b.variacao_saldo, 2)                                         as variacao_saldo,
    -- o papel dos 2 últimos meses ainda cresce com lançamento retroativo (o a pagar entra
    -- no Tiny ~35 dias depois de pago): diferença de despesa grande aqui é atraso
    b.mes >= (date_trunc('month', (now() at time zone 'America/Sao_Paulo'))
              - interval '1 month')::date                              as papel_provisorio,

    -- confiança do lado banco (saídas, sem aplicação)
    round(100 * coalesce(b.saida_tiny, 0) / nullif(b.saida_total, 0), 1)              as pct_saida_classificada_pelo_tiny,
    round(100 * coalesce(b.saida_palpite, 0) / nullif(b.saida_total, 0), 1)           as pct_saida_por_palpite,
    round(100 * coalesce(b.saida_sem_classificacao, 0) / nullif(b.saida_total, 0), 1) as pct_saida_sem_classificacao
from banco b
left join {{ ref('dre_mensal') }} d on d.mes = b.mes
