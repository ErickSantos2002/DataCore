# Quatro entregas do plano 2: aviso, Balancete do gold, recebido sem conta e Resultado (16/12/2026)

Origem: `2026-12-15-plano-sistema-open-finance.md`. São as quatro frentes que dependiam do
Erick: o aviso da Cobrança e a lista de entradas sem conta ("Fora da ordem: depende do
Erick"), a entrega 4 (Balancete lido do gold) e a entrega 9 (Resultado). Em 16/12/2026 o
Erick respondeu as perguntas em aberto e escolheu a opção recomendada em todas:

1. **Aviso no topo da Cobrança:** sim.
2. **Balancete:** continua **por grupo do plano de contas** (e não por linha do DRE).
3. **Lista "Recebido sem conta no Tiny":** sim, para o Financeiro, na Contas a Receber.
4. **Resultado fora do Midas:** sim, numa aba nova do Gerenciamento.

Decisões de desenho que não vieram do Erick estão marcadas **[decisão do Claude]**.

Ordem de execução: aviso → Balancete (com a medição antes da troca) → lista do receber →
Resultado. O Resultado vem depois do Balancete porque precisa do mesmo "papel" (ver 2.3).

## Medição em produção (16/12/2026, leitura, `bancos.conectar("datacore")`)

| O quê | Número |
|---|---|
| Cobrança, lista padrão (só inadimplente) | 205 empresas; **5** com o vencido todo coberto por possível pagamento (R$ 9,1 mil), as 5 no fim da última página |
| Cobrança, com "incluir em atraso" | 249 empresas; **8** cobertas (R$ 142,6 mil) |
| `banco_sem_tiny`, receber, `cliente`, desde 01/10 | **53** entradas, **R$ 168,6 mil** (out 23 / R$ 60,8 mil; nov 18 / R$ 77,8 mil; dez 12 / R$ 30,1 mil) |
| … por prioridade | alta 13 (R$ 105,6 mil), média 14 (R$ 47,5 mil), baixa 26 (R$ 15,6 mil). Padrão da tela (alta + média): 27, R$ 153 mil |
| … com título provável | **0** hoje (no gold inteiro, 43 de 271 entradas de 180 dias têm) |
| … com categoria sugerida | 40 de 53 (12.1 calibração é a mais comum) |
| Fora da lista por natureza (receber, desde 01/10) | `cobranca_boleto` 22 / R$ 357,8 mil; `outros` 25 / R$ 457,5 mil |
| Balancete 2026, saídas, tela × gold | tela R$ 8,23 mi; gold R$ 8,14 mi; diferença **−R$ 93,4 mil** = −R$ 60 mil (conta desconsiderada) − R$ 33,4 mil (guia da folha de jan/2026 que vai para a apuração de dez/2025) |
| … por conta, 2026 | 10 contas por exceção de grupo/mês do seed, 1 desconsiderada, 4 por lote operacional (R$ 7,7 mil, grupo 6, só troca de mês); **nenhuma sem explicação** |
| … 2022 a 2025 | nenhuma conta sem explicação; as causas são as mesmas duas (exceção do seed e lote fora de dívida/imposto) |
| Rota nova × `dre_mensal` | soma das saídas do mês = soma das naturezas do DRE, **diferença zero** nos 12 meses de 2026 |
| "Lançado em 2026 para vencer depois" | R$ 3,38 mi na tela e no gold (igual) |
| `dre_mensal` 2026 | 12 meses lançados; nov e dez sem fatura de cartão no Tiny (ressalva) |
| `margem_por_linha_mensal` | 590 linhas (2015-01 a 2026-12); 8 linhas de negócio em 2026 |

## 1. Aviso no topo da Cobrança

**Por quê.** Desde 10/12 a empresa com todo o vencido coberto por possível pagamento (casamento
provável no banco) vem colorida e vai para o fim da lista, em qualquer ordenação. A lista é
paginada no servidor, então essas empresas ficam na última página e quem abre a primeira não
sabe que elas existem.

**O que muda.**
- `GET /inadimplencia/empresas` ganha `possivel_no_fim: int`: quantas empresas **da lista
  inteira, com os filtros e a busca de agora**, têm `valor_possivel >= valor_vencido`. É a
  mesma condição de `COBERTA_NO_FIM`, que manda a empresa para o fim, e a mesma de
  `toda_coberta` no front (`valor_possivel_pagamento > 0 && >= valor_devido`). Como o
  `HAVING` só deixa entrar empresa com vencido, as duas são equivalentes.
- A contagem sai na mesma consulta do `total` (`count(*) FILTER (WHERE ...)` sobre a CTE
  `lista`), sem ida a mais ao banco.
- A tabela "Empresas devedoras" mostra, logo acima da tabela e só com N > 0:
  "N empresas com possível pagamento no banco, no fim da lista." (singular: "1 empresa…").
  A frase usa a mesma cor de fundo da linha (`COR_DO_POSSIVEL_PAGAMENTO`), para ligar o aviso
  às linhas.

**Abordagens.** (a) Contar no front os itens da página: errado com paginação, porque a
primeira página quase nunca tem nenhuma. (b) Buscar todas as páginas no front: caro e
duplica a regra. (c) **Contar na API, sobre a lista filtrada (escolhida).** A contagem acompanha
a busca e os filtros, então o aviso fala sempre da lista que está na tela.

**Contrato.** Campo novo, aditivo. O front trata ausência como 0. Qualquer ordem de deploy
funciona. O recomendado é API primeiro.

## 2. Entrega 4: Balancete lido do gold

### 2.1 Por quê

`montarBalancete` (`frontend/src/pages/financeiro/financeiro.ts`) soma no navegador todas as
contas a pagar (o Gerenciamento baixa a lista inteira pelo `ContasPagarProvider` só para
isso) e reimplementa em TypeScript a regra do lote de parcelamento. As exceções do seed ficam
de fora. O resultado é que o Gerenciamento mostra dois "papéis" para o mesmo mês: o do
Balancete e o do `dre_mensal` (a coluna "papel" do "Mês pelo banco × Tiny" e o Midas).

### 2.2 O que muda

**Rota `GET /financeiro/balancete?ano=`** (diretoria, `DIRETORIA_IDS`; entra em
`QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com `DIRETORIA_IDS`, como o plano manda para toda rota de
leitura da diretoria). `ano` é opcional e vale o ano corrente em São Paulo. É opcional para
que o teste da tabela do agente, que chama a rota sem parâmetro, não receba 422.

- **Entradas**: `receita_vendas` e `receita_servicos` do `gold.dre_mensal` do ano. É a mesma
  régua de `GET /faturamento/mensal` (`fato_vendas` por `data_venda`, `fato_servicos` por
  `data_servico`), e o número do mês não muda.
- **Saídas**: `gold.fato_contas_pagar`, sem `cancelada` e sem `natureza = 'desconsiderada'`,
  somadas por **`mes_dre`** e **`grupo_dre`**. `mes_dre` traz o lote de parcelamento (dívida
  e imposto no mês do vencimento) e o mês da apuração da guia da folha. `grupo_dre` é o grupo
  do plano de contas, salvo a exceção do seed (a guia da DCTFWeb, 8.4 no Tiny, conta no grupo
  1). O grupo `sem` (conta sem categoria) continua sendo a última linha, "SEM CATEGORIA".
- **Lançado no ano para vencer depois**: soma de `valor` das contas com
  `parcela_de_parcelamento`, não canceladas, `data_emissao` no ano e `mes_dre` depois do ano.
  É a mesma marca que forma a `divida_posicao.tiny_parcelamento`, e a regra fica escrita uma
  vez só, no dbt.
- **Ajustes do ano** **[decisão do Claude]**: a resposta diz quanto do ano está fora do lugar
  em que o Tiny pôs a conta, em três tipos: `desconsiderada` (conta que o Financeiro mandou
  esquecer), `outro_grupo` (`grupo_dre ≠ grupo_balancete`) e `mes_da_apuracao` (mês do DRE
  pela apuração, não pela emissão). Cada tipo vem com contas e valor. A tela escreve uma frase
  por tipo, embaixo da frase do parcelamento. Sem isso, quem compara o Balancete com o Tiny
  vê R$ 60 mil sumirem de outubro sem explicação.
- Gold ausente: 200 com tudo zerado e `dbt_em` (padrão `app/core/gold.py`).

**Por que `grupo_dre` e não `grupo_balancete`** **[decisão do Claude]**. Pelo
`grupo_balancete`, a guia da folha ficaria no grupo 8 do Balancete e no grupo 1 do Resultado.
Seriam dois "grupo 1" na mesma página, que é o problema que a entrega existe para acabar. Com
`grupo_dre`, cada grupo do Balancete bate com a `despesa_grupo_*` do DRE, e o total do mês
bate com a soma das naturezas do DRE (medido: diferença zero nos 12 meses de 2026). Os
grupos continuam os do plano de contas, como o Erick escolheu. Só a conta que o Financeiro
mandou reclassificar muda de grupo, e a tela diz isso.

**Frontend.**
- `AbaBalancete` passa a buscar o próprio dado (`useBalancete(ano)`), como Caixa e Custos. A
  aba sai de `usa: ["faturamento", "contasPagar"]` e fica com `usa: []`.
- `montarBalancete`, `lotesDeParcelamento`, `chaveDoLote`, `diasEntre`,
  `DIAS_PARA_SER_PARCELAMENTO` e `ContaDoBalancete` saem. Entra `balanceteDaApi(resposta)`,
  que devolve o **mesmo** tipo `Balancete` (mais `ajustes` e `dbtEm`). O desenho da tabela,
  do gráfico e dos KPIs não muda.
- Nenhuma aba lê mais as contas a pagar. `useContasPagar` sai do `GerenciamentoFinanceiro`,
  e o `ContasPagarProvider` sai do ramo `/financeiro` em `router.tsx`. A página deixa de
  baixar todas as contas a pagar. O "Pelo banco" (`BalancetePeloBanco`) não muda.
- Rodapé com `dbt_em` (`RodapeDoDbt`). O Balancete passa a ter defasagem de até um build do
  dbt (3 por dia).

**dbt.** Nenhuma mudança de SQL: `mes_dre`, `grupo_dre`, `natureza`,
`parcela_de_parcelamento`, `reclassificada` e `grupo_balancete` já existem. Os comentários
que dizem "o Balancete da tela é por emissão" (`fato_contas_pagar.sql`, `dre_mensal.sql`,
`tests/dre_mensal_reconcilia_com_o_balancete.sql`) ficam desatualizados e são corrigidos.
As colunas `balancete_*` e o teste continuam, agora como "a régua por emissão do Tiny", que
é âncora para o fato. Como a mudança é só de comentário, não precisa de build.

### 2.3 Um papel só

Depois da troca, o "papel" do Gerenciamento é um só: `fato_contas_pagar` por `mes_dre`,
agregado no `dre_mensal`. O Balancete mostra esse papel por grupo, o "Mês pelo banco × Tiny"
mostra a coluna dele, o Resultado (seção 4) mostra as linhas do DRE, e o Midas lê a mesma
tabela.

### 2.4 Medição antes da troca (regra do Erick)

Antes de o front trocar de fonte, um script compara **mês a mês, grupo a grupo, 2026**, a
conta de hoje (o `montarBalancete`, portado fielmente: contas de `tiny.contas_pagar` sem
`excluida_na_origem_em`, lote por nome cru + categoria crua + emissão) com a resposta da rota
nova. Cada conta que muda de lugar (grupo × mês, ou entra/sai) precisa ser atribuída a uma
causa:

1. **exceção do seed** `excecoes_contas_pagar`: desconsiderada, `grupo_dre` próprio, mês da
   apuração ou reclassificação;
2. **regra documentada do fato**: o lote de parcelamento só vale para dívida e imposto (a
   tela aplica a regra a qualquer categoria) ou a chave do lote normalizada;
3. conta `cancelada` (hoje nenhuma).

**Regra: se sobrar diferença que nenhuma causa explica, para e reporta ao Erick, sem trocar.**
A causa 2 não estava na formulação do Erick ("cada diferença por uma exceção do seed"). A
medição de 16/12 achou 4 contas de 2026 nessa situação, duas compras parceladas do grupo 6
(R$ 7,7 mil), e a regra delas está escrita e justificada no cabeçalho do
`fato_contas_pagar` ("As poucas operacionais parceladas ficam de fora de propósito").
**[decisão do Claude, a confirmar com o Erick no relato]**: tratá-las como explicadas.

O script também confere: (a) a rota nova contra o `dre_mensal` (diferença zero por mês),
(b) as entradas contra `/faturamento/mensal` (diferença zero), (c) o "vencer depois" nos dois
lados. Ele roda com `backend/.venv/bin/python` e `bancos.conectar("datacore")` (somente
leitura). Não usa `bancos.consultar`, porque pandas não está na venv. Imprime agregados e não
grava nada. O resultado vai para esta spec, numa seção "Medição de <data>". O script sai do
repositório junto com o `montarBalancete`, porque o porte é uma terceira cópia da regra velha.

### 2.5 Medição de 16/12/2026

O script `backend/scripts/comparar_balancete.py` rodou contra produção em modo leitura. Os valores estão em R$.

**2026, saídas por mês:**

| Mês | Tela (montarBalancete) | Rota (gold) | Diferença |
|---|---:|---:|---:|
| 01 | 1.215.482,44 | 1.205.951,48 | −9.530,96 |
| 02 | 496.152,35 | 493.740,95 | −2.411,40 |
| 03 | 692.601,34 | 696.509,99 | 3.908,65 |
| 04 | 602.004,34 | 617.800,97 | 15.796,63 |
| 05 | 536.596,93 | 524.846,09 | −11.750,84 |
| 06 | 2.069.543,70 | 2.065.323,90 | −4.219,80 |
| 07 | 622.873,33 | 640.284,86 | 17.411,53 |
| 08 | 639.780,95 | 639.538,72 | −242,23 |
| 09 | 639.673,80 | 631.059,11 | −8.614,69 |
| 10 | 410.438,36 | 317.169,47 | −93.268,89 |
| 11 | 229.552,66 | 229.552,66 | 0,00 |
| 12 | 78.140,88 | 77.689,54 | −451,34 |
| **Ano** | **8.232.841,08** | **8.139.467,74** | **−93.373,34** |

**2026, causas.** Contas que mudam de lugar e tocam o ano:

| Causa | Contas | Valor das contas | Efeito no ano |
|---|---:|---:|---:|
| exceção: desconsiderada | 1 | 60.000,00 | −60.000,00 (out) |
| exceção: grupo/mês do seed (guia da folha: grupo 8 → 1, mês da apuração) | 10 | 304.565,82 | −33.373,34 |
| regra: lote fora de dívida/imposto (grupo 6) | 4 | 7.659,62 | 0,00 (só muda o mês: jul +7.659,62, ago −2.030,47, set −5.177,81, dez −451,34) |
| cancelada | 0 | 0,00 | 0,00 |
| regra: chave do lote normalizada | 0 | 0,00 | 0,00 |
| **SEM EXPLICAÇÃO** | **0** | 0,00 | 0,00 |

A soma das causas reproduz a diferença em todo mês e em todo grupo × mês, com tolerância de
1 centavo. Em grupo × mês, o grupo 1 sobe e o grupo 8 cai pela guia da folha, um mês depois
(a de jan/2026 vai para dez/2025). O grupo `outros` cai R$ 60 mil em outubro, e o grupo 6 só
troca de mês.

**2026, conferências:**
- (a) Rota × `dre_mensal` (soma das naturezas de saída): diferença zero nos 12 meses.
- (b) Entradas × `/faturamento/mensal`: zero de jan a nov. **Dez/2026 difere**: R$ 22.180,00
  em vendas (`dre_mensal` 270.868,07 contra 293.048,07) e R$ 595,00 em serviços (229.800,32
  contra 230.395,32). A diferença em vendas é exatamente a soma das vendas de 15/12. A causa
  é o build do dbt, que falha desde 15/12 20:15 UTC no teste `produto_vendido_sem_linha`. O
  `fato_vendas` e o `fato_servicos` são reconstruídos, mas o `dre_mensal` fica parado no
  último sucesso (15/12 17:46 UTC). É defasagem, não regra. O seed foi corrigido na main
  (bea014e). **O script precisa rodar de novo depois do próximo build com sucesso e antes do
  deploy do front, e tem de sair com código 0.**
- (c) "Vencer depois": tela 3.378.120,06 e rota 3.378.120,06, diferença zero.

**2025 e 2024**, só para informação. Nos dois anos as três conferências fecham, nenhuma conta
fica sem explicação, e o script sai com 0:
- 2025: tela 8.724.954,24, rota 8.738.156,16, diferença +13.201,92. São 9 contas da exceção
  do seed (+19.959,12) e 8 do lote operacional (−6.757,20). O "vencer depois" é 0 nos dois
  lados.
- 2024: tela 5.919.893,31, rota 5.937.692,48, diferença +17.799,17. São 11 contas da exceção
  do seed (+13.414,22) e 12 do lote operacional (+4.384,95). No "vencer depois", a tela tem
  6.757,20 e a rota 0,00. A diferença vem do lote operacional, que a rota não trata como
  parcelamento, e está explicada.

## 3. Lista "Recebido sem conta no Tiny"

**Por quê.** `gold.banco_sem_tiny` já calcula, do lado receber, a entrada de cliente sem
casamento forte com conta a receber, com categoria sugerida e título provável. Hoje só a
diretoria vê isso, e crua (Conciliação › "Entrada sem título"). O Financeiro, que cria a
conta a receber, não vê.

**O que muda.**
- `GET /contas_receber/recebido-sem-conta?prioridade=` (papel `FINANCEIRO` = admin e
  financeiro; diretoria por papel, como as irmãs). O modelo é
  `GET /contas_pagar/lancar-no-tiny`: `gold.banco_sem_tiny` com `lado = 'receber'`,
  `natureza = 'cliente'` e `data >= 2026-10-01` (`INICIO_DA_LISTA`, o mesmo do pagar).
  Prioridade padrão alta + média; "incluir baixa" pede as três.
- O corte fica na API: a rota só devolve `natureza = 'cliente'`. Aporte, rendimento, estorno,
  `cobranca_boleto` e `outros` não saem por ela, para nenhum papel.
- A resposta é igual à do pagar: `receber` (sem título provável), `talvez_lancadas` (com
  título provável, para conferir antes de criar), `totais` por prioridade (só de `receber`),
  `conciliacao_rodada_em` e `bancos_parados`. O título provável vem de `tiny.contas_receber`
  (`id`, `valor`, `vencimento`, `cliente`). Hoje nenhuma entrada da lista tem título provável,
  mas o gold tem esse dado para o receber, e a tela já nasce pronta para ele.
- O palpite é o mesmo do pagar: a categoria sugerida com o peso ("Sugestão: 12.1 Calibração
  bafômetros (80%)"), ou a natureza ("Cliente") quando não há sugestão.
- **Fica no agente** (`QUEM_PASSA_NAS_ROTAS_DO_AGENTE`, `PAPEIS_FINANCEIRO`)
  **[decisão do Claude]**, por simetria com `/contas_pagar/lancar-no-tiny`, que está lá. O
  recado ao HS.OS fica acumulado.
- **Front:** bloco `RecebidoSemConta` no `topo` da Contas a Receber, no mesmo desenho do
  "Lançar no Tiny": cabeçalho recolhível com quantidade e valor, selos por prioridade,
  "incluir baixa", aviso de banco parado, tabela (data, dias, valor, banco, cliente e
  documento, descrição, palpite) e a seção "Talvez já lançadas", com o título provável.
- **Sem filtro de semana** **[decisão do Claude]**. São ~50 itens em 2,5 meses e a semana
  não é recorte de trabalho do receber. Se o Financeiro pedir, a rota ganha `semana` igual
  à do pagar.
- **Componente próprio, helpers compartilhados** **[decisão do Claude]**. O
  `LancarNoTiny.tsx` não é parametrizado. O bloco novo reusa as funções puras de
  `contas/lancarNoTiny.ts` (que ganha a natureza `cliente`). O backend tira de
  `lancar_no_tiny.py` a busca da rodada (`rodada_do_gold(db)`) e reusa `PRIORIDADES`,
  `INICIO_DA_LISTA`, `SQL_BANCOS_PARADOS` e `BancoParado`.

**Abordagens.** (a) Parametrizar `LancarNoTiny` por lado: menos código, mas mexe num
componente com 273 linhas de teste e no contrato do pagar (`talvez_lancadas` e `fornecedor`).
(b) **Componente e rota próprios, com helpers comuns (escolhida).** (c) Mostrar a lista na
Conciliação: o Financeiro já vê a página, mas o plano pede a Contas a Receber, onde se cria
a conta.

**Para o relato ao Erick.** O `cobranca_boleto` (R$ 357,8 mil desde 01/10) é crédito de lote
de boletos **sem pagador**, provavelmente cliente pagando. Ele fica fora da lista pela
escolha de hoje (só `cliente`), porque sem pagador não há a quem pedir nem de quem criar a
conta.

## 4. Entrega 9: aba "Resultado"

**Por quê.** O DRE (`gold.dre_mensal`) e a margem por linha (`gold.margem_por_linha_mensal`)
só aparecem no Midas. A diretoria quer ver os mesmos números no sistema.

**Rota `GET /financeiro/resultado?ano=`** (diretoria, `DIRETORIA_IDS`, +ag). `ano` é
opcional, como no Balancete. **Uma rota só, com DRE e margem** **[decisão do Claude]**: a
aba mostra os dois juntos, e a margem do ano é um agregado dos mesmos meses.

- **`meses`**: as 12 linhas do ano do `dre_mensal`, com as colunas do DRE: receita (vendas,
  serviços, bruta), impostos sobre venda, receita líquida, CMV, lucro bruto, despesa
  operacional e os grupos dela, resultado operacional, despesa financeira, impostos sobre
  lucro, resultado, amortização de dívida, resultado após dívida, importação, dividendos e
  investimento. A API acrescenta, **com as regras da skill `resultado-mensal` do Midas**
  (HS.OS, `backend/skills/resultado-mensal/SKILL.md`, consulta 1), para a tela mostrar o
  mesmo que o Midas diz:
  - `estado`: `futuro` (mês não lançado ou depois do corrente), `em_curso` (mês corrente),
    `provisorio` (mês anterior, antes do 1º dia útil a partir do dia 25 do mês corrente pela
    `gold.dim_tempo`, ou sem a folha do mês anterior no Tiny, categoria `1.3%` emitida no
    mês anterior), `fechado` (mês anterior fora disso) e `medido` (o resto). O "hoje" é o
    de São Paulo.
  - `margem_bruta_pct` = lucro bruto ÷ receita líquida e `margem_pct` = resultado ÷ receita
    líquida, com 1 casa, só para mês lançado e não futuro.
  - `ressalvas`: as frases do Midas (cobertura do CMV < 95%, CMV de outro ano, sem fatura
    de cartão, conta sem categoria, reclassificação não confirmada).
- **`ano`**: a soma dos meses não futuros, com as duas margens calculadas sobre as somas.
  Diz se inclui mês em curso ou provisório.
- **`margem`**: por (tipo, linha), a soma dos meses não futuros do ano de `receita`,
  `receita_com_custo`, `cmv`, `quantidade` e `notas`, e, com a régua da skill
  `margem-por-linha` (consulta 1): `participacao_pct`, `lucro_bruto_com_custo` =
  `receita_com_custo − cmv`, `margem_bruta_pct` = esse ÷ `receita_com_custo` (sobre a
  receita **bruta**) e `cobertura_custo_pct`. No serviço, CMV, lucro, margem e cobertura são
  nulos, e a tela diz "sem custo direto rastreado", nunca 100%.
- Gold ausente: 200 com listas vazias e `dbt_em`.

**A tela** (`?aba=resultado`, depois de Balancete, `usa: []`):
1. Topo: seletor de ano e quatro números do ano (receita bruta; lucro bruto e margem bruta;
   resultado e margem; resultado após dívida), com a nota "inclui <mês> em curso" quando for
   o caso.
2. Tabela do DRE: linhas na ordem da skill (receita bruta → … → resultado após dívida;
   abaixo da linha: importação, dividendos, investimento) e colunas = 12 meses + ano. No
   cabeçalho do mês vai um selo para `em_curso` e `provisorio`, e o mês futuro fica com
   travessão. Os grupos da despesa operacional abrem por clique, com os mesmos rótulos do
   Balancete.
3. Ressalvas: uma lista "Mês — frase", só dos meses que têm ressalva.
4. Margem por linha: tabela (linha, receita, participação, CMV, lucro bruto, margem bruta,
   cobertura) com a frase fixa "Margem bruta sobre a receita bruta, antes dos impostos.
   Serviço não tem custo direto rastreado." A frase existe porque a margem bruta daqui não é
   a do DRE, e as duas estão certas.
5. Rodapé com `dbt_em`.

**Mesmo papel do Balancete.** O Resultado lê o `dre_mensal`, e o Balancete novo soma o
`fato_contas_pagar` por `mes_dre`/`grupo_dre`. Por construção, o grupo N do Balancete é a
`despesa_grupo_N` do DRE para a natureza operacional. Os grupos 7 e 8 são as linhas de
imposto, e a dívida do grupo 9 é a amortização. A identidade "total de saídas do Balancete
do mês = soma das naturezas do DRE do mês" é conferida contra produção pelo script da medição
(2.4). Num teste com gold montado à mão ela não provaria nada.

**A regra do estado fica em dois lugares** (HS.OS e aqui). **[decisão do Claude]**: aceitar
por ora e pôr no recado acumulado ao HS.OS a sugestão de o Midas ler
`/financeiro/resultado` em vez do SQL próprio.

**Abordagens.** (a) Bloco dentro do Balancete: a tabela de 14 colunas já é densa, e o DRE
tem outra ordem de linhas. (b) **Aba própria (escolhida)**, com link `?aba=resultado`. (c)
Calcular margens e estado no front: repete no navegador o que o gold e a skill já decidem,
contra o "O que NÃO fazer" do plano.

## O que não fazer

- Não abrir Balancete nem Resultado ao papel `financeiro`: as duas rotas são `DIRETORIA`.
- Não calcular no front o que o gold já calcula: o lote, as exceções, as margens e o estado
  vêm da API.
- Não trocar o Balancete se a medição deixar diferença sem explicação.
- Não somar a dívida entre origens: o "vencer depois" é só do Tiny, como hoje.
- Não mandar recado ao HS.OS a cada entrega. Acumular: rotas novas no agente
  (`/financeiro/balancete`, `/financeiro/resultado`, `/contas_receber/recebido-sem-conta`) e
  a sugestão do Midas ler o estado pela rota.

## Deploy (manual, EasyPanel)

Todas as mudanças de contrato são aditivas ou rotas novas, então **`datacore-api` vai
primeiro e `datacore-sistema` depois**, em cada entrega ou nas quatro de uma vez. Front novo
sobre API velha quebraria o Balancete (404 na rota nova), o recebido sem conta e o
Resultado. Sem o campo novo, o aviso só não aparece. **`datacore-dbt`: nenhum build
necessário**, porque a mudança no `analytics/` é só de comentário. Nenhuma migration.

Antes do deploy do front com o Balancete novo, a medição (2.4) precisa ter passado no mesmo
dia.

## Riscos

- **Defasagem do Balancete:** passa a ser a do último build do dbt (até ~8 h), e não a do
  Tiny carregado. O rodapé mostra a hora.
- **O Balancete de 2026 cai R$ 93,4 mil** (medido), por causa das exceções que o Financeiro
  confirmou em 19/11. A tela explica pelos ajustes.
- **Mês em curso no Resultado:** sem a folha lançada, o mês anterior aparece como
  provisório, igual ao Midas.

## Risco conhecido

As entradas do Balancete vêm do `dre_mensal` e as saídas, do `fato_contas_pagar`. Se um
build do dbt falhar no meio, o fato fica mais novo que o `dre_mensal`, e o rodapé `dbt_em`
mostra só o último sucesso, sem avisar da diferença. A identidade "saídas por `mes_dre` =
soma das naturezas do `dre_mensal`" já é conferida a cada build por
`analytics/tests/dre_mensal_fecha_com_os_fatos.sql`; o risco que sobra é só o do build que
falha e ninguém vê (como em 15/12, ~21 h sem DRE novo).

**Rodada de 16/12/2026, 17:50 UTC** (depois do build do dbt que voltou a passar): saída 0. Sem explicação 0; rota × `dre_mensal` zero nos 12 meses; entradas × `/faturamento/mensal` zero; "vencer depois" igual (R$ 3.378.120,06). O script foi apagado no fechamento; fica no histórico do git.
