{#
  `semana_pelo_banco` — a semana (segunda a domingo) pelo BANCO, para o resumo de segunda
  do Midas: o que entrou e saiu das contas correntes, por natureza (os mesmos baldes do
  `caixa_x_competencia_mensal`), o saldo no fim da semana e o que ficou para trás —
  pago sem conta no Tiny, recebido ainda sem baixa, alertas de saída.
  Uma linha por semana: as 12 fechadas + a corrente. Frente 5 do Open Finance;
  spec docs/superpowers/specs/2026-12-08-fila-e-semana-design.md

  - `semana_completa`: o domingo passou (fuso SP), todo banco escolhido tem extrato de
    antes da semana e atualizou na Pluggy no domingo ou depois (a sincronização de
    domingo 12h30 cobre o fim de semana; o dbt de segunda cedo já a vê).
  - `saldo_fim`: semana fechada = foto do domingo; corrente = foto mais recente. Soma do
    `disponivel` das contas correntes dos itens escolhidos; NULO se faltar foto de alguma
    conta — e antes de 07/12/2026 não há foto (não se reconstrói saldo para trás).
  - `recebido_ainda_sem_baixa`: entrada da semana casada forte (última rodada) com título
    a receber que o Tiny ainda tem em aberto HOJE — semana velha encolhe quando o Tiny baixa.
  - `alertas_*`: só alertas de movimento do `saidas_fora_do_padrao`, pela data do movimento.
#}

with

hoje as (

    select (now() at time zone 'America/Sao_Paulo')::date as d

),

semanas as (

    select generate_series(
               date_trunc('week', (select d from hoje)) - interval '12 weeks',
               date_trunc('week', (select d from hoje)),
               interval '1 week')::date                                 as semana

),

r as (

    select *, natureza_dre as natureza_linha
    from {{ ref('stg_movimentos_classificados') }}
    where semana >= (select min(semana) from semanas)

),

banco as (

    select
        semana,
        count(distinct transacao_id)                                                     as movimentos,
        sum(valor) filter (where lado = 'entrada')                                       as entradas_total,
        sum(valor) filter (where lado = 'saida')                                         as saidas_total,
        sum(case lado when 'entrada' then valor else -valor end)                         as variacao_extrato,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'entrada_cliente') as entradas_clientes,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'operacional')      as saidas_operacionais,
        sum(valor) filter (where lado = 'saida'
                             and natureza_linha in ('imposto', 'imposto_venda', 'imposto_lucro')) as impostos,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'financeiro')       as tarifas_bancarias,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'importacao')       as importacao,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'divida')           as amortizacao_de_divida,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'dividendo')        as dividendos,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'investimento')     as investimento,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'aporte')         as aporte_socio,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'rendimento')     as rendimento,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where natureza_linha = 'estorno')                                    as estorno,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where natureza_linha = 'aplicacao')                                  as aplicacao_financeira_liquida,
        sum(valor) filter (where lado = 'entrada' and natureza_linha = 'sem_classificacao') as sem_classificacao_entrada,
        sum(valor) filter (where lado = 'saida' and natureza_linha = 'sem_classificacao') as sem_classificacao_saida,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where natureza_linha = 'outras')                                     as outras,
        sum(case lado when 'entrada' then valor else -valor end)
            filter (where (lado = 'entrada' and natureza_linha not in
                               ('entrada_cliente', 'aporte', 'rendimento', 'estorno',
                                'aplicacao', 'sem_classificacao', 'outras'))
                       or (lado = 'saida' and natureza_linha in ('entrada_cliente', 'aporte',
                               'rendimento')))                                    as fora_dos_baldes,
        sum(valor) filter (where lado = 'saida' and origem = 'tiny')                     as saida_pelo_tiny
    from r
    group by semana

),

-- ------------------------------------------------------------- saldo
contas as (

    -- uma linha por conta vigente, pela chave estável (view 023): a reconexão do banco
    -- troca o conta_id, a chave continua a mesma
    select distinct chave
    from {{ source('operacao', 'contas_bancarias') }}
    where vigente and tipo = 'BANK'

),

fotos_por_chave as (

    -- por (chave, dia) vale a foto da conta vigente (item velho não removido segue gravando
    -- foto defasada) e, no empate, a de lido_em mais recente; inclui conta_id de itens
    -- antigos da mesma chave
    select distinct on (cb.chave, f.dia) cb.chave, f.dia, f.disponivel
    from {{ source('operacao', 'pluggy_saldos_diarios') }} f
    join {{ source('operacao', 'contas_bancarias') }} cb on cb.conta_id = f.conta_id
    join contas c on c.chave = cb.chave
    order by cb.chave, f.dia, cb.vigente desc, f.lido_em desc

),

fotos as (

    select dia, sum(disponivel) as disponivel, count(disponivel) as contas_com_foto
    from fotos_por_chave
    group by dia

),

saldo as (

    select
        s.semana,
        case when f.contas_com_foto = (select count(*) from contas) then f.disponivel end as saldo_fim,
        f.dia                                                                           as saldo_dia
    from semanas s
    left join fotos f
      on f.dia = case when s.semana = date_trunc('week', (select d from hoje))::date
                      -- o último dia com foto de TODAS as contas (foto de hoje pode estar parcial)
                      then (select max(dia) from fotos
                             where contas_com_foto = (select count(*) from contas))
                      else s.semana + 6 end

),

-- ------------------------------------------------------------- o que ficou para trás
pago_sem_tiny as (

    select date_trunc('week', data)::date as semana, count(*) as n, sum(valor) as valor
    from {{ ref('banco_sem_tiny') }}
    where lado = 'pagar'          -- o banco_sem_tiny tem os dois lados
      and not ainda_nao_conciliado -- movimento depois da última rodada ainda não teve chance
    group by 1

),

recebido_sem_baixa as (

    -- pelo silver de movimentos (tabela) e não pelo stg_movimentos_banco (view cara)
    select m.semana, count(distinct m.transacao_id) as n, sum(m.valor) as valor
    from r m
    where m.lado = 'entrada'
      and exists (
          select 1
          from {{ source('operacao', 'conciliacao_casamentos') }} cc
          join {{ source('tiny', 'contas_receber') }} cr on cr.id = cc.titulo_id
          where cc.transacao_id = m.transacao_id and cc.forca = 'forte' and cc.lado = 'receber'
            and cr.excluida_na_origem_em is null
            -- mesma régua da Inadimplência: aberto = nem quitado nem cancelado (parcial conta)
            and lower(coalesce(cr.situacao, '')) not in ('recebido', 'pago', 'cancelada', 'cancelado'))
    group by 1

),

alertas as (

    select date_trunc('week', data)::date as semana,
           count(*) as n, count(*) filter (where gravidade = 'alta') as altos
    from {{ ref('saidas_fora_do_padrao') }}
    where transacao_id is not null
    group by 1

),

-- ------------------------------------------------------------- semana completa
inicio_por_banco as (

    select banco, min(data) as primeiro_dia
    from {{ ref('stg_movimentos_classificados') }}
    group by 1

),

bancos_escolhidos as (

    select e.banco, i.primeiro_dia, e.atualizado_na_pluggy
    from {{ source('operacao', 'itens_escolhidos') }} e
    left join inicio_por_banco i on i.banco = e.banco

)

select
    s.semana,
    s.semana + 6                                                       as semana_fim,
    s.semana + 6 < (select d from hoje)
      and not exists (select 1 from bancos_escolhidos b
                       where b.primeiro_dia is null or b.primeiro_dia >= s.semana
                          or b.atualizado_na_pluggy is null
                          or (b.atualizado_na_pluggy at time zone 'America/Sao_Paulo')::date
                             < s.semana + 6)                           as semana_completa,
    coalesce(b.movimentos, 0)                                          as movimentos,
    round(coalesce(b.entradas_total, 0), 2)                            as entradas_total,
    round(coalesce(b.saidas_total, 0), 2)                              as saidas_total,
    round(coalesce(b.variacao_extrato, 0), 2)                          as variacao_extrato,
    round(coalesce(b.entradas_clientes, 0), 2)                         as entradas_clientes,
    round(coalesce(b.saidas_operacionais, 0), 2)                       as saidas_operacionais,
    round(coalesce(b.impostos, 0), 2)                                  as impostos,
    round(coalesce(b.tarifas_bancarias, 0), 2)                         as tarifas_bancarias,
    round(coalesce(b.importacao, 0), 2)                                as importacao,
    round(coalesce(b.amortizacao_de_divida, 0), 2)                     as amortizacao_de_divida,
    round(coalesce(b.dividendos, 0), 2)                                as dividendos,
    round(coalesce(b.investimento, 0), 2)                              as investimento,
    round(coalesce(b.aporte_socio, 0), 2)                              as aporte_socio,
    round(coalesce(b.rendimento, 0), 2)                                as rendimento,
    round(coalesce(b.estorno, 0), 2)                                   as estorno,
    round(coalesce(b.aplicacao_financeira_liquida, 0), 2)              as aplicacao_financeira_liquida,
    round(coalesce(b.sem_classificacao_entrada, 0), 2)                 as sem_classificacao_entrada,
    round(coalesce(b.sem_classificacao_saida, 0), 2)                   as sem_classificacao_saida,
    round(coalesce(b.outras, 0), 2)                                    as outras,
    round(coalesce(b.fora_dos_baldes, 0), 2)                           as fora_dos_baldes,
    round(100.0 * b.saida_pelo_tiny / nullif(b.saidas_total, 0), 1)    as pct_saida_classificada_pelo_tiny,
    round(sa.saldo_fim, 2)                                             as saldo_fim,
    sa.saldo_dia,
    coalesce(p.n, 0)                                                   as pago_sem_tiny,
    round(coalesce(p.valor, 0), 2)                                     as pago_sem_tiny_valor,
    coalesce(rb.n, 0)                                                  as recebido_ainda_sem_baixa,
    round(coalesce(rb.valor, 0), 2)                                    as recebido_ainda_sem_baixa_valor,
    coalesce(a.n, 0)                                                   as alertas_novos,
    coalesce(a.altos, 0)                                               as alertas_altos
from semanas s
left join banco b on b.semana = s.semana
left join saldo sa on sa.semana = s.semana
left join pago_sem_tiny p on p.semana = s.semana
left join recebido_sem_baixa rb on rb.semana = s.semana
left join alertas a on a.semana = s.semana
