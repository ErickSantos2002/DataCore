# Aba Caixa, Parte 2 — o mês está fechando como o Tiny diz?

Onda 2 do plano do Open Finance (`2026-12-08-plano-sistema-open-finance.md`), segunda
parte. A Parte 1 (`2026-12-09-aba-caixa-parte-1-design.md`, no ar 09/12) respondeu "vai
faltar dinheiro?" e "tem saída estranha?". Esta responde a terceira pergunta e fecha a
onda 2.

**Decisões:** o Erick delegou o desenho ("pode seguir com todo recomendado") em
09/12/2026. Tudo abaixo é escolha do Claude a partir do plano da série, marcado como tal;
o Erick revisa no fim.

## Por quê

O Tiny diz quanto a empresa faturou, gastou e lucrou por competência; o banco diz quanto
entrou e saiu de verdade. Em novembro o banco mostra R$ 261 mil de resultado e o papel R$
776 mil. Hoje essa comparação só existe no gold (para o Midas) — o Erick e o Nicholson
não conseguem ver sem SQL. A diferença é onde mora o dinheiro a receber, a dívida, a
importação e o que ainda não foi lançado no Tiny.

## Quem vê

Só diretoria (`DIRETORIA_IDS` 1, 3, 4) — a página Gerenciamento Financeiro inteira já é
só deles. Rotas novas liberadas ao token de agente com `DIRETORIA_IDS`, como as da Parte 1.

## O que entra

1. **Bloco "Semana pelo banco"** na aba Caixa, abaixo dos alertas
   (`gold.semana_pelo_banco`, 13 semanas).
   - Última semana **completa** contra a média das 4 completas anteriores: entradas de
     clientes, saídas operacionais, impostos, dívida, importação, dividendos, variação do
     extrato. Cada linha com a semana, a média e a diferença em %.
   - Ao lado: "pago sem conta no Tiny" (qtd e valor), "recebido sem baixa" (qtd e valor),
     alertas novos/altos da semana.
   - A semana corrente (incompleta) aparece só numa linha "até agora" sem comparação.
   - *Decisão do Claude:* tabela, não gráfico — são 7 números contra uma média.
2. **Bloco "Mês pelo banco × Tiny"** na aba Caixa (`gold.caixa_x_competencia_mensal`).
   - Uma linha por mês (13 meses, mais recente em cima): entradas de clientes × receita no
     papel; saídas operacionais × despesa no papel; impostos × impostos no papel;
     resultado pelo banco × resultado no papel sem CMV; diferença do resultado.
   - Marcas: "mês incompleto" (`mes_completo = false`), "papel provisório"
     (`papel_provisorio`), e a qualidade da classificação (`pct_saida_classificada_pelo_tiny`
     / `pct_saida_por_palpite` / `pct_saida_sem_classificacao`) num texto curto por mês.
   - Gráfico de barras dos últimos 12 meses completos: resultado pelo banco × resultado no
     papel (sem CMV), no padrão de `AbaBalancete`.
   - Frase fixa explicando por que diferem (a receber, dívida, importação, o que ainda não
     está no Tiny) — *texto do Claude*.
3. **Balancete "pelo banco"** — a aba Balancete ganha um seletor "Competência / Pelo banco".
   "Pelo banco" mostra o ano de `gold.caixa_mensal_realizado` agrupado por lado
   (entrada/saída) × `linha_dre` × mês, no mesmo formato de tabela de 12 meses + total;
   mês incompleto marcado no cabeçalho. Competência continua sendo o padrão.
4. **Link "ver no extrato"** em cada alerta de saída (adiado da Parte 1): abre a aba Bancos
   com o extrato filtrado pela data do alerta e a contraparte na busca.

## API

- `GET /financeiro/caixa/semana` → `{ semanas: [linhas de semana_pelo_banco, mais nova
  primeiro], dbt_em }`.
- `GET /financeiro/caixa/mes` → `{ meses: [linhas de caixa_x_competencia_mensal, mais
  novo primeiro], dbt_em }`.
- `GET /financeiro/caixa/realizado?ano=AAAA` → `{ linhas: [{ mes, lado, linha_dre, valor,
  movimentos, mes_completo }] agregadas por (mes, lado, linha_dre), dbt_em }`.
- Mesmo padrão da Parte 1: `app/core/caixa.py`, router `financeiro_caixa.py`, sem gold →
  listas vazias, nunca 500. Recado ao HS.OS em `docs/para-o-hsos/`.

## Fora

- Mexer em qualquer conta do dbt (a classificação, o resultado, o papel).
- Editar, marcar ou anotar qualquer coisa.
- Comparação semana × semana do ano anterior.

## Sucesso

O Erick abre a aba Caixa e entende, sem SQL, por que o banco de novembro mostra R$ 261
mil e o papel R$ 776 mil; abre o Balancete e vê o ano pelo banco; clica num alerta e cai
no extrato daquele dia.
