{#
  `divida_posicao` — a dívida da empresa, uma linha por dívida, com a origem de onde ela foi
  lida. Para o Midas responder "quanto devemos, a quem e até quando".
  Entrega 5 do Open Finance; spec docs/superpowers/specs/2026-12-10-custos-cartao-divida-investimentos-design.md

  ⚠️ **Não somar entre origens.** O mesmo empréstimo pode estar no Tiny e no extrato (ver
  "Sobreposição" abaixo). Some dentro de uma origem; entre origens, só o que tiver
  `sobrepoe_tiny` falso.

  ## As três origens

  - **`pluggy`** — o que o banco informa pelo Open Finance, só de item escolhido
    (`itens_escolhidos`): empréstimo com `saldo_devedor > 0` e cheque especial usado
    (`pluggy_contas.cheque_especial_usado > 0`, conta corrente). O empréstimo do produto
    `CHEQUE_ESPECIAL` fica de fora: o uso real do cheque especial é o da conta, e contar os
    dois dobraria a mesma dívida. `parcela_valor` = próxima parcela informada pelo banco.
    Foto velha não entra (o sync só faz upsert, nunca apaga): o empréstimo precisa ter
    `lido_em` a até 1 dia do `max(lido_em)` do item (como `investimentos_posicao`), e o
    cheque especial precisa ser de conta vigente (`contas_bancarias.vigente`, view 023).
  - **`tiny_parcelamento`** — cada LOTE de parcelamento do Tiny que ainda tem conta em
    aberto: saldo aberto, número de contas abertas, próximo e último vencimento abertos. O
    lote e a marca de parcelamento são os do `fato_contas_pagar` (`parcela_de_parcelamento`,
    seção "Parcelamento: mes_dre" do cabeçalho dele: dívida ou imposto, mesmo fornecedor +
    código + emissão, 2 contas ou mais, alguma vencendo a mais de 60 dias). A chave
    normalizada do fornecedor vem do `stg_contas_pagar`, a mesma que o fato usa para formar
    o lote. Lote todo pago não aparece. Entram também os parcelamentos de imposto.
    ⚠️ O saldo é o que o Tiny tem em aberto: parcela paga no banco e ainda não baixada no
    Tiny continua contando (em 10/12/2026 as parcelas de out–dez do Itaú estavam assim).
  - **`extrato_giro`** — as parcelas "PARCELA GIRO n/N" debitadas no extrato (só lançamento
    efetivado, `POSTED`; o agendado `PENDING` ainda não foi pago). Pela mais recente de cada
    contrato: `parcelas_restantes = N − n`, `saldo = restantes × valor da última parcela`,
    `estimado = true` (sem juros: o extrato só tem a parcela). Próximo e último vencimento
    são estimados mês a mês a partir da data da última parcela.

  ## Um contrato de giro ou dois

  O extrato não traz número de contrato. O contrato é identificado por banco + N + MÊS DE
  INÍCIO (mês do débito menos n − 1 meses): um giro novo com o mesmo N e outro n (3/57 ao
  lado de um 14/57) é outro contrato, não some no mais adiantado. Medido em 10/12/2026, o
  Itaú debita DUAS "PARCELA GIRO" com o mesmo n/57 todo mês: uma por volta do dia 14
  (~R$ 32 mil) e outra por volta do dia 21 (~R$ 34 mil), em compasso desde dez/2025 — mesmo
  início. Só nesse caso a ordem do débito dentro do mesmo n desempata: o 1º débito daquele
  número é o contrato 1, o 2º é o contrato 2 (`divida_posicao_unit.yml` tranca os dois
  casos). Limite: débito que escorrega para o mês seguinte (parcela do dia 30 paga no dia
  1º) muda o início calculado daquele débito. Contrato cuja última parcela está a mais de
  62 dias do extrato mais recente sai (parou de debitar: quitado ou renegociado).

  ## Sobreposição Tiny × extrato (conferida em 10/12/2026)

  As ~181 contas do Itaú no Tiny até 2030 (~R$ 3,1 mi, dois lotes, out e nov/2026) são os
  dois contratos de giro mais dois seguros:
  - ~R$ 32,0 mil todo dia 14 até jul/2030 e ~R$ 33,9 mil todo dia 21 até jul/2030 — valor e
    dia idênticos aos das duas "PARCELA GIRO" do extrato, e o fim bate com a 57ª parcela;
  - ~R$ 0,9 mil (dia 14) e ~R$ 1,0 mil (dia 21) — os "DEBITO SEGURO n/57" do extrato.
  É o mesmo contrato: a linha `extrato_giro` tem `sobrepoe_tiny = true` quando há conta em
  aberto num lote de parcelamento do Tiny com o mesmo valor da última parcela (centavo a
  centavo). As linhas do Tiny têm `false`; as da Pluggy, nulo (não conferido: hoje não há
  empréstimo ativo na Pluggy).

  ## `lido_em` e `referencia`

  `lido_em` = quando o dado foi lido (Pluggy: a leitura do item; extrato: a leitura da
  transação; Tiny: a última atualização de conta do lote). `referencia` = a data a que a
  posição se refere (Pluggy: dia da leitura; Tiny: emissão do lote; extrato: data da última
  parcela debitada).

  Uma linha por `divida_id`.
#}

{{ config(materialized = 'table') }}

with

-- ---------------------------------------------------------------- pluggy
emprestimos_lidos as (

    select
        m.*,
        max(m.lido_em) over (partition by m.item_id)                    as ultima_leitura
    from {{ source('operacao', 'pluggy_emprestimos') }} m

),

emprestimos as (

    select
        'pluggy|' || m.emprestimo_id                                    as divida_id,
        'pluggy'                                                        as origem,
        i.banco                                                         as credor,
        m.produto                                                       as descricao,
        m.saldo_devedor                                                 as saldo,
        nullif(m.payload ->> 'nextInstallmentAmount', '')::numeric      as parcela_valor,
        m.parcelas_total - m.parcelas_pagas                             as parcelas_restantes,
        null::date                                                      as proximo_vencimento,
        m.vencimento_final                                              as ultimo_vencimento,
        false                                                           as estimado,
        null::boolean                                                   as sobrepoe_tiny,
        m.lido_em,
        m.lido_em::date                                                 as referencia
    from emprestimos_lidos m
    join {{ source('operacao', 'itens_escolhidos') }} i on i.item_id = m.item_id
    where m.saldo_devedor > 0
      and m.produto <> 'CHEQUE_ESPECIAL'
      and m.lido_em >= m.ultima_leitura - interval '1 day'

),

cheque_especial as (

    select
        'pluggy|cheque|' || c.conta_id                                  as divida_id,
        'pluggy'                                                        as origem,
        i.banco                                                         as credor,
        'Cheque especial usado'                                         as descricao,
        c.cheque_especial_usado                                         as saldo,
        null::numeric                                                   as parcela_valor,
        null::integer                                                   as parcelas_restantes,
        null::date                                                      as proximo_vencimento,
        null::date                                                      as ultimo_vencimento,
        false                                                           as estimado,
        null::boolean                                                   as sobrepoe_tiny,
        c.lido_em,
        c.lido_em::date                                                 as referencia
    from {{ source('operacao', 'pluggy_contas') }} c
    join {{ source('operacao', 'itens_escolhidos') }} i on i.item_id = c.item_id
    join {{ source('operacao', 'contas_bancarias') }} cb on cb.conta_id = c.conta_id
    where c.tipo = 'BANK'
      and cb.vigente
      and c.cheque_especial_usado > 0

),

-- ---------------------------------------------------------------- tiny
-- as contas abertas de lote de parcelamento; o lote é o do `fato_contas_pagar`
parcelas_tiny as (

    select
        s.fornecedor_nome_normalizado,
        f.fornecedor_nome,
        f.categoria_codigo,
        f.categoria,
        f.data_emissao,
        f.data_vencimento,
        f.valor,
        f.saldo,
        s.updated_at
    from {{ ref('fato_contas_pagar') }} f
    join {{ ref('stg_contas_pagar') }} s on s.id = f.sk_conta
    where f.parcela_de_parcelamento
      and f.em_aberto

),

tiny as (

    select
        'tiny|' || fornecedor_nome_normalizado || '|' || categoria_codigo
            || '|' || data_emissao                                      as divida_id,
        'tiny_parcelamento'                                             as origem,
        min(fornecedor_nome)                                            as credor,
        min(categoria) || ' — parcelamento lançado em '
            || to_char(data_emissao, 'DD/MM/YYYY')                      as descricao,
        sum(saldo)                                                      as saldo,
        -- a parcela do lote quando todas têm o mesmo valor; senão a mais comum
        mode() within group (order by valor)                            as parcela_valor,
        count(*)::integer                                               as parcelas_restantes,
        min(data_vencimento)                                            as proximo_vencimento,
        max(data_vencimento)                                            as ultimo_vencimento,
        false                                                           as estimado,
        false                                                           as sobrepoe_tiny,
        max(updated_at)                                                 as lido_em,
        data_emissao                                                    as referencia
    from parcelas_tiny
    group by fornecedor_nome_normalizado, categoria_codigo, data_emissao

),

-- ---------------------------------------------------------------- extrato
parcelas_giro as (

    select
        m.banco,
        m.data,
        m.valor,
        m.transacao_id,
        t.lido_em,
        substring(m.descricao from '(?i)parcela giro\s+(\d+)/\d+')::integer   as n,
        substring(m.descricao from '(?i)parcela giro\s+\d+/(\d+)')::integer   as total
    from {{ ref('stg_movimentos_banco') }} m
    join {{ source('operacao', 'pluggy_transacoes') }} t on t.transacao_id = m.transacao_id
    where m.lado = 'pagar'
      and t.status = 'POSTED'
      and m.descricao ~* 'parcela giro\s+\d+/\d+'

),

-- o contrato = banco + N + mês de início (mês da parcela menos n − 1); a ordem do débito
-- só desempata contratos com o mesmo início (ver cabeçalho)
giro_com_inicio as (

    select
        *,
        (date_trunc('month', data) - (n - 1) * interval '1 month')::date     as inicio
    from parcelas_giro

),

giro_por_contrato as (

    select
        *,
        row_number() over (partition by banco, total, inicio, n
                           order by data, transacao_id)                       as contrato
    from giro_com_inicio

),

ultima_giro as (

    select distinct on (banco, total, inicio, contrato) *
    from giro_por_contrato
    order by banco, total, inicio, contrato, n desc, data desc

),

giro as (

    select
        'giro|' || g.banco || '|' || g.total || '|' || to_char(g.inicio, 'YYYY-MM')
            || '|' || g.contrato                                        as divida_id,
        'extrato_giro'                                                  as origem,
        g.banco                                                         as credor,
        'Capital de giro iniciado em ' || to_char(g.inicio, 'MM/YYYY')
            || ', contrato ' || g.contrato || ' — última parcela '
            || g.n || '/' || g.total || ' em ' || to_char(g.data, 'DD/MM/YYYY')
                                                                        as descricao,
        (g.total - g.n) * g.valor                                       as saldo,
        g.valor                                                         as parcela_valor,
        g.total - g.n                                                   as parcelas_restantes,
        (g.data + interval '1 month')::date                             as proximo_vencimento,
        (g.data + (g.total - g.n) * interval '1 month')::date           as ultimo_vencimento,
        true                                                            as estimado,
        exists (
            select 1 from parcelas_tiny p
            where abs(p.valor - g.valor) < 0.005
        )                                                               as sobrepoe_tiny,
        g.lido_em,
        g.data                                                          as referencia
    from ultima_giro g
    where g.total > g.n
      and g.data >= (select max(data) from {{ ref('stg_movimentos_banco') }}) - 62

)

select * from emprestimos
union all
select * from cheque_especial
union all
select * from tiny
union all
select * from giro
