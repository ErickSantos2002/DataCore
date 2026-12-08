{#
  `banco_sem_tiny` — o que passou pelo banco e não tem conta no Tiny: uma linha por
  movimento dos últimos 180 dias SEM casamento forte na conciliação, com o palpite de
  onde lançar. Para o Midas (agente CFO do HS.OS) dizer o que lançar, onde e para quem
  pedir. Frente 2 do Open Finance; spec
  docs/superpowers/specs/2026-12-08-banco-sem-tiny-design.md

  Tudo aqui é PALPITE com a regra ao lado:
  - `natureza` / `natureza_regra`: do seed `natureza_movimento` (ver `stg_movimentos_banco`);
  - `categoria_sugerida`: a categoria que a mesma contraparte (raiz do CNPJ; CPF inteiro)
    mais usou no Tiny no mesmo lado em 12 meses, com o peso (% das contas dela);
  - `recorrente`: a contraparte teve movimento sem Tiny em 3+ dos últimos 6 meses.

  Casamento provável NÃO tira a linha: vem com o título provável — a conta talvez já
  esteja no Tiny, falta confirmar. A conciliação usada é a última rodada, mesmo velha
  (`conciliacao_rodada_em`); `ainda_nao_conciliado` = movimento de depois da rodada.
#}

with

movimentos as (

    select
        m.*,
        coalesce(m.contraparte_raiz, m.contraparte_documento)            as chave_doc,
        coalesce(m.contraparte_raiz, m.contraparte_documento,
                 {{ normalizar_texto("regexp_replace(m.descricao, '[0-9/.-]+', '', 'g')") }})
                                                                         as chave_recorrencia
    from {{ ref('stg_movimentos_banco') }} m

),

sem_tiny as (

    select * from movimentos
    where forte_titulo_id is null
      and data >= current_date - 180

),

-- ------------------------------------------------ histórico da contraparte no Tiny
titulos as (

    select
        'pagar'                                                         as lado,
        case when length(documento_fornecedor) = 14 then left(documento_fornecedor, 8)
             else documento_fornecedor end                              as chave_doc,
        categoria, grupo_dre, data_emissao, valor
    from {{ ref('fato_contas_pagar') }}
    where not cancelada and documento_fornecedor is not null
      and data_emissao >= current_date - interval '12 months'

    union all

    select
        'receber',
        case when length(documento_sacado) = 14 then left(documento_sacado, 8)
             else documento_sacado end,
        categoria, null, data_emissao, valor
    from {{ ref('stg_contas_receber') }}
    where situacao <> 'cancelada' and documento_sacado is not null
      and not excluida_na_origem
      and data_emissao >= current_date - interval '12 months'

),

por_categoria as (

    select
        lado, chave_doc, categoria, max(grupo_dre) as grupo_dre,
        count(*) as contas, sum(valor) as valor,
        row_number() over (partition by lado, chave_doc
                           order by count(*) desc, sum(valor) desc)    as ordem
    from titulos
    where categoria is not null
    group by lado, chave_doc, categoria

),

historico as (

    select
        t.lado, t.chave_doc,
        count(*)                                                        as contas_no_tiny_12m,
        max(t.data_emissao)                                             as ultima_conta_no_tiny,
        max(pc.categoria)                                               as categoria_sugerida,
        max(pc.grupo_dre)                                               as grupo_dre_sugerido,
        -- % das contas da contraparte (inclusive as sem categoria) na categoria sugerida
        round(100.0 * max(pc.contas) / count(*), 0)                     as categoria_sugerida_peso
    from titulos t
    left join por_categoria pc
      on pc.lado = t.lado and pc.chave_doc = t.chave_doc and pc.ordem = 1
    group by t.lado, t.chave_doc

),

-- ------------------------------------------------ recorrência (sem Tiny, 6 meses)
recorrencia as (

    select
        lado, chave_recorrencia,
        count(distinct date_trunc('month', data))                       as meses_com_movimento_6m,
        round(avg(valor), 2)                                            as valor_medio_6m
    from movimentos
    where forte_titulo_id is null
      and data >= date_trunc('month', current_date) - interval '5 months'
    group by 1, 2

)

select
    s.transacao_id,
    s.data,
    current_date - s.data                                               as dias_desde,
    s.lado,
    s.valor,
    s.banco,
    s.descricao,
    s.contraparte_nome,
    s.contraparte_documento,
    s.contraparte_raiz,
    s.categoria_pluggy,
    s.metodo,
    s.natureza,
    s.natureza_regra,
    coalesce(h.contas_no_tiny_12m, 0)                                   as contas_no_tiny_12m,
    h.ultima_conta_no_tiny,
    h.categoria_sugerida,
    h.grupo_dre_sugerido,
    h.categoria_sugerida_peso,
    coalesce(r.meses_com_movimento_6m, 0)                               as meses_com_movimento_6m,
    coalesce(r.meses_com_movimento_6m, 0) >= 3                          as recorrente,
    r.valor_medio_6m,
    s.provavel_titulo_id                                                as casamento_provavel_titulo_id,
    s.provavel_criterio                                                 as casamento_provavel_criterio,
    s.provavel_valor                                                    as casamento_provavel_valor,
    case
        -- o critério de idade só para valor >= R$ 1 mil: IOF e tarifa de centavos não
        -- viram prioridade alta por serem velhos
        when s.valor >= 10000 or (s.valor >= 1000 and current_date - s.data > 45) then 'alta'
        when s.valor >= 1000                                then 'media'
        else 'baixa'
    end                                                                 as prioridade,
    s.rodada_em                                                         as conciliacao_rodada_em,
    s.ainda_nao_conciliado
from sem_tiny s
left join historico h on h.lado = s.lado and h.chave_doc = s.chave_doc
left join recorrencia r on r.lado = s.lado and r.chave_recorrencia = s.chave_recorrencia
