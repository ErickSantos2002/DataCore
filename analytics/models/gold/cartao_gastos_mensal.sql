{#
  `cartao_gastos_mensal` — quanto se gastou no cartão, por mês, cartão e categoria Pluggy.
  Para o Midas responder "onde o cartão está indo". Entrega 5 do Open Finance;
  spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  - Fonte: transações de contas `CREDIT` de item escolhido, `classe = 'externo'`. O pagamento
    da fatura (`fatura_cartao`) fica fora: não é gasto.
  - Em conta CREDIT a compra tem `valor_caixa` negativo e o estorno, positivo.
  - `compras` = nº de compras (saídas); `valor` = compras − estornos, positivo quando houve
    gasto; categoria nula vira `sem_categoria`.
  - `maior_estabelecimento` = contraparte (ou descrição) da maior compra do grupo.
  - Uma linha por (mes, conta_id, categoria_pluggy).
#}

select
    date_trunc('month', t.data)::date                                   as mes,
    c.conta_id,
    c.banco,
    c.nome                                                              as cartao,
    coalesce(t.categoria, 'sem_categoria')                              as categoria_pluggy,
    count(*) filter (where t.valor_caixa < 0)                           as compras,
    round(-sum(t.valor_caixa), 2)                                       as valor,
    (array_agg(coalesce(nullif(t.contraparte_nome, ''), t.descricao)
               order by t.valor_caixa asc) filter (where t.valor_caixa < 0))[1]
                                                                        as maior_estabelecimento
from {{ source('operacao', 'pluggy_transacoes') }} t
join {{ source('operacao', 'pluggy_contas') }} c
  on c.conta_id = t.conta_id and c.tipo = 'CREDIT'
join {{ source('operacao', 'itens_escolhidos') }} e on e.item_id = c.item_id
where t.classe = 'externo' and t.valor_caixa <> 0
group by 1, 2, 3, 4, 5
