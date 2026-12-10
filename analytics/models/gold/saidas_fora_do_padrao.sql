{#
  `saidas_fora_do_padrao` — alertas sobre as saídas do banco: um por linha, com o tipo, o
  "normal" usado na comparação, o tamanho do desvio e uma frase pronta. O alerta NÃO afirma
  erro: diz "olhe isto"; o Midas decide o que levar ao Erick e ao Nicholson.
  Frente 4 do Open Finance; spec docs/superpowers/specs/2026-12-08-saidas-fora-do-padrao-design.md

  Universo: saídas do `stg_movimentos_banco` (contas correntes, classe externo). Alertas
  sobre movimentos dos últimos 90 dias; o "normal" olha até 12 meses para trás.

  Regras por contraparte (duplicidade, contraparte_nova, acima_do_normal,
  recorrente_faltou): só movimento COM documento (sem ele, a chave seria a descrição e
  "PIX ENVIADO" viraria uma contraparte falsa) e fora das naturezas imposto, folha, tarifa,
  dívida, importação e cartão (DARF vai sempre para a mesma raiz; parcela repete o valor).
  Essas naturezas são vigiadas no mês (`natureza_fora_da_curva`).
#}

{% set fora_das_regras_por_contraparte = "('imposto', 'folha', 'tarifa', 'divida', 'importacao', 'cartao')" %}

with

saidas as (

    select
        m.*,
        coalesce(m.contraparte_raiz, m.contraparte_documento)          as chave,
        m.forte_titulo_id is not null or m.provavel_titulo_id is not null as tem_conta_no_tiny
    from {{ ref('stg_movimentos_banco') }} m
    where m.lado = 'pagar'
      and m.data >= {{ hoje_sp() }} - interval '12 months'

),

por_contraparte as (

    select * from saidas
    where chave is not null
      and natureza not in {{ fora_das_regras_por_contraparte }}

),

-- ------------------------------------------------------------- duplicidade
-- Meses em que a (contraparte, valor) teve 2+ saídas no mesmo dia. Quem faz isso todo mês
-- (duas apólices, dois boletos iguais) não está duplicando: é o padrão da contraparte.
meses_com_par as (

    select chave, valor, date_trunc('month', data) as mes
    from por_contraparte
    group by chave, valor, data, date_trunc('month', data)
    having count(*) >= 2

),

duplicidade as (

    select
        s.*,
        ant.transacao_id                                                as relacionado,
        s.data - ant.data                                               as dias,
        ant.tem_conta_no_tiny                                           as relacionado_tem_conta
    from por_contraparte s
    cross join lateral (
        select a.transacao_id, a.data, a.tem_conta_no_tiny
        from por_contraparte a
        where a.chave = s.chave and a.valor = s.valor
          and a.transacao_id <> s.transacao_id
          and (a.data < s.data or (a.data = s.data and a.transacao_id < s.transacao_id))
          and a.data >= s.data - 7
        order by a.data desc, a.transacao_id desc
        limit 1
    ) ant
    where s.valor >= 500
      and s.data >= {{ hoje_sp() }} - 90
      -- par recorrente: 2+ meses ANTERIORES ao do movimento com o mesmo par no mesmo dia.
      -- O primeiro mês (e o segundo) de um par continua sendo alerta.
      and (select count(distinct p.mes) from meses_com_par p
            where p.chave = s.chave and p.valor = s.valor
              and p.mes < date_trunc('month', s.data)) < 2

),

-- ------------------------------------------------------------- contraparte nova
primeira as (

    select coalesce(contraparte_raiz, contraparte_documento) as chave, min(data) as primeira_data
    from {{ ref('stg_movimentos_banco') }}
    where lado = 'pagar' and coalesce(contraparte_raiz, contraparte_documento) is not null
    group by coalesce(contraparte_raiz, contraparte_documento)

),

contraparte_nova as (

    select s.*
    from por_contraparte s
    join primeira p on p.chave = s.chave and p.primeira_data = s.data
    left join {{ ref('stg_contraparte_categoria') }} h
      on h.lado = 'pagar' and h.chave_doc = s.chave
    where h.chave_doc is null
      and s.valor >= 5000
      and s.data >= {{ hoje_sp() }} - 90

),

-- ------------------------------------------------------------- acima do normal
acima as (

    select s.*, hist.mediana, hist.maximo, hist.pagamentos
    from por_contraparte s
    cross join lateral (
        select percentile_cont(0.5) within group (order by a.valor) as mediana,
               max(a.valor)                                        as maximo,
               count(*)                                            as pagamentos
        from por_contraparte a
        where a.chave = s.chave
          and a.data < s.data and a.data >= s.data - interval '6 months'
    ) hist
    where s.data >= {{ hoje_sp() }} - 90
      and s.valor >= 1000
      and hist.pagamentos >= 3
      and s.valor >= 2 * hist.mediana
      -- e acima de tudo que já se viu: o benefício mensal grande no meio de débitos
      -- pequenos (Flash) não é desvio, é o padrão daquela contraparte
      and s.valor >= 1.5 * hist.maximo

),

-- ------------------------------------------------------------- pessoa física
pessoa_fisica as (

    select s.*
    from saidas s
    where length(s.contraparte_documento) = 11
      and s.valor >= 5000
      and s.natureza <> 'folha'
      and s.data >= {{ hoje_sp() }} - 90

),

por_movimento as (

    select 'duplicidade' as tipo, transacao_id, relacionado as relacionado_transacao_id,
           data, valor, contraparte_nome, contraparte_documento, natureza, banco, descricao,
           tem_conta_no_tiny, relacionado_tem_conta, valor as normal, dias::numeric as desvio,
           dias || ' dia(s) depois de outra saída de mesmo valor para a mesma contraparte' as detalhe
    from duplicidade
    union all
    select 'contraparte_nova', transacao_id, null, data, valor, contraparte_nome,
           contraparte_documento, natureza, banco, descricao, tem_conta_no_tiny, null::boolean, null::numeric, valor,
           'primeira saída para esta contraparte, sem histórico no Tiny'
    from contraparte_nova
    union all
    select 'acima_do_normal', transacao_id, null, data, valor, contraparte_nome,
           contraparte_documento, natureza, banco, descricao, tem_conta_no_tiny, null::boolean,
           round(mediana::numeric, 2), round((valor / nullif(mediana, 0))::numeric, 1),
           replace(to_char(round((valor / nullif(mediana, 0))::numeric, 1), 'FM9990.0'), '.', ',')
             || '× a mediana dos '
             || pagamentos || ' pagamentos dos 6 meses anteriores'
    from acima
    union all
    select 'pessoa_fisica_alta', transacao_id, null, data, valor, contraparte_nome,
           contraparte_documento, natureza, banco, descricao, tem_conta_no_tiny, null::boolean, null::numeric, valor,
           'saída para pessoa física (CPF), fora da folha'
    from pessoa_fisica

),

-- ------------------------------------------------------------- recorrente que faltou
recorrentes as (

    select
        chave,
        max(contraparte_nome)                                           as contraparte_nome,
        max(contraparte_documento)                                      as contraparte_documento,
        max(natureza)                                                   as natureza,
        max(banco)                                                      as banco,
        max(descricao)                                                  as descricao,
        count(distinct date_trunc('month', data))                       as meses,
        percentile_cont(0.5) within group (order by extract(day from data)) as dia_costume,
        percentile_cont(0.5) within group (order by valor)              as valor_mediano
    from por_contraparte
    where data >= date_trunc('month', {{ hoje_sp() }}) - interval '4 months'
      and data <  date_trunc('month', {{ hoje_sp() }})
    group by chave

),

recorrente_faltou as (

    select r.*,
           round((extract(day from {{ hoje_sp() }}) - r.dia_costume)::numeric) as dias_atraso
    from recorrentes r
    where r.meses >= 3
      -- carência de 7 dias, mas no máximo até o penúltimo dia do mês: quem paga dia 25
      -- seria cobrado no dia 32, que não existe (o alerta some quando o mês vira)
      and extract(day from {{ hoje_sp() }}) > least(r.dia_costume + 7,
                 extract(day from (date_trunc('month', {{ hoje_sp() }}) + interval '1 month - 1 day')) - 1)
      and not exists (select 1 from por_contraparte p
                       where p.chave = r.chave
                         and p.data >= date_trunc('month', {{ hoje_sp() }}))

),

-- ------------------------------------------------------------- natureza fora da curva
meses as (

    select generate_series(
               (select date_trunc('month', min(data)) from saidas),
               date_trunc('month', {{ hoje_sp() }}),
               interval '1 month')::date                                as mes

),

naturezas as (

    select distinct natureza from saidas

),

soma_mes as (

    select m.mes, n.natureza, coalesce(sum(s.valor), 0)                 as valor
    from meses m
    cross join naturezas n
    left join saidas s
      on date_trunc('month', s.data)::date = m.mes and s.natureza = n.natureza
    group by 1, 2

),

curva as (

    select
        a.mes, a.natureza, a.valor,
        (select percentile_cont(0.5) within group (order by b.valor)
           from soma_mes b
          where b.natureza = a.natureza
            and b.mes <  a.mes and b.mes >= a.mes - interval '6 months')  as mediana,
        (select count(*) from soma_mes b
          where b.natureza = a.natureza
            and b.mes <  a.mes and b.mes >= a.mes - interval '6 months')  as meses_base
    from soma_mes a
    where (a.mes <  date_trunc('month', {{ hoje_sp() }})
           and a.mes >= date_trunc('month', {{ hoje_sp() }}) - interval '3 months')
       or (a.mes = date_trunc('month', {{ hoje_sp() }}) and extract(day from {{ hoje_sp() }}) > 20)

),

natureza_fora as (

    select * from curva
    where meses_base = 6
      and mediana > 0
      and valor >= 1.5 * mediana
      and valor - mediana >= 5000

),

por_mes as (

    select 'recorrente_faltou' as tipo, chave, date_trunc('month', {{ hoje_sp() }})::date as data,
           round(valor_mediano::numeric, 2) as valor, contraparte_nome, contraparte_documento,
           natureza, banco, descricao, round(valor_mediano::numeric, 2) as normal,
           dias_atraso::numeric as desvio,
           'pagou em ' || meses || ' dos 4 meses anteriores, por volta do dia '
             || round(dia_costume::numeric) || ', e ainda não pagou este mês ('
             || dias_atraso || ' dias depois do costume)'                as detalhe
    from recorrente_faltou
    union all
    select 'natureza_fora_da_curva', natureza, mes, round(valor, 2), null, null, natureza,
           null, null, round(mediana::numeric, 2), round((valor / mediana)::numeric, 1),
           'saídas de ' || natureza || ' em ' || to_char(mes, 'MM/YYYY') || ': R$ '
             || replace(to_char(round(valor), 'FM999,999,990'), ',', '.') || ', '
             || replace(to_char(round((valor / mediana)::numeric, 1), 'FM9990.0'), '.', ',')
             || '× a mediana dos 6 meses anteriores (R$ '
             || replace(to_char(round(mediana::numeric), 'FM999,999,990'), ',', '.') || ')'
    from natureza_fora

),

alertas_de_mes as (

    select
        tipo || ':' || chave || ':' || to_char(data, 'YYYY-MM')          as alerta_id,
        tipo,
        'media'                                                         as gravidade,
        data,
        null::text                                                      as transacao_id,
        null::text                                                      as relacionado_transacao_id,
        valor, contraparte_nome, contraparte_documento, natureza, banco, descricao,
        normal, desvio,
        case when tipo = 'recorrente_faltou'
             then coalesce(contraparte_nome, descricao, 'contraparte sem nome') || ': ' || detalhe
             else detalhe end                                           as explicacao,
        null::boolean                                                   as tem_conta_no_tiny,
        null::boolean                                                   as relacionado_tem_conta_no_tiny
    from por_mes

),

alertas as (

    select
        tipo || ':' || transacao_id                                     as alerta_id,
        tipo,
        case
            when tipo in ('duplicidade', 'pessoa_fisica_alta')               then 'alta'
            when tipo = 'contraparte_nova' and valor >= 20000                then 'alta'
            else 'media'
        end                                                             as gravidade,
        data, transacao_id, relacionado_transacao_id, valor,
        contraparte_nome, contraparte_documento, natureza, banco, descricao,
        normal, desvio,
        'R$ ' || replace(to_char(round(valor), 'FM999,999,990'), ',', '.') || ' para '
            || coalesce(contraparte_nome, descricao, 'contraparte sem nome') || ' em ' || to_char(data, 'DD/MM')
            || ': ' || detalhe                                          as explicacao,
        tem_conta_no_tiny,
        relacionado_tem_conta                                           as relacionado_tem_conta_no_tiny
    from por_movimento

)

select * from alertas
union all
select * from alertas_de_mes
