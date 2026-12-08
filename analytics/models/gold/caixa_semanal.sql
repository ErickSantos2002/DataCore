{#
  `caixa_semanal` — o caixa projetado das próximas 13 semanas (a corrente e mais 12), uma
  linha por semana. É o que a skill `caixa-projetado` do Midas (agente CFO do HS.OS) lê.

  **Fluxo e saldo.** Desde 08/12/2026 o saldo dos bancos chega pelo Open Finance:
  `saldo_projetado` = `saldo_inicial` (de `caixa_saldo_inicial`) + `fluxo_acumulado`, e o
  pessimista com o `fluxo_acumulado_conservador`. Quando algum banco está parado há mais de
  3 dias, o saldo é NULO (`saldo_motivo` diz qual) e a skill volta a pedir o saldo.

  **Começa depois do saldo.** A data de referência é `caixa_saldo_inicial.inicio_projecao`
  — o dia do saldo (lido às 12h30, sem a tarde) ou o seguinte se lido depois das 18h;
  nunca antes de hoje.

  **Sem contar duas vezes.** Título com casamento forte na conciliação bancária (rodada de
  até 3 dias) já está no saldo: sai do a receber e do a pagar conhecidos, e aparece em
  `entrada_ja_recebida_no_banco` / `saida_ja_paga_no_banco` para conferência. O pago no
  banco continua descontando o ritmo de pagamento — senão o ritmo devolveria a saída.

  **Piso.** `piso_sugerido` (mediana da saída de 4 semanas do extrato) e
  `semana_abaixo_do_piso`: a primeira semana em que o saldo pessimista fica abaixo dele.
  Spec: docs/superpowers/specs/2026-12-08-caixa-com-saldo-real-design.md

  A conta inteira está no macro `caixa_projetado`, para o `caixa_semanal_backtest` rodar
  exatamente a mesma conta em datas passadas.

  ## Conhecido × estimado, sempre em colunas separadas

  | coluna | o que é |
  |---|---|
  | `entrada_a_vencer` | a receber em aberto que vence na semana, pelo valor de face — é o que "fecha com os títulos" |
  | `entrada_a_vencer_esperada` | o mesmo, pela pontualidade medida: quanto do que vence na semana w entra na semana k |
  | `entrada_vencida_esperada` | o vencido em aberto × a taxa de recuperação da faixa de atraso, por semana |
  | `entrada_estimada` | ritmo de recebimento × a parte dele que vem de título que ainda não existe |
  | `saida_parcelas` | parcelas de dívida e de imposto parcelado (`parcela_de_parcelamento`) |
  | `saida_a_pagar_em_aberto` | o resto do a pagar lançado e em aberto |
  | `saida_estimada` | ritmo de pagamento por chave do plano de contas, menos o já lançado da mesma chave |
  | `saida_importacao` | importação, só se estiver lançada — irregular demais para ritmo |

  A régua do a receber é a da skill `contas-receber`: situação `aberto`/`pendente`, sem
  excluídas na origem, valor = `saldo`. Vencimento em fim de semana ou feriado vai para o
  próximo dia útil (`dim_tempo.dia_util`).

  ## Por que o a pagar é quase todo estimado

  Medido em 2026-11-19: das contas a pagar que venceram em out/2026 (fora as parcelas), só
  0,6% do valor estava no banco 7 dias antes do vencimento. O Financeiro lança a conta
  depois de paga — de 11 a 60 dias depois, na maior parte. Uma projeção só com "a pagar em
  aberto" diria que sobra caixa: o pior erro possível aqui. Por isso:

  - o **ritmo de pagamento** é a média das 26 semanas que terminam **9 semanas antes** da
    data: as mais recentes ainda não estão lançadas (completude medida: 28% na semana
    anterior, 81% quatro semanas atrás, 99% sete semanas atrás);
  - por **chave** = grupo do Balancete, com a fatura do cartão (9.1) à parte, porque ela
    só existe no Tiny desde set/2026; sem parcelas (já conhecidas) e sem importação;
  - o lançado em aberto da mesma chave e semana é DESCONTADO do ritmo — senão contaria
    duas vezes;
  - conta a pagar vencida há até 7 dias e ainda em aberto sai na semana corrente: o erro
    seguro é o pessimista. A vencida há mais de 7 dias fica FORA (abaixo).

  ## Vencido em aberto há mais de 7 dias: fora da projeção, em coluna própria

  Medido em 2026-11-23: do a pagar liquidado entre abr e out/2026 (fora as parcelas), 97%
  do valor foi pago até o vencimento e só 0,5% mais de 30 dias depois. E as parcelas
  (débito automático) não recebem baixa nunca: nenhuma das lançadas para 2026 tem
  liquidação. Conta vencida há semanas e ainda aberta no Tiny é, quase sempre, conta PAGA
  SEM BAIXA — o dinheiro já saiu. Na semana 0 ela fazia o caixa parecer apertado todo dia
  (em 23/11, mais de 90% da `saida_conhecida` da semana 0 era vencido entre 2 e 40 dias),
  e alarme falso diário ensina a ignorar o alerta.

  - até 7 dias de atraso (`saida_vencida_recente`): continua na semana 0, dentro da
    `saida_conhecida` — pode ser atraso de verdade, ou de baixa;
  - mais de 7 dias (`saida_vencida_antiga`, `saida_vencida_antiga_parcelas`): fica fora de
    toda saída e de todo fluxo. É pendência de BAIXA, não de caixa. O
    `fluxo_acumulado_conservador_com_vencido` mostra o cenário em que nada disso foi pago;
  - o vencido não desconta mais o ritmo da semana 0 quando sai da projeção (antes,
    descontava o ritmo da mesma chave como se fosse pagar de novo).

  O corte de 7 dias é o parâmetro `carencia_vencido` do macro. O backtest não vê o problema
  (lá, a conta paga sem baixa já tem a liquidação na data em que foi paga); a mudança nele
  é só o pago de verdade com mais de 7 dias de atraso, que é residual.

  ## O ritmo é por DIA DO MÊS, não por semana

  A média semanal achataria o dia concentrado (folha, impostos, pró-labore: o grupo 5 paga
  91% do valor entre os dias 1 e 7). Os dois ritmos guardam a média de cada dia do mês na
  janela; a projeção soma os dias da semana, com o fim de semana movido para o dia útil
  seguinte.

  ## Vencido: quanto volta, e quando

  52 datas passadas (toda semana, de 13 a 64 semanas antes, no mesmo dia da semana): o que
  estava em aberto em cada uma, por posição (faixa de atraso se vencido — 1–7, 8–15,
  16–30, 31–90, 91–365, 366+ dias; até 30 é atraso, depois inadimplência, a régua da tela
  —, ou semana do vencimento se a vencer), e quanto dele entrou em cada uma das 13 semanas
  seguintes. A taxa vale para o a vencer também: título que vence não entra todo na semana
  do vencimento.

  ## Entrada estimada: só a parte nova

  O ritmo de recebimento das 26 semanas (por `liquidacao`) inclui o recebimento de títulos
  que já estão em aberto hoje. Para não contar duas vezes, ele entra multiplicado por
  `participacao_novos`: na calibração, a parte do recebido na semana k que veio de título
  emitido depois da data. Não é `max(ritmo, conhecido)`: essa forma só erra para cima.

  ## A régua do "como se hoje fosse" (o backtest)

  Ver o cabeçalho do macro: a receber visível desde a emissão (o `created_at` é da carga em
  lote de 05–06/09/2026); a pagar desde o `created_at`, exceto o lote de 29/09/2026.

  ## Confiança

  `pct_entrada_conhecida` / `pct_saida_conhecida`: quanto da semana é título lançado.
  `erro_tipico_entrada_pct` / `erro_tipico_saida_pct`: o erro absoluto médio daquela
  semana do horizonte no `caixa_semanal_backtest`, em % do realizado — é o número para
  dizer junto com a projeção. ⚠️ Semana a semana o erro é grande (o caixa é irregular); o
  acumulado de 13 semanas erra bem menos.

  ## `fluxo_acumulado_conservador`

  O backtest de 2026-11-19 errou para o lado otimista: entrada acima e saída abaixo do
  realizado na maior parte das origens (a recuperação do vencido piorou em set/2026, e o
  ritmo de pagamento olha 9 semanas para trás enquanto a despesa cresce). O conservador
  divide a entrada por (1 + viés da entrada) e a saída por (1 + viés da saída), com os
  vieses do acumulado de todas as origens do backtest — e SÓ na direção pessimista: viés
  que favoreceria o caixa é ignorado. Recalcula a cada build, conforme o realizado completa.
  ⚠️ É calibrado nas mesmas origens em que é medido: serve de piso para "vamos ter caixa?",
  não de previsão melhor.

  `fluxo_acumulado_conservador_com_vencido` = o conservador menos a `saida_vencida_antiga`
  (na semana 0, valor de face, sem viés: é título lançado). Os dois juntos separam o aperto
  real ("negativo no conservador") da pendência de baixa ("negativo só com o vencido").

  ⚠️ Depende de hoje (`current_date` do build). Não é fato histórico: o build do dia
  substitui o anterior, e `data_referencia` diz de quando é a projeção.
#}

{{ config(materialized = 'table') }}

with projecao as (

    {{ caixa_projetado('(select inicio_projecao from ' ~ ref('caixa_saldo_inicial') ~ ')', pela_conciliacao=true) }}

),

erro_tipico as (

    select
        semana,
        round(100 * avg(abs(erro_entrada)) filter (where entrada_realizada_completa)
              / nullif(avg(entrada_realizada) filter (where entrada_realizada_completa), 0), 0)
                                                                    as erro_tipico_entrada_pct,
        round(100 * avg(abs(erro_saida_sem_importacao)) filter (where saida_realizada_completa)
              / nullif(avg(saida_realizada_sem_importacao) filter (where saida_realizada_completa), 0), 0)
                                                                    as erro_tipico_saida_pct
    from {{ ref('caixa_semanal_backtest') }}
    group by 1

),

vies as (

    select
        sum(erro_entrada) filter (where entrada_realizada_completa)
          / nullif(sum(entrada_realizada) filter (where entrada_realizada_completa), 0)   as entrada,
        sum(erro_saida_sem_importacao) filter (where saida_realizada_completa)
          / nullif(sum(saida_realizada_sem_importacao) filter (where saida_realizada_completa), 0) as saida
    from {{ ref('caixa_semanal_backtest') }}

),

conservador as (

    select
        p.semana,
        p.entrada_total / (1 + greatest(coalesce(v.entrada, 0), 0))
          - (p.saida_total - p.saida_importacao) / (1 + least(coalesce(v.saida, 0), 0))
          - p.saida_importacao                                      as fluxo_liquido_conservador,
        p.saida_vencida_antiga                                      as vencido_fora_da_projecao,
        round(100 * v.entrada, 1)                                   as vies_backtest_entrada_pct,
        round(100 * v.saida, 1)                                     as vies_backtest_saida_pct
    from projecao p cross join vies v

),

montada as (

select
    p.*,
    case
        when p.pct_entrada_conhecida >= 70 and p.pct_saida_conhecida >= 70 then 'alta'
        when p.pct_entrada_conhecida >= 40                                 then 'media'
        else 'baixa'
    end                                                             as confianca,
    case
        when p.pct_entrada_conhecida >= 70 then 'entradas: títulos em aberto (pontualidade medida)'
        else 'entradas: principalmente ritmo de recebimento'
    end || '; ' ||
    case
        when p.pct_saida_conhecida >= 70 then 'saídas: contas lançadas'
        else 'saídas: principalmente ritmo de pagamento (o a pagar é lançado depois de pago)'
    end                                                             as metodo,
    e.erro_tipico_entrada_pct,
    e.erro_tipico_saida_pct,
    c.fluxo_liquido_conservador,
    sum(c.fluxo_liquido_conservador) over (order by p.semana)      as fluxo_acumulado_conservador,
    sum(c.fluxo_liquido_conservador - c.vencido_fora_da_projecao) over (order by p.semana)
                                                                    as fluxo_acumulado_conservador_com_vencido,
    c.vies_backtest_entrada_pct,
    c.vies_backtest_saida_pct
from projecao p
left join erro_tipico e on e.semana = p.semana
left join conservador c on c.semana = p.semana

)

select
    m.*,
    si.saldo_inicial,
    si.saldo_lido_em,
    si.saldo_motivo,
    si.saldo_inicial + m.fluxo_acumulado                            as saldo_projetado,
    si.saldo_inicial + m.fluxo_acumulado_conservador                as saldo_projetado_conservador,
    si.piso_sugerido,
    min(m.semana) filter (
        where si.saldo_inicial + m.fluxo_acumulado_conservador < si.piso_sugerido
    ) over ()                                                       as semana_abaixo_do_piso
from montada m
cross join {{ ref('caixa_saldo_inicial') }} si
