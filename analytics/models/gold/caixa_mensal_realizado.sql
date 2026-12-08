{#
  `caixa_mensal_realizado` — o mês pelo BANCO (regime de caixa): o que entrou e saiu das
  contas correntes, classificado nas linhas do DRE, dizendo de onde veio cada
  classificação. O total do mês fecha exato com o extrato. Para o Midas comparar com o
  DRE (`caixa_x_competencia_mensal`). Frente 3 do Open Finance; spec
  docs/superpowers/specs/2026-12-08-mes-pelo-banco-design.md

  Universo: contas BANK dos itens escolhidos, todas as classes menos `interno` (entre
  contas nossas, soma zero). `fatura_cartao` → cartao; `socio` → dividendos (saída) ou
  aporte_socio (entrada); `aplicacao` → aplicacao_financeira (fora do resultado).

  `externo`, por `origem`, a primeira que servir:
  1. `tiny` — casamento forte: a linha do DRE da conta (a pagar) ou recebimento de
     clientes (a receber). Casado com várias contas: repartido pelo valor de cada uma.
  2. `categoria_sugerida` — a categoria que a contraparte mais usa no Tiny
     (`stg_contraparte_categoria`) → seed `categoria_dre`. No a receber, ter conta a
     receber = recebimento de clientes.
  3. `natureza` — o palpite do movimento (seed `natureza_movimento`).
  4. `sem_classificacao`.

  `mes_completo`: o mês acabou (fuso de São Paulo), todo banco já tinha movimento num mês
  anterior (o primeiro mês de cada banco é parcial) e todo banco atualizou na Pluggy depois
  do fim do mês. Conservador de propósito.
  `natureza_dre`: a natureza da linha (operacional, imposto, financeiro, divida,
  importacao, investimento, dividendo, aporte, aplicacao, entrada_cliente, rendimento,
  estorno, outras, sem_classificacao), carregada da origem — é por ela que o comparativo
  separa os baldes.
  ⚠️ A sugestão usa o histórico de 12 meses a partir de HOJE: o mix de origem de um mês
  antigo pode mudar entre builds. O total não muda.
#}
{# A classificação por movimento mora em `stg_movimentos_classificados` (08/12/2026). #}

with

tudo as (

    select * from {{ ref('stg_movimentos_classificados') }}

),

-- --------------------------------------------- mês completo
inicio_por_banco as (

    select banco, min(mes) as primeiro_mes from tudo group by 1

),

bancos_escolhidos as (

    select e.banco, i.primeiro_mes, e.atualizado_na_pluggy
    from {{ source('operacao', 'itens_escolhidos') }} e
    left join inicio_por_banco i on i.banco = e.banco

)

select
    t.mes,
    t.lado,
    t.linha_dre,
    t.natureza_dre,
    t.origem,
    count(distinct t.transacao_id)                                      as movimentos,
    round(sum(t.valor), 2)                                              as valor,
    -- o mês acabou (no fuso de São Paulo), todo banco tem extrato desde antes dele e todo
    -- banco atualizou na Pluggy depois do fim dele (banco parado não fecha o mês)
    t.mes < date_trunc('month', (now() at time zone 'America/Sao_Paulo'))::date
      and not exists (select 1 from bancos_escolhidos b
                       where b.primeiro_mes is null or b.primeiro_mes >= t.mes
                          or b.atualizado_na_pluggy is null
                          or (b.atualizado_na_pluggy at time zone 'America/Sao_Paulo')::date
                             < (t.mes + interval '1 month')::date)
                                                                        as mes_completo
from tudo t
group by t.mes, t.lado, t.linha_dre, t.natureza_dre, t.origem
