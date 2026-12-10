{#
  `stg_movimentos_banco` — todo movimento do banco que a conciliação considera, um por
  `transacao_id`, com o palpite de natureza e o que a conciliação achou para ele. Base do
  `banco_sem_tiny` e do `banco_sem_tiny_mensal` (frente 2 do Open Finance).
  Spec: docs/superpowers/specs/2026-12-08-banco-sem-tiny-design.md

  - Universo = o da conciliação (`app/core/conciliacao_sql.py`): contas BANK dos itens
    escolhidos (view `itens_escolhidos`), `classe = 'externo'`, `valor_caixa <> 0`.
  - Casamentos = os da tabela atual (só a última rodada fica gravada), mesmo que a rodada
    seja velha: descartar faria tudo parecer "sem Tiny". `rodada_em` diz de quando é.
  - Natureza = PALPITE: o primeiro padrão do seed `natureza_movimento` (por `ordem`) que
    bate; senão fornecedor/cliente com documento, outros sem.
#}

{# Tabela, não view: a view com LATERAL sobre o seed faz o planner estimar 1 linha no join
   do `stg_movimentos_classificados` e reavaliar a view por linha (211 s). Refeita a cada build. #}
{{ config(materialized = 'table') }}

with

movimentos as (

    select
        t.transacao_id,
        t.data,
        case when t.valor_caixa < 0 then 'pagar' else 'receber' end      as lado,
        abs(t.valor_caixa)                                               as valor,
        e.banco,
        t.descricao,
        {{ normalizar_texto('t.contraparte_nome') }}                    as contraparte_nome,
        nullif({{ so_digitos('t.contraparte_documento') }}, '')          as contraparte_documento,
        t.categoria                                                      as categoria_pluggy,
        coalesce(t.metodo, t.tipo_operacao)                              as metodo
    from {{ source('operacao', 'pluggy_transacoes') }} t
    join {{ source('operacao', 'pluggy_contas') }} c
      on c.conta_id = t.conta_id and c.tipo = 'BANK'
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = t.item_id
    where t.classe = 'externo' and t.valor_caixa <> 0

),

casamentos as (

    select
        transacao_id,
        min(titulo_id) filter (where forca = 'forte')                    as forte_titulo_id,
        min(titulo_id) filter (where forca = 'provavel')                 as provavel_titulo_id,
        min(criterio)  filter (where forca = 'provavel')                 as provavel_criterio,
        max(valor_titulo) filter (where forca = 'provavel')              as provavel_valor
    from {{ source('operacao', 'conciliacao_casamentos') }}
    where transacao_id is not null
    group by 1

),

rodada as (

    select max(iniciada_em) as rodada_em
    from {{ source('operacao', 'conciliacao_rodadas') }}

)

select
    m.*,
    case when length(m.contraparte_documento) = 14
         then left(m.contraparte_documento, 8) end                      as contraparte_raiz,
    coalesce(nat.natureza,
             case when m.contraparte_documento is not null
                  then case m.lado when 'pagar' then 'fornecedor' else 'cliente' end
                  else 'outros' end)                                    as natureza,
    coalesce(nat.regra,
             case when m.contraparte_documento is not null
                  then 'contraparte com documento, sem padrão'
                  else 'sem padrão e sem documento' end)                as natureza_regra,
    c.forte_titulo_id,
    c.provavel_titulo_id,
    c.provavel_criterio,
    c.provavel_valor,
    r.rodada_em,
    -- movimento de depois do dia da rodada ainda não passou pela conciliação
    m.data > (r.rodada_em at time zone 'America/Sao_Paulo')::date       as ainda_nao_conciliado
from movimentos m
cross join rodada r
left join casamentos c on c.transacao_id = m.transacao_id
left join lateral (
    select n.natureza, n.regra
    from {{ ref('natureza_movimento') }} n
    where n.lado = m.lado
      and case n.campo
            when 'categoria'   then m.categoria_pluggy
            when 'descricao'   then m.descricao
            when 'contraparte' then m.contraparte_nome
          end ilike n.padrao
    order by n.ordem
    limit 1
) nat on true
