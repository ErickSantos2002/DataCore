# Baixar no Tiny — recebidos no banco sem baixa (onda 1.3)

Data: 09/12/2026 · Plano-mãe: `2026-12-08-plano-sistema-open-finance.md` (onda 1, item 1.3)

## Por quê

O card "Pago no banco, falta baixar no Tiny" (entrega 3, aba Cobrança da Inadimplência)
lista os títulos a receber que a conciliação casou como forte com uma entrada do banco e
que o Tiny ainda tem em aberto. Em 09/12: **112 títulos, R$ 273 mil**; 48 deles
(R$ 71 mil) recebidos há mais de 90 dias. As baixas no Tiny despencaram: 22, 34 e 15 por
semana em novembro; 5, 5 e 1 nas últimas três.

O objetivo é o Financeiro trabalhar essa lista como uma fila: dar as baixas no Tiny,
puxar as baixas na hora e ver a lista encolher — sem esperar a carga diária.

Hoje o Tiny é lido **uma vez por dia** (`tiny-extrator-contas`, 10:00 UTC seg–sáb). O
botão "Atualizar dados agora" (`/operacao/atualizacao-manual`) é só para admin e roda
notas → NFS-e → dbt, sem contas. Quem dá baixa às 10h só vê o título sair no dia seguinte.

## Decisões do Erick (09/12/2026)

- **A lista fica na Inadimplência** (aba Cobrança), ao lado da cobrança — não vai para
  Contas a Receber.
- **Botão para puxar as baixas do Tiny**, focado só nisso: rápido e sem deixar o resto do
  DataCore esperando uma atualização completa.

## Abordagens consideradas

- **A. Ciclo diário** — mostrar "Tiny lido às 07:00" e aceitar que a lista só encolhe no
  dia seguinte. Barata, mas o Financeiro não vê o efeito do trabalho no mesmo dia.
- **B. Botão "Puxar baixas do Tiny" (escolhida).** Reaproveita a fila de pedidos com um
  tipo novo; a VPS roda só a parte de contas a receber. Verdade vinda do Tiny, sem
  marcação manual.
- **C. Marcar "já dei baixa"** — estado manual que some quando o Tiny confirma. Descartada:
  marcação à mão é o que o Lançar no Tiny evitou.

## Parte 1 — puxar as baixas

### Fila

`operacao.pedidos_atualizacao` (migration 012) ganha a coluna `tipo` — migration **022**:

- `tipo TEXT NOT NULL DEFAULT 'completa' CHECK (tipo IN ('completa', 'baixas_receber'))`;
- o índice único "um aberto por vez" passa a ser **um aberto por tipo**
  (`ON (tipo) WHERE concluido_em IS NULL`): um pedido de baixas não trava o botão
  completo, e vice-versa;
- os pedidos existentes ficam `completa`.

`app/services/pedidos_atualizacao.py`: `pedir`, `ultimo` e `pegar` recebem/devolvem o
tipo. A rota existente (`/operacao/atualizacao-manual`) continua só com `completa` — a
tela Meta não pode passar a mostrar pedido de baixas. O abandono por mais de 1 hora vale
para os dois tipos.

### Execução na VPS

**Tempo — o limite é do Tiny, não do código.** A conta do Tiny aceita 20 chamadas por
minuto (o `TinyAPI` ajusta o ritmo pelo cabeçalho `x-limit-api`; ~3 s por chamada). Cada
baixa dada exige um `obter` para trazer a data de liquidação. O caminho do botão é o
mínimo possível:

1. pesquisa dos títulos a receber em aberto/parcial no Tiny (591 hoje → ~6 páginas de
   100, ~20 s);
2. `obter` só dos que estão abertos no banco e **saíram** da lista de abertos do Tiny —
   ou seja, só das baixas dadas desde a última leitura (~3 s cada);
3. sem janela de contas novas, sem contas a pagar, sem dbt.

Tempo esperado: ~20 s + ~3 s por baixa (20 baixas ≈ 1,5 min). A tela mostra
"Puxando do Tiny…" o tempo todo; não há meta fixa de 1 minuto. *(Decisão do Claude.)*

No `extrair_contas`: opção nova `--so-reconferir` (o inverso do `--sem-reconferir`), que
pula a janela por emissão e faz só a reconferência. O botão roda
`extrair_contas --tipo receber --so-reconferir` com `ORIGEM_FORCADA=manual`.

**Fila própria, em paralelo ao botão completo.** *(Decisão do Claude.)* Um pedido de
baixas não pode esperar os 7–10 min de um pedido completo (notas → NFS-e → dbt). Então:

- `deploy/atender-baixas.sh` + `datacore-baixas-receber.timer` (a cada minuto), separado
  do `atender-pedidos.sh`, que passa a pegar só `completa`;
- `pegar` recebe o tipo; cada script pega só o seu;
- o de baixas espera `tiny-extrator-contas.service` terminar se estiver rodando (a carga
  diária de contas leva 1–3 min hoje), porque as duas disputam o mesmo limite do Tiny;
  enquanto espera, a tela segue mostrando "Puxando do Tiny…" (a espera é de poucos
  minutos e não merece estado próprio);
- abandono de 1 hora vale igual para os dois tipos.

**Falha parcial.** *(Decisão do Claude.)* Se a pesquisa terminar e só alguns `obter`
falharem, o pedido fecha `sucesso` com o detalhe "N títulos não lidos" e a tela mostra
isso como aviso, não como erro. Fecha `falha` só se a pesquisa não terminar ou o job cair.
`tiny_lido_em` é o fim da última execução de `extrair_contas` com receber que terminou a
reconferência, mesmo com títulos não lidos.

`deploy/` não se atualiza sozinho: copiar os scripts e as unidades novas para a VPS
(`/opt/datacore-jobs/`, `/etc/systemd/system/`, `systemctl enable --now`) faz parte da
entrega.

### API

- `POST /inadimplencia/puxar-baixas` — grava pedido `baixas_receber` (202), 409 se já
  houver um aberto desse tipo (devolve o aberto). `PAPEIS_FINANCEIRO`. **Não** entra no
  mapa do agente (é escrita).
- `GET /inadimplencia/puxar-baixas` — o pedido `baixas_receber` mais recente (ou `null`).
  `PAPEIS_FINANCEIRO`.
- `GET /inadimplencia/pagos-no-banco` ganha `tiny_lido_em` (definição em "Falha
  parcial" acima; vale a carga diária e a do botão).

## Parte 2 — a lista

Continua no mesmo lugar e com a mesma regra (`SQL_BASE` + `SQL_PAGOS_NO_BANCO`). Muda:

- **Sempre visível como lista**, no topo da aba Cobrança, recolhível — hoje está escondida
  atrás do card. O card (KPI) some; o cabeçalho da lista leva a contagem e o valor.
- **Botão "Puxar baixas do Tiny"** no cabeçalho, com o estado: "Tiny lido hoje às HH:MM";
  durante o pedido "Puxando do Tiny…" (consulta o GET a cada 5 s); ao concluir com sucesso,
  recarrega a lista **e** o resto da aba (resumo, fila do dia), porque baixa muda a
  inadimplência; falha mostra o aviso com o detalhe.
- **Busca de novo ao voltar para a aba do navegador** (foco da janela), sem recarregar a
  página.
- **Filtro por semana** do pagamento no banco (segunda a domingo), como no Lançar no Tiny.
- **Antigos à parte:** pagos no banco há mais de 90 dias vão para um bloco "Antigos — mais
  de 90 dias, conferir" abaixo da lista principal, recolhido. A contagem do cabeçalho é a
  da lista principal.

```
Pago no banco, falta baixar no Tiny     64 títulos · R$ 202 mil
Tiny lido hoje às 07:02   [Puxar baixas do Tiny]          Semana ▾
 Cliente  Título  Histórico  Vencimento  Valor  Pago no banco
 ...
▸ Antigos — mais de 90 dias, conferir (48 · R$ 71 mil)
```

### Relação com o número do Midas

*(Decisão do Claude.)* A lista e `gold.semana_pelo_banco.recebido_ainda_sem_baixa` medem
coisas diferentes e continuam diferentes: a lista conta **títulos** (o que o Financeiro
baixa, valor do título); o gold conta **movimentos do banco** (valor que entrou). Num
pagamento em lote ou parcial os dois nunca batem, e o gold só muda no dbt, que o botão não
roda. O `SQL_BASE` **não muda**: ele decide o que é quitado em toda a Inadimplência.
Entra no recado do HS.OS uma linha explicando a diferença, para o Midas não estranhar.

## Parte 3 — ajustes herdados da entrega 3

Do plano-mãe, os pequenos que tocam esta lista:

- `KpiCard` dentro de `button` (acessibilidade) — some com a mudança acima;
- aviso do casamento provável sem "(banco)" no texto;
- frescor da conciliação olha a rodada, não o sync da Pluggy — o aviso de "desatualizado"
  deve considerar também a última leitura da Pluggy dos itens escolhidos;
- anotação do ciclo de cobrança atribui ao banco o que foi baixa no Tiny;
- JOIN que soma +0,4 s no resumo: medir; mexer só se o resumo passar de 1 s.

Se algum desses se mostrar maior que o resto da frente, vira tarefa à parte — decisão do
construtor, registrada no plano.

## Fora de escopo

- Dar a baixa no Tiny pelo sistema (escrever na API do Tiny).
- Mover a lista para Contas a Receber.
- Botão para puxar contas a pagar (o Lançar no Tiny depende da conciliação, não só do Tiny).

## Medida de sucesso

Baixas por semana no Tiny (`tiny.contas_receber.liquidacao`) voltando ao ritmo de novembro;
lista principal (≤ 90 dias) encolhendo semana a semana.

## Entrega

Migration 022 aplicada antes do deploy da API. Deploy `datacore-api` e `datacore-sistema`;
copiar os scripts e unidades de `deploy/` para a VPS. Conferir um pedido real de ponta a ponta
(tempo, pedido fechado, lista recarregada).
