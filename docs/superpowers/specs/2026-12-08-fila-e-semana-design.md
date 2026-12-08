# Cobrança do dia e semana pelo banco (frente 5 do Open Finance)

Criado em 08/12/2026. Consumidor: o **Midas** (CFO do HS.OS) — no resumo de segunda às
08h (já planejado no HS.OS) e quando perguntarem "quem eu cobro hoje?". Tela fica para o
plano de sistema/frontend no fim da série.

## Por quê

- O ciclo de cobrança da Inadimplência quase não é usado (08/12: 152 de 153 ciclos
  abertos "sem contato"; último contato 04/12). Falta uma **fila pronta**: quem cobrar
  hoje, por quê, e como falar com ele.
- O resumo de segunda do Midas já terá agenda da semana, vencidos novos e faturamento;
  falta **o que o banco viu na semana**: entrou, saiu, por natureza, saldo, e o que
  ficou para trás (pago sem conta no Tiny, recebido sem baixa, alertas novos).

## Abordagens (aprovada pelo Erick: A)

- **A (escolhida).** Fila na **API da Inadimplência** (mesma régua da tela — inclusive
  "pago no banco quita"); semana numa **tabela gold**, com a classificação por movimento
  extraída do `caixa_mensal_realizado` para um modelo silver que o mês e a semana somam.
- B. Fila também no dbt: segunda régua de cobrança — o desenho do Midas proíbe (o
  vencido inflado em 16% em set/2026 veio de régua refeita fora da API).
- C. Semana recalculando a classificação: duas cópias da mesma regra.

## Parte 1 — `GET /inadimplencia/fila-do-dia`

Papel financeiro (como as outras rotas de leitura; o agente lê com o token da pessoa).
Até **15 empresas**, cada uma uma vez, com o motivo de maior prioridade:

1. `promessa_hoje` — ciclo aberto com status `promessa` e `promessa_data` = hoje;
   `promessa_quebrada` — status `quebrada`.
2. `virou_inadimplente` — algum título passou de 30 dias de atraso desde o último dia
   útil (atraso ≤ 30 no último dia útil e > 30 hoje). Dia útil = seg–sex (feriado não
   conta — decisão minha; custo: na terça pós-feriado de segunda o "virou" de segunda
   aparece igual, porque a janela vai do último dia útil).
3. `sem_contato` — valor inadimplente > 0 e sem contato há mais de 7 dias (ou nunca),
   pelos maiores valores.

Dentro do motivo, maior `valor_inadimplente` (no 1 e no 2: valor vencido) primeiro.
Campos: empresa, nome, documento (como a lista), motivo, explicação (frase pronta),
valor_vencido, valor_inadimplente, titulos, maior_atraso, status, promessa_data,
ultimo_contato, fone e e-mail (do título em aberto mais recente). Mais `total_candidatos`
(quantas empresas cairiam na fila sem o limite).

## Parte 2 — `gold.semana_pelo_banco`

- `silver.stg_movimentos_classificados`: uma linha por (movimento, linha do DRE) com
  data, mes, semana (segunda), lado, linha_dre, natureza_dre, origem, valor — o que hoje é
  o CTE `tudo` do `caixa_mensal_realizado`. O mensal passa a somar dele **sem mudar a
  saída** (conferir linha a linha no dev).
- `semana_pelo_banco`: uma linha por semana (segunda a domingo), 12 semanas fechadas +
  a corrente (`semana_completa`). Colunas como os baldes do `caixa_x_competencia_mensal`
  (entradas de clientes, saídas operacionais, impostos, tarifas, importação, dívida,
  dividendos, aplicação líquida, sem classificação…), `variacao_extrato`, e:
  - `saldo_fim` — soma do `disponivel` da foto do último dia da semana (todas as contas
    BANK dos itens escolhidos); **nulo antes de 07/12/2026** (não há foto) e se faltar
    foto de algum banco. Sem reconstruir saldo para trás (decisão minha: o extrato não
    tem a aplicação automática, a conta não fecharia).
  - `pago_sem_tiny` / `pago_sem_tiny_valor` — saídas da semana sem casamento forte
    (as do `banco_sem_tiny`).
  - `recebido_sem_baixa` / `recebido_sem_baixa_valor` — entradas da semana casadas forte
    com título a receber ainda aberto no Tiny.
  - `alertas_novos` / `alertas_altos` — alertas do `saidas_fora_do_padrao` com data na
    semana.

## Não objetivos

Tela, envio do resumo (é do HS.OS), escrita no ciclo de cobrança.

## Decisões do Claude (revisão de 08/12)

1. **`semana_completa`**: a semana acabou (domingo, fuso SP) e todo banco escolhido
   atualizou na Pluggy no domingo ou depois. A sincronização de domingo 12h30 cobre o
   fim de semana útil; o dbt das 05h UTC de segunda já a vê — o resumo das 08h tem a
   semana passada completa. Exigir sync depois de domingo 23h59 adiaria tudo uma semana.
2. **Status que tiram da fila**: `sem_contato` só vale para empresa sem ciclo ou com
   status `sem_contato`, `em_contato`, `respondeu` ou `quebrada`; `virou_inadimplente`
   não vale para `juridico`, `perda`, `contestado` (em `negociacao` ou `promessa`, título
   novo que vira inadimplente entra). Promessa com data vencida nos últimos 7 dias conta
   como quebrada mesmo com status ainda `promessa` (o job que muda o status pode não ter
   rodado). (Revisão final.)
3. **`promessa_quebrada`** só com `promessa_data` nos últimos 7 dias; quebrada mais velha
   cai no motivo `sem_contato` (já sem contato há mais de 7 dias, em geral).
4. **Alertas da semana**: só os alertas de movimento (com `transacao_id`), pela data do
   movimento. Alertas de mês ficam na tabela de alertas. "Novo" = sobre movimento da
   semana (não há data de primeira aparição).
5. **Recebido sem baixa** usa a última rodada (como o `banco_sem_tiny`) e o Tiny de hoje:
   a coluna é `recebido_ainda_sem_baixa` — semana velha encolhe conforme o Tiny baixa, e
   é isso que se quer ver ("ainda falta baixar").
6. **`saldo_fim`**: semana fechada = foto do domingo; semana corrente = foto mais recente.
   Nulo se faltar foto de algum banco escolhido. Foto regravada com item em erro não é
   detectável por dia (risco aceito; o `semana_completa` cobre o caso do banco parado).
