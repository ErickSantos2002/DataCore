# Aba "Custos e dívida" — a entrega 5 na tela

A entrega 5 (10/12/2026) pôs no gold o custo bancário, os cartões, a dívida e os
investimentos, só para o Midas. Este é o passo seguinte da regra "Midas primeiro": levar o
mesmo dado para o Gerenciamento Financeiro, para o Erick e o Nicholson conferirem o que o
Midas diz. Desenho delegado (memória `feedback-desenho-delegado`): toda escolha abaixo é
**decisão do Claude**.

## Decisões

- **Uma aba nova, "Custos e dívida"**, depois de "Caixa", só diretoria (a página toda já é
  só diretoria). Nome curto que diz o que tem; "patrimônio" seria enganoso (não há imóvel,
  estoque, etc.).
- **Quatro rotas de leitura**, prefixo `/financeiro/custos`, `DIRETORIA_IDS`, também em
  `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` (o Midas lê o mesmo que a tela; aparecem sozinhas em
  `/agente/capacidades`):
  - `GET /bancario` ← `gold.custo_bancario_mensal`
  - `GET /cartoes` ← `gold.cartao_posicao` + `gold.cartao_gastos_mensal`
  - `GET /divida` ← `gold.divida_posicao`
  - `GET /investimentos` ← `gold.investimentos_posicao` + `gold.investimentos_diario`
- Mesmo padrão de `app/core/caixa.py`: módulo `app/core/custos.py` com modelos pydantic e
  funções; tabela do gold ausente → lista vazia (200), nunca erro; toda resposta traz
  `dbt_em`. Reaproveitar `_existe`/`_dbt_em` (mover para um lugar comum ou importar de
  `caixa`, sem copiar).
- Sem migration, sem escrita, sem filtro de data na API (as tabelas são pequenas: ≤ 13
  meses × poucos tipos/cartões; a tela recorta).

## O que a aba mostra (de cima para baixo)

1. **Faixa de números** (4 cartões): investimentos (soma do saldo), dívida de giro pelo
   extrato (soma do `saldo` das linhas `extrato_giro`, com "estimado"), cartões (usado /
   limite somados) e custo bancário dos últimos 12 meses fechados.
2. **Dívida** — tabela por linha: origem (rótulo legível: "Banco (Pluggy)", "Parcelamento no
   Tiny", "Giro pelo extrato"), credor, descrição, saldo, parcela, restantes, próximo e
   último vencimento. Selos: "estimado" e "também no Tiny" (`sobrepoe_tiny`). Aviso fixo
   acima da tabela: "Não some as linhas: o mesmo contrato pode aparecer no Tiny e no
   extrato." `proximo_vencimento` no passado em linha do Tiny ganha dica "parcela paga no
   banco e não baixada no Tiny?" — não vermelho de atraso.
3. **Cartões** — um cartão por linha (banco, nome, limite, usado, barra de % usado,
   vencimento da fatura) e, embaixo, gastos dos últimos 6 meses por cartão (tabela mês ×
   cartão, com total) e as 5 maiores categorias do mês mais recente completo, com o maior
   estabelecimento.
4. **Custo bancário** — tabela mês (12 mais recentes) × tipo (`tarifa_conta`,
   `tarifa_cartao`, `juros`, `iof`, `iof_cartao`, com rótulos legíveis) + total, e o total
   dos 12 meses por banco. Nota: "pagamento de fatura não é custo; está em Cartões".
5. **Investimentos** — tabela (banco, nome/subtipo, emissor, saldo, taxa como "103% CDI",
   vencimento, posição em DD/MM). Histórico diário: só aparece um mini-gráfico de linha
   quando houver ≥ 7 datas; antes disso, a frase "histórico começa em 10/12/2026".

- Rodapé com "Atualizado pelo dbt em DD/MM HH:MM" (`dbt_em`), como a aba Caixa.
- Componentes, formatação de moeda/data e estilo: os da aba Caixa (`AbaCaixa.tsx`,
  `caixa.ts`); gráfico pelo mesmo padrão da Visão Geral. Cada bloco num componente próprio
  em `frontend/src/pages/financeiro/`.
- Carregamento independente por bloco (uma rota falhando não derruba as outras).

## Fora

- Correção da classificação do pagamento de fatura do Bradesco no caixa/DRE pelo banco
  (outra frente, na origem).
- Edição, metas de custo, alertas novos.
- Envio por mensagem (é do HS.OS).

## Publicação

`datacore-api` e `datacore-sistema`. Depende de o `datacore-dbt` com a entrega 5 estar
publicado — sem ele, a aba mostra os blocos vazios ("ainda sem dados do dbt").
