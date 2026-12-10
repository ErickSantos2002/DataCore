{#
  `stg_contraparte_categoria` — o histórico de cada contraparte no Tiny (12 meses a partir de
  hoje), por lado: quantas contas, a última, e a categoria que ela mais usa (empate: maior
  valor; conta sem categoria não vence), com o peso. Chave: raiz do CNPJ (8 dígitos) ou
  CPF inteiro. É o PALPITE de onde lançar do `banco_sem_tiny` e a origem
  `categoria_sugerida` do `caixa_mensal_realizado`.
#}

with

titulos as (

    select
        'pagar'                                                         as lado,
        case when length(documento_fornecedor) = 14 then left(documento_fornecedor, 8)
             else documento_fornecedor end                              as chave_doc,
        categoria, categoria_codigo, grupo_dre, data_emissao, valor
    from {{ ref('fato_contas_pagar') }}
    where not cancelada and documento_fornecedor is not null
      and data_emissao >= current_date - interval '12 months'

    union all

    select
        'receber',
        case when length(documento_sacado) = 14 then left(documento_sacado, 8)
             else documento_sacado end,
        categoria, null, null, data_emissao, valor
    from {{ ref('stg_contas_receber') }}
    where coalesce(situacao, '') <> 'cancelada' and documento_sacado is not null
      and not excluida_na_origem
      and data_emissao >= current_date - interval '12 months'

),

por_categoria as (

    select
        lado, chave_doc, categoria, max(categoria_codigo) as categoria_codigo,
        max(grupo_dre) as grupo_dre,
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
        max(pc.categoria_codigo)                                        as categoria_codigo_sugerido,
        max(pc.grupo_dre)                                               as grupo_dre_sugerido,
        -- % das contas da contraparte (inclusive as sem categoria) na categoria sugerida
        round(100.0 * max(pc.contas) / count(*), 0)                     as categoria_sugerida_peso
    from titulos t
    left join por_categoria pc
      on pc.lado = t.lado and pc.chave_doc = t.chave_doc and pc.ordem = 1
    group by t.lado, t.chave_doc

)

select * from historico
