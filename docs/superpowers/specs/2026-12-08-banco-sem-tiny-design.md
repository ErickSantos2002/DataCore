# Banco sem Tiny — o que passou pelo banco e não está lançado (frente 2 do Open Finance)

Criado em 08/12/2026. Série: ver `2026-12-08-caixa-com-saldo-real-design.md` (frente 1).

## Por quê

O a pagar entra no Tiny, em mediana, **35 dias depois** de sair do banco (446 casamentos
fortes medidos em 08/12). Nos últimos 90 dias, de R$ 2,19 mi que saíram das contas
correntes (fora transferência entre contas, aplicação e sócio), **R$ 1,39 mi (64%, 356
saídas)** não têm conta no Tiny; R$ 617 mil disso saíram há mais de 30 dias. Entre os
maiores: um pagamento de logística de importação, débito de folha, impostos
federais/estaduais/municipais e alguns fornecedores de serviço.

Enquanto não está no Tiny, o dinheiro some do DRE, do Balancete, da margem e do ritmo do
caixa. A aba Conciliação já lista "Saída sem título", mas é crua (sem natureza, sem
sugestão, sem histórico) e só a diretoria vê.

## Quem usa (decisão do Erick, 08/12/2026)

**O Midas** (agente CFO do HS.OS). Ele lê esses dados e diz ao Erick, ao Nicholson e ao
Financeiro o que fazer — "lançar o pagamento X de DD/MM em 6.8 Serviços Aduaneiros". O Erick:
"quanto mais dados melhor". Não é tela.

## Abordagens

- **A. Tabelas no dbt que o Midas lê direto (escolhida pelo Erick).** Mesmo padrão da
  `caixa_semanal`: o Midas já consulta o schema `gold`. Dado rico, versionado, testado.
- B. Rota da API do agente. Mais trabalho pelo mesmo dado; o Midas não precisa da API
  para ler o gold.
- C. Tela para o Financeiro. Fora: o fluxo é o Midas repassar. Volta se fizer falta.

Escopo combinado: **os dois lados** — saída sem conta a pagar e entrada sem conta a
receber.

## Objetivo

Duas tabelas no gold:

1. **`gold.banco_sem_tiny`** — uma linha por movimento do banco SEM casamento forte na
   conciliação: o que é, de quem, há quanto tempo, e o palpite de onde lançar.
2. **`gold.banco_sem_tiny_mensal`** — por mês, lado e natureza: quanto passou pelo banco,
   quanto ficou sem conta, quanto foi lançado depois e com quanto atraso. É a medida de se
   o atraso de lançamento está caindo.

E uma especificação para a sessão do HS.OS (`docs/para-o-hsos/`) com o que a skill do
Midas deve fazer com elas.

## Não objetivos / anti-objetivos

- Não lança nada no Tiny, não escreve em tabela nenhuma fora do dbt.
- Não muda a regra da conciliação (só lê os casamentos).
- Não é tela; não expõe nada ao papel `financeiro` (o gold é lido por diretoria e Midas).
- Não inventa certeza: natureza e categoria sugerida são PALPITES, com a regra que os
  produziu escrita na linha.

## Como funciona

### Universo

O mesmo da conciliação: transações das contas `BANK` dos itens de
`operacao.itens_escolhidos`, `classe = 'externo'`, `valor_caixa <> 0`. Lado: `pagar` se
`valor_caixa < 0`, `receber` se `> 0`. Fora: `interno`, `aplicacao`, `fatura_cartao`
(o cartão é outra frente) e `socio`.

**Sem Tiny** = sem casamento `forte` na última rodada da conciliação. Casamento
`provavel` NÃO tira a linha: ela vem com a conta provável ao lado (ver colunas).
**Conciliação velha (decisão do Claude, revisão de 08/12):** os casamentos são sempre os
da última rodada (a tabela é regravada inteira a cada execução), e continuam valendo
mesmo com a rodada velha — senão tudo viraria "sem Tiny". Cada linha traz
`conciliacao_rodada_em`, e o movimento com data depois do início da rodada vem com
`ainda_nao_conciliado = true` (ainda não passou pela conciliação). Rodada com mais de 3
dias: teste `warn`.

### `gold.banco_sem_tiny` — colunas

Movimento:
- `transacao_id`, `data`, `dias_desde` (hoje − data), `lado`, `valor` (positivo),
  `banco`, `descricao`, `contraparte_nome`, `contraparte_documento` (dígitos),
  `contraparte_raiz` (8 dígitos, se CNPJ), `categoria_pluggy`, `metodo` (PIX, boleto…).

Palpite de natureza (`natureza` + `natureza_regra`, texto curto da regra que bateu), na
ordem, primeira que bater:
- saída: `folha` (categoria Salary ou descrição de folha), `imposto` (Taxes/Income
  taxes ou contraparte órgão público — Fazenda, Estado, Município, Receita), `tarifa`
  (Bank fees ou contraparte é o próprio banco com valor < R$ 1 mil), `divida` (Loans and
  financing ou contraparte é o próprio banco com valor ≥ R$ 1 mil), `fornecedor`
  (contraparte com documento), `outros`;
- entrada: `cliente` (contraparte com documento que existe no a receber do Tiny),
  `estorno` (descrição de estorno/devolução — a própria empresa como contraparte já é
  `interno` e fica fora do universo),
  `rendimento` (categoria de juros/rendimento), `outros`.
  A lista exata de padrões de texto fica com quem constrói, num seed ou macro, com
  comentário de onde cada um veio.

Histórico da contraparte no Tiny (pela raiz do CNPJ, ou documento completo se CPF;
últimos 12 meses do lado correspondente):
- `contas_no_tiny_12m` (quantas), `ultima_conta_no_tiny` (data de emissão),
- `categoria_sugerida` / `grupo_dre_sugerido`: a categoria mais frequente dessa
  contraparte no lado (empate → a de maior valor), e `categoria_sugerida_peso` (% das
  contas dela nessa categoria). Sem histórico → nulo.

Recorrência:
- `meses_com_movimento_6m`: em quantos dos últimos 6 meses a mesma contraparte
  (documento; sem documento, a descrição normalizada) teve movimento sem Tiny no lado;
- `recorrente` = 3 ou mais; `valor_medio_6m`.

Conciliação:
- `casamento_provavel_titulo_id`, `casamento_provavel_criterio`,
  `casamento_provavel_valor` — quando há casamento provável (a conta pode já estar lá).

Prioridade para o Midas:
- `prioridade`: `alta` (valor ≥ R$ 10 mil ou dias_desde > 45), `media` (≥ R$ 1 mil),
  `baixa`. Ordem natural da tabela: prioridade, valor desc.

Janela: movimentos dos últimos **180 dias** (o extrato começa por volta de jun/2026;
mais velho que isso já não muda o que se faz). Movimento de hoje entra.

### `gold.banco_sem_tiny_mensal` — colunas

Por `mes` (do movimento), `lado`, `natureza` (a mesma do modelo acima, aplicada a TODOS
os movimentos do universo, casados ou não):
- `movimentos`, `valor_total` — tudo que passou pelo banco;
- `valor_sem_tiny`, `movimentos_sem_tiny` — sem casamento forte hoje;
- `valor_lancado_depois`, `mediana_dias_ate_lancar` — casamento forte cuja conta foi
  criada no Tiny DEPOIS do movimento (`created_at` do título − data do movimento);
  ⚠️ fora as contas dos lotes de carga (05–06/09/2026 e 29/09/2026), cujo `created_at` é
  da carga e não do lançamento — a mesma exceção do macro do caixa;
- `pct_sem_tiny` = valor_sem_tiny / valor_total.

Os últimos 6 meses completos + o corrente.

### Midas (HS.OS — outra sessão)

Especificação em `docs/para-o-hsos/2026-12-08-banco-sem-tiny.md`: o que cada coluna é,
consultas prontas (pendências por prioridade; resumo por natureza; tendência mensal do
atraso) e o que a skill deve fazer — dizer o que lançar, onde (categoria sugerida, com o
peso), para quem pedir; separar o que talvez nunca vá ao Tiny de propósito (folha,
imposto) do que é esquecimento; acompanhar o `mediana_dias_ate_lancar` mês a mês.
Se a skill nova ou uma existente recebe isso fica com a sessão do HS.OS.

## O que não pode acontecer

- **Conciliação parada mostrar tudo como "sem Tiny".** Os casamentos da última rodada
  seguem valendo; rodada com mais de 3 dias, teste `warn`, e `conciliacao_rodada_em` em
  toda linha deixa o Midas avisar.
- **Palpite com cara de certeza.** Toda sugestão vem com a regra e o peso.
- **Dado de pessoa física exposto além do gold.** Nada sai do banco; o gold já tem CPF
  de contraparte em outros modelos; segue o mesmo acesso.

## O que fica com quem constrói

- Padrões de texto exatos da natureza (seed ou macro), com testes de contagem.
- Testes: `transacao_id` único e não nulo; o valor sem Tiny do mensal fecha com a soma do
  `banco_sem_tiny` nos meses da janela; nenhuma linha com casamento forte no detalhe.
- Nome e local do macro de natureza (é usado pelos dois modelos).
