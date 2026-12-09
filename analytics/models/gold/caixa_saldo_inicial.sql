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

  A Pluggy sincroniza às 12h30 (São Paulo): o saldo tem a manhã, não a tarde. Lido antes
  das 18h, a projeção começa no PRÓPRIO dia do saldo — a manhã conta de novo (pessimista;
  o que a conciliação casou já sai); lido depois das 18h, começa no dia seguinte. Nunca
  antes de hoje. Sem saldo, `current_date`, como antes. (Revisão de 08/12/2026: começar no
  dia seguinte perdia a tarde inteira, no lado otimista.)

  **Conciliação parada também anula o saldo.** Se a última rodada da conciliação tem mais
  de 3 dias, nada sai da projeção por "já pago no banco" e o saldo contaria esse dinheiro
  duas vezes: `saldo_inicial` nulo, com motivo.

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

    -- contas vigentes pela chave estável (view 023): conta que sumiu da Pluggy não entra
    select c.conta_id, c.item_id, e.banco, e.atualizado_na_pluggy
    from {{ source('operacao', 'contas_bancarias') }} c
    join escolhidos e on e.item_id = c.item_id
    where c.vigente and c.tipo = 'BANK'

),

ultima_foto as (

    select distinct on (f.conta_id) f.conta_id, f.disponivel
    from {{ source('operacao', 'pluggy_saldos_diarios') }} f
    join contas c on c.conta_id = f.conta_id
    order by f.conta_id, f.dia desc

),

por_banco as (

    -- parte dos escolhidos: banco sem conta BANK vigente aparece com disponivel nulo
    -- (falta_foto = true) e anula o saldo, em vez de sumir da soma
    select
        e.banco,
        min(e.atualizado_na_pluggy)                                     as atualizado_na_pluggy,
        sum(u.disponivel)                                               as disponivel,
        bool_or(u.disponivel is null)                                   as falta_foto
    from escolhidos e
    left join contas c on c.item_id = e.item_id
    left join ultima_foto u on u.conta_id = c.conta_id
    group by e.banco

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

-- a conciliação tira da projeção o que já está no saldo; sem rodada recente, o saldo
-- contaria de novo o que ainda está aberto no Tiny — então ele não vale
conciliacao as (

    select max(iniciada_em) as ultima_rodada
    from {{ source('operacao', 'conciliacao_rodadas') }}

),

saidas_semanais as (

    select date_trunc('week', t.data)::date as semana, -sum(t.valor_caixa) as saida
    from {{ source('operacao', 'pluggy_transacoes') }} t
    -- o piso olha o extrato de todas as contas BANK dos itens escolhidos, vigentes ou não:
    -- saída de conta que parou de vir na Pluggy continua sendo saída que aconteceu
    join {{ source('operacao', 'contas_bancarias') }} c
      on c.conta_id = t.conta_id and c.escolhida and c.tipo = 'BANK'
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
    case when s.fresco and s.bancos_n > 0 and k.conciliada then s.soma end as saldo_inicial,
    s.lido_em                                                           as saldo_lido_em,
    case
        when s.bancos_n = 0 or s.bancos_n is null then 'nenhum banco conectado'
        when not s.fresco then s.motivo
        when not k.conciliada then 'conciliação sem rodada desde '
             || coalesce(to_char(k.ultima_rodada at time zone 'America/Sao_Paulo', 'DD/MM'), 'nunca')
    end                                                                 as saldo_motivo,
    s.bancos                                                            as bancos_somados,
    case
        when s.fresco and s.bancos_n > 0 and k.conciliada
            -- saldo lido antes das 18h (a sincronização é às 12h30) não tem a tarde: a
            -- projeção começa no próprio dia — o erro fica no lado pessimista. Saldo de
            -- 2-3 dias atrás não volta a projeção para o passado.
            then greatest(
                     (s.lido_em at time zone 'America/Sao_Paulo')::date
                     + case when extract(hour from s.lido_em at time zone 'America/Sao_Paulo') >= 18
                            then 1 else 0 end,
                     current_date)
        else current_date
    end                                                                 as inicio_projecao,
    case when p.semanas_de_extrato >= 8 then round(p.mediana::numeric, 2) end as piso_sugerido,
    p.semanas_de_extrato
from saldo s
cross join piso p
cross join (
    select ultima_rodada,
           coalesce(ultima_rodada >= now() - interval '{{ frescor_dias }} days', false) as conciliada
    from conciliacao
) k
