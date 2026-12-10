{#
  `investimentos_posicao` — a posição atual dos investimentos (CDB, fundos etc.) com saldo.
  Para o Midas responder "quanto temos aplicado, onde e a que taxa".
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Fonte: `operacao.pluggy_investimentos`, só de item escolhido (`itens_escolhidos`).
  - Só `saldo > 0`: aplicação zerada (resgatada) não é posição.
  - Só o que veio na última leitura do item: o sync faz upsert e nunca apaga, então um
    investimento resgatado e retirado da Pluggy ficaria com o último saldo para sempre.
    Mantemos `lido_em` a até 1 dia do `max(lido_em)` do item (a folga cobre uma leitura
    que grava os investimentos em lotes com segundos de diferença).
  - `data_posicao` nula vira `lido_em::date`, igual à diária.
  - `banco` vem de `itens_escolhidos`. Uma linha por investimento (`investimento_id`).
#}

with lidos as (
    select
        i.*,
        e.banco,
        max(i.lido_em) over (partition by i.item_id) as ultima_leitura
    from {{ source('operacao', 'pluggy_investimentos') }} i
    join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = i.item_id
)

select
    investimento_id,
    banco,
    tipo,
    subtipo,
    nome,
    emissor,
    saldo,
    taxa,
    tipo_taxa,
    vencimento,
    coalesce(data_posicao, lido_em::date) as data_posicao,
    lido_em
from lidos
where saldo > 0
  and lido_em >= ultima_leitura - interval '1 day'
