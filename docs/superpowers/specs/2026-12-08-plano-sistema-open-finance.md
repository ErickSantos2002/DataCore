# Plano: o Open Finance no sistema e no frontend

Criado em 08/12/2026, ao fim da série das 5 frentes do Open Finance. Antes, cada frente
foi feita **para o Midas** (tabela gold + recado do HS.OS). Este plano junta tudo o que
precisa mudar no **sistema** (API + telas) e os pequenos pontos que ficaram para depois.

## Onde estamos

| Frente | O que existe | No sistema hoje |
|---|---|---|
| Base bancária, conciliação, cobrança | aba Bancos, aba Conciliação, card "Pago no banco, falta baixar" | sim |
| 1. Caixa com saldo real | `gold.caixa_saldo_inicial`, colunas na `caixa_semanal` | só Midas |
| 2. Banco sem Tiny | `gold.banco_sem_tiny`, `_mensal` | só Midas |
| 3. Mês pelo banco | `gold.caixa_mensal_realizado`, `caixa_x_competencia_mensal` | só Midas |
| 4. Saídas fora do padrão | `gold.saidas_fora_do_padrao` | só Midas |
| 5. Fila e semana | `GET /inadimplencia/fila-do-dia`, `gold.semana_pelo_banco` | rota sem tela |
| (antes) DRE, caixa projetado | `gold.dre_mensal`, `gold.caixa_semanal` | só Midas |

Sinal do dado real (08/12): 148 empresas candidatas à cobrança e ciclo de cobrança sem
uso (152 de 153 "sem contato"); semana de 30/11 com 52 saídas sem conta no Tiny
(R$ 177 mil) e 15 recebimentos sem baixa (R$ 101 mil).

## Decisões do Erick (08/12/2026)

- **Ordem: primeiro as filas de trabalho do Financeiro, depois o painel de gestão,
  depois a robustez.** O dinheiro parado está no operacional (cobrar, lançar, baixar).
- Regra de acesso de sempre: **papel financeiro vê só o operacional**; gestão (caixa,
  DRE, mês/semana pelo banco, alertas) é só Erick e Nicholson (`DIRETORIA_IDS`).
- Cada onda vira uma **série própria** (brainstorming → spec → plano → entrega), como as
  frentes. Fluxo de entrega igual: merge na main, push, deploy.

## Onda 1 — filas de trabalho do Financeiro

Objetivo: o Financeiro abrir o sistema de manhã e ter três listas curtas, cada item com
o que fazer.

### 1.1 Fila de cobrança do dia (Inadimplência)

- **Tela:** bloco no topo da aba Cobrança — as 15 da `fila-do-dia`, com motivo, frase,
  valor, contato (telefone/e-mail clicáveis) e "15 de 148".
- **Registrar contato direto da fila:** abre o `FormularioDeContato` já existente da
  empresa. É o que destrava o ciclo de cobrança (hoje ninguém registra) — e com contato
  registrado a fila passa a girar (sai quem foi contatado, entra o próximo).
- **API:** pronta. Ajustes: `nome` vazio (ver robustez), trocar as subconsultas
  correlatas por um `GROUP BY` se a lista crescer.
- **Medida de sucesso:** contatos registrados por semana; ciclos "sem contato" caindo.

### 1.2 Lançar no Tiny — pagos no banco sem conta

- **Tela:** aba nova "Lançar no Tiny" no Financeiro (ou card ao lado do "falta baixar")
  — as saídas do `banco_sem_tiny` (lado pagar, prioridade alta/média), com data, valor,
  contraparte, descrição, **categoria sugerida** e o peso da sugestão, dias parado.
- **API:** `GET /financeiro/lancar-no-tiny` lendo `gold.banco_sem_tiny` (papel
  financeiro, sem os campos de gestão). Filtro por prioridade e por semana.
- **Fechamento do ciclo:** quando a conta é lançada, a conciliação seguinte casa e o
  item some sozinho — nada a marcar à mão. Mostrar "atualizado na conciliação de HH:MM".
- **Medida:** `banco_sem_tiny_mensal` (valor sem conta e dias até lançar) caindo.

### 1.3 Baixar no Tiny — recebidos sem baixa (já existe)

- Card "Pago no banco, falta baixar" ganha: atualizar sem recarregar, filtro por
  semana, contagem igual à `semana_pelo_banco.recebido_ainda_sem_baixa`.
- Minors da entrega 3: anotação do ciclo atribuindo ao banco o que foi baixa no Tiny;
  aviso do provável sem "(banco)"; `KpiCard` dentro de `button`; JOIN +0,4 s no resumo;
  frescor olhando a rodada e não o sync da Pluggy.

## Onda 2 — painel de gestão (Erick e Nicholson)

Objetivo: conferir o que o Midas diz e ver tendência, sem SQL. Aba nova **"Caixa"** no
Gerenciamento Financeiro, só `DIRETORIA_IDS` (rotas e aba).

| Bloco | Fonte | O que mostra |
|---|---|---|
| Caixa projetado | `caixa_saldo_inicial`, `caixa_semanal` | saldo real de hoje (com "lido às HH:MM" e motivo quando nulo), piso sugerido, 13 semanas nos três cenários, semana que fura o piso |
| Semana pelo banco | `semana_pelo_banco` | última semana completa contra a média de 4: entradas, saídas por natureza, saldo, pago sem Tiny, recebido sem baixa, alertas |
| Mês pelo banco × DRE | `caixa_x_competencia_mensal`, `caixa_mensal_realizado` | por mês: banco × papel × diferença, `% casado com o Tiny`, mês incompleto e papel provisório marcados |
| Alertas de saída | `saidas_fora_do_padrao` | lista por gravidade, com a frase pronta e link para o extrato |

- **API:** rotas de leitura `GET /financeiro/caixa/*` sobre o gold, `DIRETORIA_IDS`,
  liberadas ao token de agente (o Midas lê a mesma coisa que a tela).
- **Balancete:** ganhar a visão "pelo banco" (regime de caixa) ao lado da competência,
  usando `caixa_mensal_realizado` — era o item "balancete regime de caixa" da entrega 4.
- Gráficos pela skill de visualização do repo (mesmo padrão da Visão Geral).

## Onda 3 — robustez (os pontos adiados das 5 frentes)

Agrupados por tema; cada grupo é uma entrega pequena.

**Reconexão de banco / Pluggy**
- Conta BANK que some da Pluggy fica com foto velha (frente 1).
- Histórico do piso e saldo das semanas antigas somem ao reconectar (conta_id novo)
  (frentes 1 e 5).
- Início do extrato contado por banco, não por conta (frente 3).

**Regras de natureza e classificação**
- Seed casa descrição crua — acento (frente 2).
- Recorrência por descrição genérica junta contrapartes (frente 2).
- DARF sem natureza imposto cai em duplicidade → regra pela raiz do CNPJ da Receita no
  seed; DCTFWeb sem casamento vai a impostos no banco e a operacional no papel (3, 4).
- Reembolso a sócio contado como dividendo; entrada de cliente que é estorno/empréstimo
  vira recebimento (frente 3).
- CNPJ de intermediário de boleto junta fornecedores (frente 4).

**Contas e números**
- Repartição do forte com `valor_titulo` nulo/negativo; `provavel_valor` soma vários
  títulos; situação nula fora do histórico (frentes 2 e 3).
- `nome` vazio na fila quando o título aberto mais novo não tem nome (`SQL_BASE`) (5).

**Fuso, formato, testes**
- `current_date` em UTC nos alertas; razão com ponto decimal no texto (frente 4).
- Teste da duplicidade não confere que o relacionado é anterior e da mesma contraparte;
  teste "fecha com o silver" quase tautológico (4, 5).
- Caixa: "Consulta 2" com saldo informado; semana 0 ≠ semana do calendário (frente 1).

**Desempenho**
- Fila: subconsultas correlatas (O(empresas × títulos)).
- Classificação por movimento custa ~3,5 min no build (laterais do histórico): avaliar
  incremental quando o extrato crescer.

## Fora deste plano

- Escrita no Tiny pelo sistema (lançar/baixar automático): o Tiny continua sendo
  lançado pelo Financeiro; o sistema aponta o que falta.
- Envio do resumo de segunda e da fila por mensagem: é do HS.OS (Midas).

## Próximo passo

Onda 1, item 1.1 (fila de cobrança na tela) pelo brainstorming.
