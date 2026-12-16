# Sem título pela régua do gold — para o Midas

Entrega 5 do plano de 16/12/2026. Nenhuma rota nova e nada sai da resposta: só campos
novos e uma régua nova em duas listas que o agente já lê (só diretoria, como antes).

## O que mudou em `GET /financeiro/conciliacao/pendencias`

Nos tipos `entrada_sem_titulo` e `saida_sem_titulo`:

- **Régua nova.** A lista agora é a do `gold.banco_sem_tiny`, a mesma da aba Caixa:
  movimento **sem casamento forte** no Tiny, **últimos 180 dias**. Antes era "qualquer
  movimento sem nenhum casamento", sem corte de data. Os números mudam: some o movimento
  mais velho que 180 dias e entra o que só tem casamento provável.
- **Provável listado, no fim.** Linha com título provável vem com `forca = "provavel"`,
  `criterio` preenchido e o título provável em `titulo` (conta a pagar na saída, a receber
  na entrada). Ela vai para o fim da lista. Para o agente: "talvez já lançado, conferir o
  título X" — não dizer que falta lançar.
- **Campo novo `palpite`** (objeto; `null` nos outros tipos):
  - `natureza` — `fornecedor`, `imposto`, `tarifa`, `divida`...
  - `categoria_sugerida` e `categoria_sugerida_peso` (0 a 100, pode ser `null`)
  - `prioridade` — `alta`, `media`, `baixa`
  - `recorrente` (bool)
  - `na_lista_do_financeiro` (bool) — está na lista "Lançar no Tiny" do Financeiro
    (`/contas_pagar/lancar-no-tiny`): saída, natureza operacional, sem IOF, desde 01/10/2026.
    Só a saída pode ser `true`.
- Sem o gold (dbt não montou), os dois tipos vêm vazios, sem erro.

## O que mudou em `GET /financeiro/conciliacao/resumo` (só diretoria)

- `gold_em` — quando o dbt rodou por último (`null` se nunca). O gold é montado 3× ao dia:
  movimento mais novo que isso só aparece no build seguinte. Vale dizer a hora junto do
  número ("dado do dbt das 12h").
- `pendencias.saida_sem_titulo_na_lista_do_financeiro` — `quantidade` e `valor` das saídas
  sem título que já estão na lista do Financeiro. O resto da saída sem título é da
  diretoria resolver (dívida, tarifa, IOF, anterior a 01/10).

Fora da diretoria nenhum dos dois vem, como os próprios tipos.

## O que a skill deve fazer

- "Quanto saiu sem conta no Tiny?": dizer o total de `saida_sem_titulo`, quanto disso está
  na lista do Financeiro, e a hora de `gold_em`.
- Na lista: contraparte, valor, natureza e categoria sugerida com o peso ("Material de
  escritório, 80%"). Marcar "recorrente" e "na lista do Financeiro" quando for o caso.
