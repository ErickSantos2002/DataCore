{#
  `cartao_posicao` — a posição de cada cartão de crédito vigente: limite, disponível, usado e
  vencimento da fatura. Para o Midas responder "quanto do limite estamos usando".
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Fonte: `operacao.pluggy_contas` com `tipo = 'CREDIT'`, só de item escolhido
    (`itens_escolhidos`): cartão de item abandonado não aparece.
  - Só cartão vigente (`contas_bancarias.vigente`, view 023: lido na última sincronização do
    item): cartão que sumiu da Pluggy ficaria com a última foto para sempre, porque o sync
    não apaga conta.
  - `usado` = limite − disponível; `pct_usado` em 0–100 (nulo se não há limite).
  - Uma linha por cartão (`conta_id`).
#}

select
    c.conta_id,
    c.banco,
    c.nome,
    c.cartao_limite                                                     as limite,
    c.cartao_disponivel                                                 as disponivel,
    c.cartao_limite - c.cartao_disponivel                               as usado,
    round(100 * (c.cartao_limite - c.cartao_disponivel)
          / nullif(c.cartao_limite, 0), 1)                              as pct_usado,
    c.cartao_vencimento                                                 as vencimento_fatura,
    c.lido_em
from {{ source('operacao', 'pluggy_contas') }} c
join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
join {{ source('operacao', 'contas_bancarias') }} cb on cb.conta_id = c.conta_id
where c.tipo = 'CREDIT'
  and cb.vigente
