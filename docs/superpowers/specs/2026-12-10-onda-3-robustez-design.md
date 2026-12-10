# Onda 3, resto — robustez do Open Finance

Fecha a onda 3 do plano `2026-12-08-plano-sistema-open-finance.md` (a parte de reconexão
de banco já está no ar desde 09/12). Desenho delegado pelo Erick: as escolhas abaixo são
**decisão do Claude**, tomadas a partir de um levantamento no banco em 10/12/2026.

Regra de corte: entra o que dá número errado **hoje** ou trava a atualização; o que é só
latente entra quando a correção é de uma linha e não espalha risco. O resto vai para a
lista "Fora" com o motivo.

## Entrega A — o dbt não para por um erro de digitação (analytics + deploy)

**A1. Data futura vira aviso; data absurda continua travando.**
Em 09/12, uma liquidação digitada com data de amanhã fez o teste
`regra_datas_nao_sao_futuras` (severity error) pular 23 modelos (vendas, DRE, caixa,
banco_sem_tiny, saídas fora do padrão, semana pelo banco, snapshots) em 4 builds
seguidos. A aba Caixa ficou com saldo novo e projeção velha.
- O teste atual passa a `severity: warn`.
- Teste novo `regra_datas_futuras_absurdas` (error): data maior que hoje + 30 dias
  (o erro de ano, tipo 2062, que envenena série temporal).
- Macro `hoje_sp()` = `(now() AT TIME ZONE 'America/Sao_Paulo')::date`, usada nos dois.

**A2. Aviso com nome.** `registrar_execucao_dbt` passa a gravar em `contagens` a lista
dos nós que deram aviso (`nos_com_aviso`). O Histórico de Importações mostra os nomes ao
passar o mouse sobre "N avisos". Sem isso, um aviso novo some entre os 9 de todo dia.

**A3. Tarifa do Santander classificada como imposto.** 247 débitos "TARIFA MANUTENCAO
TIT VENCIDO" (R$ 6,1 mil em 12 meses) chegam da Pluggy com categoria IOF e caem em
impostos. Regra nova no seed, antes das de categoria: descrição `TARIFA %` → `tarifa`.
A regra de natureza existe também em `backend/app/core/conciliacao_sql.py`
(`NATUREZA_DO_MOVIMENTO`): as duas mudam juntas.

**A4. Duplicidade falsa.** Os 3 alertas de duplicidade de hoje (gravidade alta,
R$ 5,6 mil) são uma corretora que emite dois boletos iguais no mesmo dia todo mês há 11
meses. Regra: o par não é duplicidade quando a mesma (chave, valor) já teve 2+ saídas no
mesmo dia em 2+ meses anteriores. Risco aceito: um pagamento em dobro real de quem já
paga em par deixa de ser apontado.

**A5. Razão com vírgula.** 9 dos 18 alertas dizem "9.0×": formatar com vírgula. E
`current_date` do modelo vira `hoje_sp()`.

**A6. Classificação 50× mais rápida.** `stg_movimentos_classificados` leva 210 s porque o
planner reavalia a view `stg_movimentos_banco` (LATERAL sobre o seed) para cada linha.
`stg_movimentos_banco` passa a tabela. O extrato é pequeno (~5 mil movimentos/ano):
incremental não vale.

**A7. Testes que provam alguma coisa.**
- Duplicidade: o relacionado tem de ser anterior, da mesma chave, mesmo valor, ≤ 7 dias.
- Semana pelo banco: a variação confere contra `operacao.pluggy_transacoes` cru (hoje
  confere contra a mesma fonte do modelo e fecha por construção).
- Repartição do forte: por movimento, a soma das partes = valor do movimento, nenhuma
  parte negativa.

**A8. Preventivos de uma linha** (não acontecem hoje): peso da repartição com
`greatest(valor_titulo, 0)`; `provavel_valor` com `max` em vez de `sum`; situação nula
não some de `stg_contraparte_categoria` (`coalesce`).

## Entrega B — fila do dia (backend)

**B1.** A fila leva ~0,8 s por subconsultas correlatas (uma delas avaliada 4 vezes).
Troca por uma CTE agregada por empresa (motivo, fone, e-mail). Mesma saída; os testes de
`test_inadimplencia_fila.py` não mudam.
**B2.** Nome da empresa: o mais novo **não vazio**, em aberto primeiro (hoje pode vir
vazio se o título aberto mais novo não tiver nome).

## Entrega C — aba Caixa (frontend)

- "Confiança" mostra Alta/Média/Baixa, não o texto cru (`media`).
- Contagem de alertas conta `media` explicitamente, não "tudo que não é alta".
- Mês sem resultado vira lacuna no gráfico (`null`), não zero.

## Fora (com motivo)

- **DCTFWeb sem casamento em "impostos":** sem o título não há como separar DCTFWeb de
  outro DARF pago por PIX à Receita; a correção exigiria adivinhar. Fica como está.
- **Raiz da Receita no seed:** hoje os 81 pagamentos à Receita já saem como imposto.
- **Acento na descrição, recorrência genérica, reembolso a sócio, estorno como
  recebimento:** zero casos hoje; a primeira exigiria mudar a regra em dois lugares.
- **Consulta 2 do HS.OS e semana 0 × calendário:** só acontecem com sincronização manual
  depois das 18 h seguida de build; vai como nota no recado do HS.OS se surgir.
- **Estilo** (ternários da AbaCaixa, 3 formatadores de mês, tabela de 10 colunas que já
  rola): não muda comportamento.

## Publicação

dbt (A) → `datacore-dbt` + build completo em prod; mudou `deploy/`? Não. Backend (B, A2
não toca a API) → `datacore-api`. Frontend (A2, C) → `datacore-sistema`. Sem migration.
