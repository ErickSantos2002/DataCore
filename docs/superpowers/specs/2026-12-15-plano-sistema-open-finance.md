# Plano 2: o Open Finance no sistema e no frontend (revisão de 15/12)

Criado em 15/12/2026. É a proposta para o Erick decidir, não uma spec aprovada.

O primeiro plano (`2026-12-08-plano-sistema-open-finance.md`) organizou as ondas 1
(filas do Financeiro), 2 (aba Caixa) e 3 (robustez). As três estão no ar desde 10/12.
Depois vieram a entrega 5 com a aba "Custos e dívida" (10/12), o possível pagamento em
cor (10/12), a lista "A receber em aberto", a baixa automática no Tiny e a página
`/conciliacao` (as três em 15/12). Este plano parte do que existe hoje. Ele aponta onde o
sistema mostra pouco, mostra duas vezes ou mostra números que discordam, e propõe as
próximas entregas.

**Regra de acesso, que vale para tudo abaixo.** O papel `financeiro` é operacional
(fatura, cobra e dá baixa) e vê só o que usa no trabalho, com o corte feito na API.
Gestão financeira (saldo, extrato, dívida, investimento, sócio, DRE, caixa) é só da
diretoria (`DIRETORIA_IDS` = 1, 3, 4; na prática o Erick e o Nicholson).

## 1. Inventário

Siglas de acesso: DIR = `DIRETORIA_IDS`; FIN = `PAPEIS_FINANCEIRO`; "+ag" = a rota
também está em `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` (o Midas lê).

| Frente / onda | Gold (ou tabela) | Rota | Tela (quem vê) |
|---|---|---|---|
| E1 Base bancária | `operacao.pluggy_*`, `silver.stg_movimentos_banco`, view `operacao.contas_bancarias` | `/financeiro/bancos`, `/saldo-diario`, `/extrato` (DIR+ag) | aba Bancos (DIR); `/open-finance` (admin) |
| E2 Conciliação | `operacao.conciliacao_casamentos`, `conciliacao_rodadas` | `/financeiro/conciliacao/resumo` e `/pendencias` (FIN com corte, +ag), `/socio` (DIR+ag) | página `/conciliacao` (FIN e DIR, com corte) |
| E3 Cobrança pela conciliação | regra no `SQL_BASE` (`app/core/inadimplencia.py`), sem gold | `/inadimplencia/pagos-no-banco` (FIN+ag) | Inadimplência › Cobrança › "Pagos no banco" (FIN) |
| F1 Caixa com saldo real | `caixa_saldo_inicial`, `caixa_semanal`, `caixa_semanal_backtest` | `/financeiro/caixa/projecao` (DIR+ag) | aba Caixa, topo (DIR). Backtest sem tela |
| F2 Banco sem Tiny | `banco_sem_tiny`, `banco_sem_tiny_mensal` | `/contas_pagar/lancar-no-tiny` (FIN+ag), só o lado pagar com filtro | Contas a Pagar › "Lançar no Tiny" (FIN). Mensal e lado receber sem tela |
| F3 Mês pelo banco | `caixa_mensal_realizado`, `caixa_x_competencia_mensal`, `silver.stg_movimentos_classificados` | `/financeiro/caixa/mes`, `/realizado` (DIR+ag) | aba Caixa › "Mês pelo banco × Tiny"; Balancete › "Pelo banco" (DIR) |
| F4 Saídas fora do padrão | `saidas_fora_do_padrao` | `/financeiro/caixa/alertas` (DIR+ag) | aba Caixa › alertas, com "Ver no extrato" (DIR) |
| F5 Fila e semana | `semana_pelo_banco`; fila calculada na API | `/financeiro/caixa/semana` (DIR+ag); `/inadimplencia/fila-do-dia` (FIN+ag) | aba Caixa › "Semana pelo banco" (DIR); Cobrança › "Cobrar hoje" (FIN) |
| Onda 1.3 Baixar no Tiny | fila `operacao.pedidos_atualizacao` (tipo `baixas_receber`) | `POST/GET /inadimplencia/puxar-baixas` (FIN, fora do agente) | botão "Puxar baixas do Tiny" em "Pagos no banco" (FIN) |
| E5 Custos, cartão, dívida, investimentos | `custo_bancario_mensal`, `cartao_posicao`, `cartao_gastos_mensal`, `divida_posicao`, `investimentos_posicao`, `investimentos_diario` | `/financeiro/custos/{bancario,cartoes,divida,investimentos}` (DIR+ag) | aba "Custos e dívida" (DIR) |
| 15/12 Baixa automática | `operacao.baixas_tiny`; fila tipo `baixar_receber` | `/financeiro/conciliacao/baixar-no-tiny[/pedido]` (DIR, fora do agente) | bloco "Baixar no Tiny" na `/conciliacao` (só DIR) |
| Antes da série | `dre_mensal`, `margem_por_linha_mensal`, `fato_contas_pagar`/`_receber` | nenhuma | nenhuma (só o Midas). O Balancete faz a própria conta (ver 2.2) |

O que o inventário mostra: **toda rota da série tem tela**. As lacunas estão no outro
sentido, com dado no gold que não chega a tela nenhuma, e em regras que existem em mais
de um lugar.

## 2. Lacunas

### 2.1 Dado no gold que ninguém vê na tela

| Dado | Por que importa | Onde poderia aparecer |
|---|---|---|
| `gold.banco_sem_tiny_mensal` (`pct_sem_tiny`, `mediana_dias_ate_lancar`) | É a **medida de sucesso** da onda 1.2 (Lançar no Tiny) e da frente 2 (R$ 1,39 mi sem conta em 90 dias, medido em 08/12). Hoje só o Midas acompanha | aba Caixa (DIR) |
| `gold.caixa_semanal_backtest` | Diz quanto confiar na projeção: viés de +5,5% na entrada e −8,3% na saída em 13 semanas, medido em 19/11. A aba Caixa mostra a projeção sem esse viés | aba Caixa, ao lado do gráfico (DIR) |
| `conciliacao_rodadas.qualidade` **ao longo do tempo** | A `/conciliacao` mostra só a última rodada. A spec de 15/12 diz que a baixa sem botão "pode vir depois, quando o registro mostrar semanas sem erro", e hoje nenhuma tela mostra esse registro | `/conciliacao`, bloco da diretoria |
| `operacao.baixas_tiny` (histórico) | A tela mostra só o último pedido. Os títulos `divergente`/`erro` precisam de alguém no Tiny, e o Financeiro, que trabalha no Tiny, não vê o bloco | `/conciliacao` (FIN e DIR) |
| `gold.banco_sem_tiny` **lado receber** | Entrada de cliente sem conta a receber no Tiny. A diretoria vê só a lista crua "Entrada sem título", sem a natureza nem o palpite que o gold já calcula | `/conciliacao` (DIR) |
| `gold.dre_mensal`, `gold.margem_por_linha_mensal` | É o DRE que o Midas usa. Na tela só aparece como "papel" dentro do "Mês pelo banco × Tiny" | ver entrega 4 e entrega 9 |

### 2.2 A mesma pergunta respondida por duas fontes

1. **Balancete (competência) × `gold.dre_mensal`.** `montarBalancete`
   (`frontend/src/pages/financeiro/financeiro.ts`) soma as contas a pagar brutas no
   navegador e reimplementa em TypeScript a regra de lote de parcelamento (o
   `mes_dre`). As exceções dos seeds `categoria_dre` e `excecoes_contas_pagar` ficam de
   fora: DCTFWeb no mês da apuração, fatura de cartão paga por boleto, "Salários 60k"
   desconsiderada. Já a coluna "papel" do bloco "Mês pelo banco × Tiny", na mesma página,
   vem do `dre_mensal`. O resultado é que o Gerenciamento mostra dois "papel" diferentes
   para o mesmo mês. A dívida tem o mesmo problema: o "lançado no ano para vencer depois"
   do Balancete (TS) e a `divida_posicao.tiny_parcelamento` (SQL) seguem a mesma regra
   escrita duas vezes.
2. **"Pago no banco sem conta no Tiny": três réguas.**
   - Conciliação › "Saída sem título" (DIR): SQL próprio em
     `backend/app/api/endpoints/financeiro_conciliacao.py` (`_movimento_sem_titulo`). Pega
     o movimento `externo` **sem nenhum** casamento, de todas as naturezas, sem corte de
     data.
   - Contas a Pagar › "Lançar no Tiny" (FIN): `gold.banco_sem_tiny` (sem casamento
     **forte**; o provável vira "talvez já lançado"), a partir de 01/10/2026, sem dívida,
     tarifa e IOF.
   - `semana_pelo_banco.pago_sem_tiny` (aba Caixa, DIR): lê o `banco_sem_tiny`.

   A diretoria vê um número na Conciliação e outro na aba Caixa, e nenhuma das duas
   telas explica a diferença.
3. **"Recebido no banco, aberto no Tiny": quatro recortes.** São "Pagos no banco" na
   Inadimplência (forte, títulos), "Recebido, aberto no Tiny" na Conciliação (forte e
   provável, aberto ou parcial), a prévia "Baixar no Tiny" (forte, só `aberto`, com conta
   mapeada) e `semana_pelo_banco.recebido_ainda_sem_baixa` (movimentos). A diferença entre
   o gold e a lista é intencional e está documentada (spec 1.3). Entre as três telas, não:
   ninguém vê por que um título forte está em "Pagos no banco" e não entrou na baixa
   automática (por ser parcial, pela conta não configurada ou por ter chegado depois do
   pedido).
4. **Nota citada no histórico: duas regex.** A "Nota sem título" da conciliação usa
   `'(NF|RPS) nº (\d+)'` (`financeiro_conciliacao.py:152`). O `nota_do_historico` da
   Inadimplência (`app/core/inadimplencia.py:686`) também reconhece "Referente NF452".
   Uma nota citada sem "nº" aparece como "sem título" na Conciliação e é achada na
   Inadimplência.

### 2.3 Rotas sem tela

Nenhuma rota de leitura da série. As de escrita (`puxar-baixas` e `baixar-no-tiny`) têm
tela. `/agente/capacidades` é do Midas e não precisa de tela.

### 2.4 Telas pesadas ou redundantes

- **O Gerenciamento espera tudo antes de abrir qualquer aba.**
  `GerenciamentoFinanceiro.tsx` só mostra a página depois que `useFaturamento()` e
  `useContasPagar()` terminam, e o segundo traz todas as contas a pagar pelo contexto.
  Bancos, Caixa e "Custos e dívida" têm rota própria e não precisam de nenhum dos dois.
  A aba ativa fica em `useState`, fora da URL: não dá para mandar o link de uma aba (o
  Midas ou uma mensagem não conseguem apontar "abra a aba Caixa"), e o "Ver no extrato"
  depende de estado interno.
- **Três lugares para o mesmo trabalho de baixa.** São "Pagos no banco" (Inadimplência,
  com o botão "Puxar baixas"), "Recebido, aberto no Tiny" e o bloco "Baixar no Tiny"
  (Conciliação). Com a baixa automática no ar e o Financeiro já dentro da
  `/conciliacao`, a lista da Inadimplência passou a ser o resto do que a automática não
  baixou. Ela continua lá por decisão do Erick (09/12 e 15/12), mas a tela não diz isso.
- **Arquivos fora do lugar.** `AbaConciliacao.tsx` (646 linhas) e `BaixarNoTiny.tsx`
  ficaram em `pages/financeiro/`, embora a Conciliação já seja página própria. O filtro
  de banco é uma lista fixa (`AbaConciliacao.tsx:42`).
- **Duas telas de estado das conexões.** `/open-finance` (admin) e o cabeçalho da aba
  Bancos mostram o estado das conexões. A redundância é aceitável, porque a primeira
  existe para conectar e a segunda para ler. Não mexer.

## 3. Proposta: entregas pequenas e independentes

Cada entrega segue o ciclo de sempre (brainstorming curto → spec → plano → merge na main,
push, deploy). Toda rota nova de leitura para a diretoria entra no mapa do agente com
`DIRETORIA_IDS`, e o recado ao HS.OS fica acumulado para o fim, como o Erick pediu em
15/12.

### Ordem recomendada e porquê

A ordem segue três critérios. Primeiro vem o que afeta todo acesso (velocidade e links).
Depois, o que mexe com dinheiro real no Tiny (erros da baixa automática). Por último, o
que tira a discordância entre números da mesma página. Telas novas de "ver mais"
(backtest, margem) ficam para o fim.

### Entrega 1 — Gerenciamento abre por aba, com a aba na URL

- **Muda:** `GerenciamentoFinanceiro.tsx` carrega faturamento e contas a pagar só nas
  abas que usam esses dados (Visão Geral, Balancete, Centro de Custo e Meta; a lista
  exata fica **a confirmar** no código). Bancos, Caixa, "Custos e dívida" e Notas de
  Entrada abrem na hora. A aba passa a viver em `?aba=caixa`, e o "Ver no extrato" vira
  um link de verdade (`?aba=bancos&busca=…&de=…`).
- **Para quem:** diretoria. **Tamanho:** P. **Risco:** baixo (os testes das abas cobrem
  a renderização; o risco é uma aba que dependia do carregamento da mãe sem declarar).
- **Dependências:** nenhuma.

### Entrega 2 — Histórico da baixa automática e o que ficou para trás

- **Muda:** rota `GET /financeiro/conciliacao/baixas?de=&ate=&resultado=` sobre
  `operacao.baixas_tiny`, com FIN e corte. O Financeiro vê cliente, número, valor, data,
  conta do Tiny, resultado e o detalhe do `divergente`/`erro`. A diretoria vê também o
  critério e quem pediu. Na `/conciliacao`, um bloco "Baixados pelo DataCore", com os
  não baixados em cima, porque precisam de ação manual no Tiny.
- **Para quem:** Financeiro e diretoria. **Tamanho:** P. **Risco:** baixo (só leitura,
  tabela pequena).
- **Dependências:** nenhuma. A spec de 15/12 já previa: "se o Financeiro pedir… é
  leitura simples de `operacao.baixas_tiny`".

### Entrega 3 — Atraso de lançamento na aba Caixa

- **Muda:** rota `GET /financeiro/caixa/lancamento` (DIR+ag) sobre
  `gold.banco_sem_tiny_mensal`. Na aba Caixa entra um bloco "Lançamento no Tiny" com, por
  mês e natureza, o valor sem conta, o `pct_sem_tiny` e a `mediana_dias_ate_lancar`, e um
  gráfico de 6 meses do `pct_sem_tiny`. A tela mostra o mesmo corte da lista do Financeiro
  (naturezas e data ≥ 01/10), para o número bater com "Lançar no Tiny".
- **Para quem:** diretoria. **Tamanho:** P. **Risco:** baixo.
- **Dependências:** nenhuma. Com isso a medida de sucesso da onda 1.2 ganha tela.

### Entrega 4 — Balancete de competência lido do gold

- **Muda:** rota `GET /financeiro/balancete?ano=` (DIR+ag) lendo `fato_contas_pagar`
  (`mes_dre`, categoria, exceções do seed) e as vendas e serviços do gold. O formato atual
  continua, com grupos do plano de contas por mês. `montarBalancete` deixa de reimplementar
  a regra de lote. O "lançado para vencer depois" passa a vir do mesmo lugar que a
  `divida_posicao.tiny_parcelamento`.
- **Para quem:** diretoria. **Tamanho:** M. **Risco:** médio, porque o número do
  Balancete muda nos meses com exceção do seed. Antes de trocar: tabela mês a mês, tela
  atual × rota nova, com cada diferença explicada por uma exceção. O dbt roda 3× ao dia,
  então o Balancete passa a ter defasagem de até um build (hoje lê o Tiny carregado).
- **Dependências:** a entrega 1 ajuda (o Balancete deixa de precisar do contexto de
  contas a pagar). **A confirmar com o Erick:** se o Balancete continua por grupo do
  plano de contas ou passa a ser por linha do DRE, como o `dre_mensal`.

### Entrega 5 — Uma régua para "sem conta no Tiny"

- **Muda:** na `/conciliacao`, "Saída sem título" e "Entrada sem título" (DIR) passam a
  ler `gold.banco_sem_tiny` pelo `transacao_id`, com as colunas natureza, categoria
  sugerida e peso, prioridade e conta provável. O cabeçalho diz quantas delas estão na
  lista do Financeiro ("N na lista Lançar no Tiny"). O SQL `_movimento_sem_titulo` sai.
- **Para quem:** diretoria. **Tamanho:** M. **Risco:** médio. Os universos diferem: o
  gold tira só o casamento forte e olha 180 dias, e a lista atual tira qualquer
  casamento, sem janela. É preciso escolher a régua e escrever a diferença na tela. A
  proposta é a do gold, com o provável marcado.
- **Dependências:** nenhuma técnica. O número da Conciliação passa a bater com o
  `semana_pelo_banco.pago_sem_tiny` e com a entrega 3.

### Entrega 6 — "Pagos no banco" diz por que não foi baixado

- **Muda:** `/inadimplencia/pagos-no-banco` ganha o campo `fora_da_baixa_automatica`
  (`parcial`, `conta_nao_configurada`, `aguardando_pedido`, `provavel`), calculado pela
  mesma função de elegibilidade da baixa (`app/core/`). A lista mostra o motivo numa
  etiqueta. É dado operacional, sem campo de gestão.
- **Para quem:** Financeiro. **Tamanho:** P. **Risco:** baixo.
- **Dependências:** reaproveita a função de elegíveis da baixa automática.

### Entrega 7 — Confiabilidade da conciliação e da baixa (diretoria)

- **Muda:** rota `GET /financeiro/conciliacao/qualidade?semanas=12` (DIR+ag) com
  `conciliacao_rodadas.qualidade` por rodada e o resultado das baixas por semana
  (`baixas_tiny`). Na `/conciliacao`, o card "Qualidade do casamento" ganha a série.
- **Para quem:** diretoria. **Tamanho:** P. **Risco:** baixo.
- **Dependências:** nenhuma. É o dado que destrava, um dia, a "baixa sem botão" (que este
  plano não propõe; ver seção 4).

### Entrega 8 — Viés da projeção na aba Caixa

- **Muda:** a `/financeiro/caixa/projecao` passa a devolver o viés médio do
  `caixa_semanal_backtest` (entrada e saída, 13 semanas). A tela diz, embaixo do gráfico,
  algo como "nos últimos meses a projeção errou X% na entrada", em uma linha.
- **Para quem:** diretoria. **Tamanho:** P. **Risco:** baixo. A conta do viés agregado
  fica **a confirmar** no modelo (média simples ou ponderada; existe o teste
  `caixa_backtest_dentro_da_tolerancia`).
- **Dependências:** nenhuma.

### Entrega 9 — Resultado por linha de negócio (DRE e margem)

- **Muda:** aba nova "Resultado" ou bloco no Balancete com `gold.dre_mensal` (receita,
  CMV, lucro bruto, resultado antes e depois da dívida) e `margem_por_linha_mensal`. São
  rotas finas sobre o gold (DIR+ag).
- **Para quem:** diretoria. **Tamanho:** G. **Risco:** médio (tela nova com conceitos que
  a diretoria ainda não viu fora do Midas).
- **Dependências:** entrega 4 (para não haver três "papel" diferentes). Só fazer se o
  Erick quiser ver isso fora do Midas (**a confirmar**).

### Entrega 10 — Uso da fila de cobrança

- **Muda:** um indicador na Inadimplência › Indicadores com contatos registrados por
  semana e ciclos "sem contato". Era a medida de sucesso da onda 1.1, que nunca ganhou
  tela.
- **Para quem:** Financeiro e diretoria. **Tamanho:** P. **Risco:** baixo.
- **Dependências:** tabela de eventos do ciclo de cobrança (nome **a confirmar** em
  `app/services/cobranca.py`).

### Entrega 11 — Limpeza da Conciliação

- **Muda:** `AbaConciliacao.tsx`, `BaixarNoTiny.tsx` e os testes vão para
  `pages/conciliacao/`. A lista de bancos do filtro passa a vir do `resumo` (bancos
  escolhidos). A regex da "Nota sem título" passa a usar a mesma regra do
  `nota_do_historico` (2.2, item 4).
- **Para quem:** Financeiro e diretoria. **Tamanho:** P. **Risco:** baixo, mas a regex
  muda a contagem de "Nota sem título" e o número deve cair. Conferir antes e depois.
- **Dependências:** nenhuma.

### Fora da ordem: depende do Erick

- **Aviso "N empresas com possível pagamento, no fim"** no topo da lista da Cobrança. O
  Erick disse "vamos ajustar depois" (10/12). Fazer só quando ele retomar.
- **Entradas sem conta para o Financeiro.** É o `banco_sem_tiny` lado receber, natureza
  `cliente`, numa lista "Recebido sem conta no Tiny" na Contas a Receber. Só faz sentido
  se o processo do Financeiro for criar a conta a receber a partir do banco (**a
  confirmar**).

## 4. O que NÃO fazer

- **Não abrir o Gerenciamento, o saldo, o extrato, a dívida ou o sócio ao papel
  `financeiro`.** Toda tela que ele vê corta na API (regra de 08/12, aplicada na
  `/conciliacao` em 15/12).
- **Não calcular no navegador o que o gold já calcula.** Tela nova é rota fina sobre o
  gold (padrão `app/core/gold.py`: tabela ausente → vazio, `dbt_em` em toda resposta). O
  Balancete (entrega 4) é o caso a desfazer, não o modelo a seguir.
- **Não somar a dívida entre origens** (`divida_posicao`). O mesmo contrato aparece no
  Tiny e no extrato. Total de dívida só depois de a sobreposição ser resolvida na origem.
- **Não juntar "Pagos no banco" com `recebido_ainda_sem_baixa`.** Uma conta títulos, o
  outro conta movimentos, e em lote ou parcial nunca batem (spec 1.3).
- **Não ligar a baixa sem botão, a baixa do a pagar ou a baixa do provável.** São
  decisões do Erick em 15/12. A entrega 7 dá o dado para rediscutir, mas não decide.
- **Não criar estado manual** ("já dei baixa", "alerta visto"). A verdade vem do Tiny e
  do banco (abordagem C descartada na 1.3 e na frente 4).
- **Não reescrever a regra do disponível em SQL.** Ela mora em `app.core.bancos` e o
  dbt só lê (frente 1, abordagem B).
- **Não mover "Pagos no banco" para Contas a Receber nem tirá-lo da Inadimplência.** São
  decisões do Erick em 09/12 e 15/12. A entrega 6 o melhora no lugar.
- **Não mandar recado ao HS.OS a cada entrega.** Acumular e mandar no fim (Erick, 15/12).

## 5. Apêndice: minors adiados ainda abertos

Conferido no código em 15/12 quando dava. O que não deu para conferir está marcado
"a confirmar".

**Conciliação e cobrança**
- `backend/app/api/endpoints/financeiro_conciliacao.py:152`: a regex `(NF|RPS) nº` não
  acha "NF 1234" nem "Referente NF452" (entrega 11).
- `frontend/src/pages/financeiro/AbaConciliacao.tsx:42`: lista fixa de bancos no filtro
  (entrega 11).
- `financeiro_conciliacao.py`: o filtro de/até em "Baixado sem movimento" não pega o
  título pago sem `liquidacao`.
- `AbaConciliacao.test.tsx`: faltam testes de corrida e de sinal; key por índice **a
  confirmar** (o grep não achou).
- `app/core/inadimplencia.py`: o JOIN com a conciliação soma ~0,4 s no resumo. Medir e
  só mexer se passar de 1 s.
- Teste FE "mudar qualquer filtro volta para a página 1" falha por data (pré-existente).

**Lançar no Tiny (onda 1.2)**
- `backend/app/core/lancar_no_tiny.py`: `dias_parado` vem do gold e pode estar até um
  build atrasado.
- `lancar_no_tiny.py`: itens `ainda_nao_conciliado` aparecem como "lançar".
- `backend/tests/` da conciliação: falta o teste R2+P4 na mesma chamada; a fixture
  `seed_natureza` é redundante.

**Bancos e reconexão**
- `backend/app/api/endpoints/financeiro_bancos.py:156`: `cb.tipo = 'BANK'` redundante.
- View `operacao.contas_bancarias` (migration 023): uma chave que deixa de ser vigente
  some dos dias passados (escolha do spec, anotada).
- `analytics/models/gold/caixa_mensal_realizado.sql`: o início do extrato é contado por
  banco, não por conta (`mes_completo`).
- `frontend/src/pages/OpenFinance.tsx`: erro de lint (setState em effect), pré-existente.

**dbt (frentes 2 a 5 e onda 3)**
- `analytics/models/gold/banco_sem_tiny.sql`, `banco_sem_tiny_mensal.sql`,
  `silver/stg_contraparte_categoria.sql`, `caixa_semanal_backtest.sql`: ainda usam
  `current_date` (UTC), não `hoje_sp()`.
- `analytics/models/gold/saidas_fora_do_padrao.sql`: um CNPJ de intermediário de boleto
  juntaria fornecedores diferentes numa contraparte.
- `saidas_fora_do_padrao_unit.yml`: o teste do par recorrente duplica a janela e as
  naturezas do modelo, e o unit test não tem caso negativo.
- `analytics/tests/` (semana pelo banco): corrida teórica entre o teste e o sync da
  Pluggy.

**Entrega 5 (custos, cartão, dívida, investimentos)**
- `analytics/models/gold/divida_posicao.sql`: um débito de giro que vira o mês duplica
  por ~2 meses, e o `sobrepoe_tiny` é largo demais.
- `analytics/models/gold/custo_bancario_mensal.sql`: estorno de tarifa ou de IOF no
  cartão não é abatido.
- Testes de `cartao_posicao`/`cartao_gastos_mensal`: frouxos (cartões de mesmo nome,
  nulos).
- `frontend/src/pages/financeiro/CartoesDaEmpresa.tsx`: rótulo ambíguo para dois cartões
  do mesmo banco; categorias da Pluggy aparecem em inglês.
- `MesPeloBanco.tsx`: a tabela do mês com 9 colunas precisa de conferência da rolagem no
  celular.

**Baixa automática (15/12)**
- `backend/app/jobs/baixar_receber.py`: imports privados e pendências do ruff.
- `b7cad21` (token do Tiny fora do log) e `b449d46` (fatura do Bradesco deixa de ser
  tarifa) estão na main. Deploy da `datacore-api` **a confirmar**. O `b449d46` só muda o
  caixa e a DRE pelo banco depois do próximo sync da Pluggy e do build do dbt.

**Fora do código (com o Financeiro ou na Pluggy)**
- Limpar na Pluggy o item abandonado em `WAITING_USER_INPUT` (spec E1).
- "Parcela Giro 11/57" repetida em 14/10, 21/10 e 21/11: o Financeiro deve conferir.
- Separar seguro × empréstimo nas parcelas do Itaú no Tiny (lançamento do Financeiro).
