# Entregas 5, 10 e 11 do plano 2 (16/12/2026)

Origem: `2026-12-15-plano-sistema-open-finance.md`, seção 3. São as três entregas que não
dependem de resposta do Erick. O desenho foi delegado ("pode começar as coisas que você
consegue fazer sem respostas minhas", 16/12). Escolhas de desenho marcadas
**[decisão do Claude]**.

Ordem de execução: 11 → 5 → 10. A 11 e a 5 mexem nos mesmos arquivos (a 11 move a
Conciliação de pasta), e a 10 é independente.

## Entrega 11 — Limpeza da Conciliação

**Por quê.** A Conciliação virou página própria em 15/12, mas os componentes ficaram em
`pages/financeiro/`. O filtro de banco é uma lista fixa, e a "Nota sem título" usa uma
regex diferente da Inadimplência. Por isso, uma nota citada como "Referente NF452"
aparece como sem título na Conciliação, mas a Inadimplência acha essa mesma nota.

1. **Mover para `frontend/src/pages/conciliacao/`**: `AbaConciliacao.tsx` (+ test),
   `BaixarNoTiny.tsx` (+ test), `BaixadosPeloDataCore.tsx` (+ test),
   `SerieDaQualidade.tsx`, `qualidadeDaConciliacao.ts` (+ test). Antes de mover cada
   arquivo, conferir com grep se mais alguém o importa. Quem continua importado pelo
   Gerenciamento fica onde está. Os nomes não mudam **[decisão do Claude: menos churn]**.
   Usar `git mv` para manter o histórico.
2. **Lista de bancos vinda da API.** `GET /financeiro/conciliacao/resumo` ganha
   `bancos: string[]` para todos os papéis: os nomes dos bancos escolhidos
   (`operacao.itens_escolhidos`, distintos, em ordem alfabética). Nome de banco não é
   gestão. O filtro do front usa essa lista, e a constante `BANCOS` sai.
3. **Uma regra para a nota citada no histórico**, a mesma de `nota_do_historico`
   (`app/core/inadimplencia.py`):
   - RPS citado: `\mRPS\s*n?[º°o]?\s*(\d+)`, sem diferenciar maiúsculas, em qualquer
     ponto do histórico.
   - NF-e citada: `\mNF\s*n?[º°o]?\s*(\d+)`, sem diferenciar maiúsculas, procurada **só
     no texto antes do primeiro "RPS"**. Em "RPS nº 4089 - Referente a NF 384", o 384 é
     o número da NFS-e, não de uma NF-e (o mesmo caso que `_RPS_COM_NFSE` trata).
   - Zeros à esquerda saem dos dois lados, como hoje.
   - A regra mora num lugar só no backend: um fragmento SQL em `app/core/` com um
     comentário apontando para `nota_do_historico`. Um teste passa os mesmos exemplos
     pela função Python e pelo SQL e confere que dão o mesmo resultado: "Ref. a NF nº
     000123", "Referente NF452", "NF 7751", "RPS nº 004089 - Referente a NF 384", "nf
     nº 12", "NFS-e 99" (este não cita NF-e).
   - **Medir antes e depois** a contagem de "Nota sem título" em produção (leitura). O
     número deve cair. Registrar os dois números no relatório final.

## Entrega 5 — Uma régua para "sem conta no Tiny"

**Por quê.** Hoje a diretoria vê dois números para a mesma pergunta. "Saída sem título",
na Conciliação, é qualquer movimento sem nenhum casamento, sem corte de data. A aba
Caixa usa o `gold.banco_sem_tiny`, que tira só o casamento forte, olha 180 dias e já
traz natureza, categoria sugerida e prioridade. O plano propõe adotar a régua do gold.

**Muda (backend, `financeiro_conciliacao.py`):**

- `entrada_sem_titulo` e `saida_sem_titulo` passam a ler `gold.banco_sem_tiny`
  (`lado = 'receber'` / `'pagar'`) com **JOIN em `mov`** pelo `transacao_id`. O JOIN
  mantém o universo da conciliação (itens escolhidos, movimento externo) e os campos de
  filtro (`m_banco`, `m_data`, busca) funcionando como hoje
  **[decisão do Claude]**. `_movimento_sem_titulo` sai.
- Linha com casamento provável no gold: `forca = 'provavel'`, `criterio =
  casamento_provavel_criterio`, e o título provável nos campos `t_*` (de
  `tiny.contas_pagar` ou `tiny.contas_receber`, conforme o lado). Assim a lista reusa o
  "possível pagamento em cor" que já existe: o provável vai para o fim, amarelo,
  rotulado "talvez já lançado" **[decisão do Claude]**.
- O item ganha um campo `palpite` (só nesses dois tipos, que já são só da diretoria):
  `natureza`, `categoria_sugerida`, `categoria_sugerida_peso`, `prioridade`,
  `recorrente`, `na_lista_do_financeiro` (bool). O nome continua `palpite` porque tudo
  isso é palpite do gold. Nos outros tipos, `palpite = null`.
- `na_lista_do_financeiro` usa **a mesma condição** da lista "Lançar no Tiny"
  (`lancar_no_tiny.py`: lado pagar, `NATUREZAS_DA_LISTA`, sem IOF, `data >=
  INICIO_DA_LISTA`). A condição vira uma constante SQL exportada de `lancar_no_tiny.py`
  e usada pelos dois. Ela não é reescrita.
- `resumo` (só diretoria) ganha:
  - o extra `saida_sem_titulo_na_lista_do_financeiro` (quantidade e valor);
  - `gold_em`, o `dbt_em` do `app/core/gold.py`. O gold é montado 3× ao dia, então o
    movimento mais novo que o último build só aparece no seguinte.
- Gold ausente (`_existe` falso): os dois tipos vêm vazios, sem erro. É o padrão do
  `app/core/gold.py`.

**Muda (frontend, Conciliação):**

- O card "Sem título" (entrada + saída) ganha uma linha de régua: "Sem conta firme no
  Tiny, últimos 180 dias · dado do dbt de {hora}". O cabeçalho da lista de saídas diz
  "N delas estão na lista Lançar no Tiny do Financeiro".
- Na linha da pendência desses dois tipos, abaixo do movimento: natureza · categoria
  sugerida (peso %) · prioridade, com selo "recorrente" quando for o caso e selo "na
  lista do Financeiro" quando for o caso. A linha provável mostra o título provável, como
  já acontece em "A receber em aberto".
- Tipos novos em `services/conciliacao.ts`.

**Quem vê.** Só a diretoria, como hoje (`TIPOS_DA_DIRETORIA`). O financeiro já tem a
lista dele em Contas a Pagar, e nada muda para ele.

**Agente (Midas).** A rota já está no agente. A resposta ganha campos, mas nada sai.
Escrever o recado `docs/para-o-hsos/2026-12-16-sem-titulo-pelo-gold.md` e **não**
mandar agora: os recados se acumulam até o fim (Erick, 15/12).

**Antes de trocar:** contar em produção (leitura) quantos itens e quanto valor tem cada
lista hoje e depois. Registrar no relatório final as duas contagens, separando "saiu por
ser mais velho que 180 dias" de "entrou por ter casamento só provável".

## Entrega 10 — Uso da fila de cobrança

**Por quê.** A medida de sucesso da onda 1.1 ("Cobrar hoje") nunca ganhou tela. Medido
em 16/12: em 12 semanas houve 2 eventos `contato`, e 157 das 158 cobranças abertas nunca
tiveram contato registrado. O indicador existe para mostrar isso a quem cobra e a quem
gere.

**Backend.** `GET /inadimplencia/uso-da-cobranca?semanas=12` (1–52), com `FINANCEIRO`,
o mesmo papel da Inadimplência. Fica **fora** do agente por enquanto, para não abrir
trabalho no HS.OS **[decisão do Claude]**. Resposta:

```
hoje:    { abertas, nunca_contatadas, sem_contato_7_dias }   # ciclos com encerrado_em nulo
semanas: [ { semana (segunda-feira, SP), parcial (bool), contatos, empresas_contatadas,
             promessas } ]
```

- `contatos`: eventos `tipo = 'contato'` por `ocorrido_em` no fuso de SP. Evento
  `sistema` e `observacao` não contam.
- `empresas_contatadas`: empresas distintas (pelo ciclo) com algum contato na semana.
- `promessas`: eventos de contato com `promessa_data` preenchida.
- Semanas alinhadas à segunda-feira, com as N mais recentes completas mais a corrente
  (`parcial = true`). Semana sem evento vem com zero (a tela não deduz ausência).
- `sem_contato_7_dias`: ciclo aberto com `ultimo_contato_em` mais velho que 7 dias. Os
  nunca contatados ficam fora dessa conta, para cada ciclo cair num grupo só.

**Frontend.** Na Inadimplência › Indicadores, um bloco "Uso da fila de cobrança" no fim
da aba: 3 KpiCards (cobranças abertas sem nenhum contato, sem contato há mais de 7 dias,
contatos nesta semana) e um gráfico de barras com contatos por semana (a semana parcial
diferenciada e marcada "(até agora)"). Usar o padrão de gráfico da aba (`chartTheme`,
`useTemaDoGrafico`). O bloco **não** segue os filtros de período da aba, e o subtítulo
diz isso **[decisão do Claude]**: os filtros são de taxa de inadimplência, outra
pergunta.

## Fora do escopo

Entregas 4 e 9 e os dois itens "fora da ordem" (dependem do Erick). Os minors do
apêndice, exceto os dois que a entrega 11 fecha (regex e lista de bancos).

## Testes e entrega

Testes do backend (Postgres de teste) para: a regra da nota (paridade com
`nota_do_historico`), `bancos` no resumo, sem título pelo gold (provável marcado,
`na_lista_do_financeiro`, gold ausente → vazio, financeiro → 403), `uso-da-cobranca`
(semanas com zero, parcial, os três números de hoje). Testes do frontend para o filtro de
banco vindo do resumo, o palpite na linha e o bloco novo dos Indicadores. Depois: merge na
`main`, varredura, push e deploy de `datacore-api` e `datacore-sistema`. Sem migration e
sem dbt.
