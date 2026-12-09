# Lançar no Tiny — para o Midas

Onda 1.2 do Open Finance (09/12/2026). Rota nova no DataCore, aberta ao token de agente:

**`GET /contas_pagar/lancar-no-tiny`** — as saídas que passaram pelo banco e não têm conta
a pagar no Tiny, com o palpite de onde lançar. Papel: `admin` e `financeiro` (é lista
**operacional**: pode ir ao Financeiro). Entra no espelho `app/datacore_consultas.py` do
HS.OS junto das outras rotas de `/contas_pagar/`.

É a parte operacional do `gold.banco_sem_tiny` (recado de 08/12): só lado pagar, desde
01/10/2026, sem dívida, tarifa nem IOF.

## Parâmetros

| parâmetro | padrão | o que faz |
|---|---|---|
| `prioridade` (repetível) | `alta` e `media` | `alta`, `media` ou `baixa`; outro valor → 422 |
| `semana` | — | qualquer dia (`AAAA-MM-DD`); devolve a semana de segunda a domingo que o contém |

## Resposta

- `lancar[]` — saídas sem título provável: **lançar no Tiny**.
- `talvez_lancadas[]` — saídas com título provável: a conta talvez já esteja no Tiny;
  **conferir** antes de lançar de novo.
- `totais[]` — `prioridade`, `quantidade`, `valor`, **só de `lancar`**: uma linha por
  prioridade pedida, na ordem alta, media, baixa — zerada quando não há item.
- `conciliacao_rodada_em` — a rodada da conciliação que a lista reflete (a do
  `gold.banco_sem_tiny`; com ele vazio, a última rodada — vem mesmo com a lista vazia).
- `bancos_parados[]` — `banco`, `atualizado_em`: banco que a Pluggy não atualiza há mais
  de 3 dias (ou nunca).

Cada saída: `transacao_id`, `data`, `dias_parado`, `valor`, `banco`, `contraparte`,
`documento`, `descricao`, `natureza` (`fornecedor`, `imposto`, `folha`, `cartao`,
`importacao`, `outros`), `categoria_sugerida`, `categoria_sugerida_peso` (percentual de 0 a
100 das contas da contraparte nessa categoria), `prioridade`, `titulo_provavel` (`id`, `valor`,
`vencimento`, `fornecedor`; nulo em `lancar`).

Ordem: prioridade (alta, media, baixa), mais parada primeiro.

## O que a skill deve fazer

- "O que falta lançar no Tiny?": listar `lancar` com contraparte, valor, dias parado e a
  categoria sugerida **com o peso** ("Material de escritório, 80% das contas dele").
  Dizer os `totais`. Em `talvez_lancadas`, dizer qual título conferir.
- Se `bancos_parados` não está vazio, **avisar antes da lista**: "o Santander não atualiza
  desde 07/12 — a lista dele pode estar incompleta". Nunca chamar a lista de limpa nesse caso.
- Lista vazia e nenhum banco parado: "nada para lançar", com a data de `conciliacao_rodada_em`.
- A lista esvazia sozinha quando a conta entra no Tiny e a conciliação roda — o agente não
  marca nada (a rota é só leitura).
