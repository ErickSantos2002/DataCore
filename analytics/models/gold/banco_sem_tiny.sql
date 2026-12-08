{#
  `banco_sem_tiny` — o que passou pelo banco e não tem conta no Tiny: uma linha por
  movimento dos últimos 180 dias SEM casamento forte na conciliação, com o palpite de
  onde lançar. Para o Midas (agente CFO do HS.OS) dizer o que lançar, onde e para quem
  pedir. Frente 2 do Open Finance; spec
  docs/superpowers/specs/2026-12-08-banco-sem-tiny-design.md

  Tudo aqui é PALPITE com a regra ao lado:
  - `natureza` / `natureza_regra`: do seed `natureza_movimento` (ver `stg_movimentos_banco`);
  - `categoria_sugerida`: a categoria que a mesma contraparte (raiz do CNPJ; CPF inteiro)
    mais usou no Tiny no mesmo lado em 12 meses, com o peso (% das contas dela) — regra em
    `stg_contraparte_categoria`, compartilhada com o `caixa_mensal_realizado`;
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
left join {{ ref('stg_contraparte_categoria') }} h on h.lado = s.lado and h.chave_doc = s.chave_doc
left join recorrencia r on r.lado = s.lado and r.chave_recorrencia = s.chave_recorrencia
