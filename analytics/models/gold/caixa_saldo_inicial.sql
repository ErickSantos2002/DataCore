{#
  `caixa_saldo_inicial` — o ponto de partida do caixa projetado: uma linha só, com o saldo
  disponível de hoje nos bancos, de quando ele é, o piso de caixa sugerido pelo histórico
  e o dia em que a projeção começa. A `caixa_semanal` lê daqui.
  Spec: docs/superpowers/specs/2026-12-08-caixa-com-saldo-real-design.md

  ## Saldo

  A soma do `disponivel` da foto mais recente de cada conta corrente (BANK) dos itens
  escolhidos (um por banco). O `disponivel` vem pronto do backend, pela regra da aba Bancos
  (Santander = saldo + aplicação automática; Itaú e Bradesco = só o saldo) — a regra NÃO
  é reescrita aqui. Cartão nunca entra.

  **Saldo velho não vale.** Se algum banco escolhido não atualiza na Pluggy há mais de
  3 dias (`atualizado_na_pluggy`, como na aba Bancos — a data da foto não serve, porque a
  foto é regravada mesmo com o item em erro), ou não tem foto com `disponivel`, o saldo é
  NULO e `saldo_motivo` diz qual banco. Nunca um total parcial com cara de total.

  ## Início da projeção

  O saldo já contém o que entrou e saiu no dia dele: a projeção começa no dia SEGUINTE ao
  do saldo (no fuso de São Paulo). Build das 05:00 UTC (saldo de ontem) → começa hoje;
  build da tarde (saldo de hoje) → começa amanhã. Sem saldo, `current_date`, como antes.

  ## Piso sugerido

  A mediana do que saiu do banco em 4 semanas seguidas, nas últimas 26 semanas do extrato
  (contas BANK dos itens escolhidos; classes `externo` e `fatura_cartao`; fora `interno`,
  `aplicacao` e `socio` — retirada é decisão, não obrigação). A mediana impede que um mês
  de importação infle o piso. Com menos de 8 semanas de extrato, nulo. Medido em
  08/12/2026: ≈ R$ 611 mil.
#}

{% set frescor_dias = 3 %}

with

escolhidos as (

    select item_id, banco, atualizado_na_pluggy
    from {{ source('operacao', 'itens_escolhidos') }}

),

contas as (

    select c.conta_id, e.banco, e.atualizado_na_pluggy
    from {{ source('operacao', 'pluggy_contas') }} c
    join escolhidos e on e.item_id = c.item_id
    where c.tipo = 'BANK'

),

ultima_foto as (

    select distinct on (f.conta_id) f.conta_id, f.disponivel
    from {{ source('operacao', 'pluggy_saldos_diarios') }} f
    join contas c on c.conta_id = f.conta_id
    order by f.conta_id, f.dia desc

),

por_banco as (

    select
        c.banco,
        min(c.atualizado_na_pluggy)                                     as atualizado_na_pluggy,
        sum(u.disponivel)                                               as disponivel,
        bool_or(u.disponivel is null)                                   as falta_foto
    from contas c
    left join ultima_foto u on u.conta_id = c.conta_id
    group by c.banco

),

saldo as (

    select
        -- coalesce dentro: bool_and ignora nulo, e banco sem data viraria "fresco"
        bool_and(coalesce(not falta_foto
                          and atualizado_na_pluggy >= now() - interval '{{ frescor_dias }} days',
                          false))                                       as fresco,
        sum(disponivel)                                                 as soma,
        min(atualizado_na_pluggy)                                       as lido_em,
        string_agg(banco, ', ' order by banco)                          as bancos,
        string_agg(
            case
                when falta_foto then banco || ' sem saldo lido'
                when atualizado_na_pluggy is null
                  or atualizado_na_pluggy < now() - interval '{{ frescor_dias }} days'
                    then banco || ' sem atualização desde '
                         || coalesce(to_char(atualizado_na_pluggy at time zone 'America/Sao_Paulo', 'DD/MM'), 'nunca')
            end, '; ' order by banco)                                   as motivo,
        count(*)                                                        as bancos_n
    from por_banco

),

saidas_semanais as (

    select date_trunc('week', t.data)::date as semana, -sum(t.valor_caixa) as saida
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join contas c on c.conta_id = t.conta_id
    where t.valor_caixa < 0
      and t.classe in ('externo', 'fatura_cartao')
      and t.data >= date_trunc('week', current_date)::date - 7 * 26
      and t.data <  date_trunc('week', current_date)::date
    group by 1

),

janelas as (

    -- 4 semanas seguidas; semana sem saída conta como zero (generate_series cobre todas)
    select
        s.semana,
        sum(coalesce(ss.saida, 0)) over (order by s.semana rows 3 preceding) as saida_4_semanas,
        count(*) over (order by s.semana rows 3 preceding)                 as semanas_na_janela
    from generate_series(
            (select min(semana) from saidas_semanais),
            date_trunc('week', current_date)::date - 7,
            interval '7 days') as s(semana)
    left join saidas_semanais ss on ss.semana = s.semana::date

),

piso as (

    select
        (select count(*) from saidas_semanais)                          as semanas_de_extrato,
        percentile_cont(0.5) within group (order by saida_4_semanas)
            filter (where semanas_na_janela = 4)                        as mediana
    from janelas

)

select
    case when s.fresco and s.bancos_n > 0 then s.soma end               as saldo_inicial,
    s.lido_em                                                           as saldo_lido_em,
    case
        when s.bancos_n = 0 or s.bancos_n is null then 'nenhum banco conectado'
        when not s.fresco then s.motivo
    end                                                                 as saldo_motivo,
    s.bancos                                                            as bancos_somados,
    case
        when s.fresco and s.bancos_n > 0
            -- saldo de 2-3 dias atrás (ainda fresco) não volta a projeção para o passado:
            -- o macro trata `data_ref` como "hoje" (vencido, ritmo)
            then greatest((s.lido_em at time zone 'America/Sao_Paulo')::date + 1, current_date)
        else current_date
    end                                                                 as inicio_projecao,
    case when p.semanas_de_extrato >= 8 then round(p.mediana::numeric, 2) end as piso_sugerido,
    p.semanas_de_extrato
from saldo s
cross join piso p
