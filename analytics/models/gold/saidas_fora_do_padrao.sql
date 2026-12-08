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
      and m.data >= current_date - interval '12 months'

),

por_contraparte as (

    select * from saidas
    where chave is not null
      and natureza not in {{ fora_das_regras_por_contraparte }}

),

-- ------------------------------------------------------------- duplicidade
duplicidade as (

    select
        s.*,
        ant.transacao_id                                                as relacionado,
        s.data - ant.data                                               as dias
    from por_contraparte s
    cross join lateral (
        select a.transacao_id, a.data
        from por_contraparte a
        where a.chave = s.chave and a.valor = s.valor
          and a.transacao_id <> s.transacao_id
          and (a.data < s.data or (a.data = s.data and a.transacao_id < s.transacao_id))
          and a.data >= s.data - 7
        order by a.data desc, a.transacao_id desc
        limit 1
    ) ant
    where s.valor >= 500
      and s.data >= current_date - 90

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
      and s.data >= current_date - 90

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
    where s.data >= current_date - 90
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
      and s.data >= current_date - 90

),

por_movimento as (

    select 'duplicidade' as tipo, transacao_id, relacionado as relacionado_transacao_id,
           data, valor, contraparte_nome, contraparte_documento, natureza, banco, descricao,
           tem_conta_no_tiny, valor as normal, dias::numeric as desvio,
           dias || ' dia(s) depois de outra saída de mesmo valor para a mesma contraparte' as detalhe
    from duplicidade
    union all
    select 'contraparte_nova', transacao_id, null, data, valor, contraparte_nome,
           contraparte_documento, natureza, banco, descricao, tem_conta_no_tiny, null, valor,
           'primeira saída para esta contraparte, sem histórico no Tiny'
    from contraparte_nova
    union all
    select 'acima_do_normal', transacao_id, null, data, valor, contraparte_nome,
           contraparte_documento, natureza, banco, descricao, tem_conta_no_tiny,
           round(mediana::numeric, 2), round((valor / nullif(mediana, 0))::numeric, 1),
           round((valor / nullif(mediana, 0))::numeric, 1) || '× a mediana dos '
             || pagamentos || ' pagamentos dos 6 meses anteriores'
    from acima
    union all
    select 'pessoa_fisica_alta', transacao_id, null, data, valor, contraparte_nome,
           contraparte_documento, natureza, banco, descricao, tem_conta_no_tiny, null, valor,
           'saída para pessoa física (CPF), fora da folha'
    from pessoa_fisica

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
            || coalesce(contraparte_nome, descricao) || ' em ' || to_char(data, 'DD/MM')
            || ': ' || detalhe                                          as explicacao,
        tem_conta_no_tiny
    from por_movimento

)

select * from alertas
