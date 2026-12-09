# Lançar no Tiny — pagos no banco sem conta (onda 1.2)

Data: 09/12/2026 · Plano-mãe: `2026-12-08-plano-sistema-open-finance.md` (onda 1, item 1.2)

## Por quê

O Financeiro deixou de lançar parte das saídas no Tiny a partir de out/2026. Comparando o
banco com as contas a pagar do Tiny, mês a mês:

| Tipo | jun–set | out–nov |
|---|---|---|
| Imposto | Tiny ≈ banco (ago: R$ 232 mil × R$ 237 mil) | ~55% (out R$ 73 de 153 mil; nov R$ 141 de 210 mil) |
| Folha (1.3 Salário) | ~25 contas por fechamento | out 0, nov 0 |
| Cartão | 1 fatura em set, 1 em out | nov (R$ 60 mil) sem conta |

Sem a conta no Tiny, o Balancete, o DRE e o Midas ficam com o mês incompleto. O objetivo
é o Financeiro abrir o sistema e ver **uma lista curta do que lançar**, que esvazia
sozinha quando a conta entra no Tiny.

Hoje (09/12) o `gold.banco_sem_tiny`, lado pagar, prioridade alta e média, tem 278
saídas (R$ 3,6 mi). Mas a lista **não esvaziaria**: imposto e folha nunca casam como
"forte" na conciliação, nem quando estão lançados (jun–set: 160 impostos, 0 fortes, 124
prováveis). Por isso a frente tem duas partes: ensinar a conciliação, depois a tela.

## Decisões do Erick (09/12/2026)

- **Seguir o processo de hoje.** Entra na lista só o tipo de saída que o Financeiro já
  lança no Tiny: **fornecedor, imposto, folha, cartão, importação e outros** (importação
  entra porque o Tiny tem `6.1 - Adiantamento Importação`; o câmbio de 17/06 casou como
  provável — *decisão do Claude pela regra do Erick*). Ficam fora: **dívida**
  (parcela de empréstimo nunca foi lançada; a dívida é acompanhada no Balancete) e
  **tarifa**. Esses continuam no gold para o Midas.
- **Abordagem A:** corrigir na conciliação (regra nova para imposto e folha), não só na
  tela nem só no dbt.

## Abordagens consideradas

- **A. Regras novas na conciliação (escolhida).** Imposto e folha passam a casar no job
  `conciliar_bancos`; tudo que lê a conciliação melhora junto (lista, `banco_sem_tiny_mensal`,
  `caixa_mensal_realizado` com origem `tiny`, Midas). Custo: mexer no job e conferir amostra.
- **B. Só separar na tela** ("Lançar" × "Conferir"). Barato, mas imposto lançado ficaria
  para sempre em "Conferir" e a medida de atraso continuaria errada.
- **C. Só no dbt** (tratar provável de imposto como lançado no gold). Conciliação e gold
  diriam coisas diferentes. Descartada.

## Parte 1 — conciliação (`app/core/conciliacao.py`, `app/jobs/conciliar_bancos.py`)

Princípio da conciliação mantido: **na dúvida, não casa**.

### O que os dados mostram

- **Imposto.** As contas de imposto no Tiny não têm documento (contato "Secretaria da
  Fazenda…", "Receita Federal", "Guia Nacional de Recolhimento…", "Prefeitura…"). No
  banco, o DARF/guia vem com o CNPJ do órgão (ex.: raiz `00394460`) ou sem documento.
  Como P1/P1R exigem documento igual, nunca casam; o P2 (provável, ±3 dias, valor igual,
  único) pega a maioria.
- **Folha.** O banco tem um débito por fechamento ("DEBITO PAGAMENTO DE SALARIO
  PAGSAL"); o Tiny tem uma conta 1.3 por funcionário, com liquidação no mesmo dia. Parte
  dos salários sai por PIX individual (casa por CPF em P1/P2). Em 30/09 a soma das contas
  1.3 do dia ainda sem par deu **exatamente** o débito (R$ 47.507,00); em jun, jul e ago
  não fechou (diferença de 2% a 10%).

### Regras novas

Ordem dos passos do lado pagar: P1 → P1R → **P3** → P2 → **P4** (P3 usa "único": um candidato de cada lado).

- **P3 — imposto, forte.** Movimento marcado como imposto × título de categoria de
  imposto; valor igual (tolerância de 1 centavo, a de sempre); documento não conflita
  (`_doc_nao_conflita`, porque o título não tem documento); janela `_janela_p1`
  (pago: liquidação ±5 dias; aberto: −5 a +30 do vencimento); atribuição
  "único" (como o P2): exatamente um candidato de cada lado, sem desempate por
  distância; força **forte**.
  - Movimento é imposto pela mesma regra que o dbt usa (seed `natureza_movimento`,
    natureza `imposto`), **fora IOF** (ver Parte 2). O job precisa dessa marca no
    `Movimento`: ler a regra do seed no banco ou replicá-la — escolha do construtor,
    desde que haja uma fonte só da regra.
  - Título é imposto pela categoria do Tiny: grupos `7.` e `8.`, mais `1.6 - FGTS` e
    `6.7 - Imposto de Importação`. `Titulo` ganha o campo `categoria`.
- **P4 — lote de folha.** Movimento marcado como folha (natureza `folha` do seed) ×
  **todas** as contas de categoria `1.3 - Salário` ainda sem par depois de P1/P1R/P3/P2 cuja
  referência cai de −2 a +1 dia do débito. Referência = liquidação se paga, vencimento se
  aberta (o Financeiro pode lançar em aberto e baixar depois) — *decisão do Claude*. Casa se a soma bate com o débito
  (tolerância de 1 centavo): força **forte**, grupo comum (como R2). Se a soma não bate,
  **não casa** (o débito segue na lista, com a dica de folha — ver Parte 3). Sem limite de
  6 títulos: aqui não há combinação, é o conjunto inteiro do dia.
  - **Dois débitos de folha com janelas que se cruzam** (13º, adiantamento — em dez/2025
    houve PAGSAL em 15/12 e 18/12): nenhum dos dois casa por P4. Na dúvida, não casa.
  - Limite conhecido: conta paga com a data do lançamento, não a do pagamento, não cai
    na janela e o débito fica na lista. Aceito; aparece na conferência.

### Ajuste do seed

O seed `natureza_movimento` é a fonte única da natureza (job e dbt). Se o ensaio mostrar
buraco (ex.: guia de FGTS à Caixa caindo em `fornecedor`; PIX individual com "SALARIO"
caindo em `folha`), o construtor pode ajustar o seed, desde que confira o efeito no gold
(`banco_sem_tiny`, `caixa_mensal_realizado`, `saidas_fora_do_padrao`) com `dbt build`
completo — *decisão do Claude*.

### Conferência antes de subir

Rodar a conciliação nova em modo de ensaio sobre os dados de produção (sem gravar) e
comparar com a rodada atual: quantos P2 de imposto viram P3, quantos lotes de folha
casam, e se algum casamento forte existente mudou. Amostra de P3 conferida no banco
(valor, data, órgão × contato do título), como na amostra da entrega 2. Se aparecer
casamento errado, apertar a regra antes do deploy.

Testes de unidade no padrão dos atuais (`tests/` da conciliação): P3 casa imposto
único; não casa com dois títulos de mesmo valor e mesma distância; não casa movimento de
fornecedor com título de imposto; P4 casa lote exato; não casa lote com diferença; P4 não
pega salário já casado por CPF.

## Parte 2 — dados da lista (dbt)

`gold.banco_sem_tiny` não muda de regra (continua com os dois lados e todas as
naturezas, para o Midas). A lista lê dele com o filtro:

- `lado = 'pagar'`;
- `natureza in ('fornecedor', 'imposto', 'folha', 'cartao', 'importacao', 'outros')`;
- **`data >= 2026-10-01`** — o atraso começou em out/2026 e é o mesmo corte do
  `banco_sem_tiny_mensal` (lotes de carga de set/2026). Antes disso imposto e folha estão
  no Tiny, mas parte não casa (lotes de folha de jun–ago não fecham a soma; ~36 impostos
  sem par), e a lista mandaria lançar de novo o que já existe — *decisão do Claude*;
- `natureza_regra <> 'categoria Pluggy IOF'` (IOF: 132 movimentos, R$ 3,7 mil, máximo
  R$ 96; tratado como tarifa — não é lançado um a um);
- `prioridade in ('alta', 'media')` por padrão; filtro para incluir `baixa`.

Escolha do construtor: aplicar o filtro na consulta da API ou num modelo gold novo
(`gold.lancar_no_tiny`) se ajudar o Midas a ler o mesmo recorte. Se virar modelo, ganha
teste de fechamento com o `banco_sem_tiny`.

## Parte 3 — API e tela

### Onde fica

O papel **financeiro não enxerga** o Gerenciamento Financeiro (todas as rotas
`/financeiro/*` são `DIRETORIA_IDS`). A lista vai para a página **Contas a Pagar**
(`PAPEIS_FINANCEIRO`), como o card "Pago no banco, falta baixar" foi para a
Inadimplência. *Decisão do Claude; o plano-mãe falava em "aba no Financeiro".*

### API

`GET /contas_pagar/lancar-no-tiny` (`PAPEIS_FINANCEIRO`; registrar em `security.py`),
parâmetros `prioridade` (lista; padrão alta+media) e `semana` (segunda-feira da semana
do movimento, opcional). Liberar ao token de agente como as rotas de dados (ver
`project-token-agente-hsos`). Devolve:

- `itens`: data, dias parado, valor, banco, contraparte (nome e documento), descrição,
  natureza, categoria sugerida com o peso, prioridade e, quando houver, o **título
  provável** (id, valor, vencimento, contato) — "talvez já lançado";
- `total` (qtd e valor) por prioridade;
- `conciliacao_rodada_em` (para "atualizado na conciliação de HH:MM") e
  `banco_atualizado_em` por banco (para avisar quando o banco está parado — hoje o
  Santander está sem dados desde 07/12).

Campos de gestão ficam fora (regra natureza, recorrência, critério do casamento):
o Financeiro vê o que precisa para lançar.

### Tela

Bloco "Lançar no Tiny" no topo da Contas a Pagar, recolhível, com a contagem
("38 saídas · R$ 412 mil sem conta no Tiny"). Duas partes:

```
Lançar no Tiny                        atualizado na conciliação de 09/12 13:15
─────────────────────────────────────────────────────────────────────────────
Alta (31 · R$ 380 mil)   Média (7 · R$ 32 mil)   [ ] incluir baixa   Semana ▾
 02/12  14d  R$ 18.430,00  Fornecedor X   PIX ...     Sugestão: 3.7 Prestador PJ (80%)
 28/11  18d  R$  9.800,00  Receita Federal  DARF ...  Imposto
 ...
Talvez já lançado — confira antes de lançar (5)
 25/11  R$ 4.210,00  Fornecedor Y   → conta 123456 de R$ 4.210,00, venc. 25/11
```

- Ordem: prioridade, depois dias parado (mais velho primeiro).
- Item some sozinho quando a conciliação seguinte casa como forte — nada para marcar.
- Banco parado há mais de 3 dias: aviso no topo do bloco ("Santander sem dados desde
  07/12 — saídas dele podem estar faltando").

## Fora de escopo

- Lançar a conta no Tiny pelo sistema (escrever na API do Tiny).
- Mudar `gold.banco_sem_tiny` para o Midas, salvo o filtro acima.
- Minors das frentes anteriores (ficam na onda 3).

## Medida de sucesso

`gold.banco_sem_tiny_mensal`, lado pagar, naturezas da lista: valor sem conta caindo a
partir de dez/2026; imposto de jun–set aparecendo como lançado depois da Parte 1.

## Entrega

Fluxo de sempre: merge na main, push, deploy (`datacore-api`, `datacore-dbt` se houver
modelo novo, `datacore-sistema`). O job `conciliar_bancos` roda na VPS a partir do código
da API — confirmar no `backend/README.md` se precisa copiar algo para `/opt/datacore-jobs/`.
