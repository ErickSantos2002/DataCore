# Aba Caixa — Parte 1: caixa projetado e alertas (onda 2)

Data: 09/12/2026 · Plano-mãe: `2026-12-08-plano-sistema-open-finance.md` (onda 2)

## Por quê

O Midas já responde sobre caixa, semana e mês pelo banco a partir das tabelas gold das 5
frentes do Open Finance, mas ninguém confere esses números sem SQL. A onda 2 dá ao Erick e
ao Nicholson uma aba de gestão para **ver** o que o Midas diz.

O Erick não tinha a pergunta de cabeça; a ordem proposta pelo Claude e aceita por ele
(09/12) é a de três perguntas, nesta ordem:

1. **"Vai faltar dinheiro nas próximas semanas?"** — caixa projetado (topo da aba).
2. **"Tem alguma saída estranha?"** — alertas de saída.
3. **"O mês está fechando como o Tiny diz?"** — mês pelo banco × DRE.

A onda é dividida em duas entregas. **Esta é a Parte 1** (perguntas 1 e 2, "para
decidir"). A Parte 2 ("para conferir": pergunta 3, semana pelo banco, Balancete pelo
banco) vem numa série própria e entra na mesma aba.

Números de 09/12, para calibrar o que a tela mostra: saldo lido R$ 287 mil (Bradesco,
Itaú, Santander; Santander parado desde 07/12), piso sugerido R$ 593 mil, semana atual
fechando em R$ 583 mil (pessimista R$ 557 mil) — `semana_abaixo_do_piso = 0`, ou seja, a
semana atual já é a primeira abaixo do piso. 18 alertas (7 altos, 11 médios).

## Decisões do Erick (09/12/2026)

- Ordem das perguntas acima; caixa no topo.
- Duas entregas: Parte 1 = caixa projetado + alertas.
- **Aba nova "Caixa" no Gerenciamento Financeiro** (abordagem A).

## Abordagens consideradas

- **A. Aba nova "Caixa" (escolhida).** Restrita como a página (`/financeiro`, ids 1, 3, 4);
  não mexe nas 8 abas existentes; a Parte 2 entra na mesma aba.
- **B. Caixa no topo da Visão Geral.** Visível sem clicar, mas mistura caixa com
  faturamento/meta e não acomoda a Parte 2.
- **C. Resumo na Visão Geral + aba Caixa.** Duas telas para manter; o resumo pode vir
  depois se sentirem falta.

## Acesso

- Aba e rotas só `DIRETORIA_IDS` (1, 3, 4), como o resto do Gerenciamento Financeiro.
- Rotas **liberadas ao token de agente** (o Midas lê o mesmo que a tela): entram em
  `QUEM_PASSA_NAS_ROTAS_DO_AGENTE` com `DIRETORIA_IDS`; recado ao HS.OS em
  `docs/para-o-hsos/`.

## API

Rotas de leitura sobre o gold, sem regra nova de negócio (a conta já está no dbt):

- `GET /financeiro/caixa/projecao` — a linha de `gold.caixa_saldo_inicial` (saldo, lido
  em, motivo quando nulo, bancos somados, piso, semanas de extrato) e as 13 linhas de
  `gold.caixa_semanal` com o que a tela usa: semana, início/fim, entrada e saída totais,
  saldo projetado (provável = `saldo_projetado`, pessimista =
  `saldo_projetado_conservador`, o mesmo que o `semana_abaixo_do_piso` usa), fluxo
  acumulado (provável e pessimista), confiança, `semana_abaixo_do_piso`. Mais:
  - `bancos`: cada item escolhido com o nome e a última leitura da Pluggy
    (`atualizado_na_pluggy`), para a tela marcar o que não foi lido hoje;
  - `dbt_em`: fim da última execução com sucesso de `dbt_build` em
    `operacao.execucoes_job` (é quando o gold foi montado).
- `GET /financeiro/caixa/alertas` — as linhas de `gold.saidas_fora_do_padrao`, alta antes
  de média, mais recente primeiro: tipo, gravidade, data, valor, contraparte, banco,
  natureza, a frase pronta (`explicacao`), se tem conta no Tiny.

Sem gold (tabela vazia ou ausente) → resposta vazia coerente, não 500.

## A aba

```
Caixa                              dados montados às HH:MM de DD/MM
┌ Saldo hoje R$ 287 mil · lido 07/12 13:53 · Bradesco, Itaú, Santander
│ Mínimo sugerido R$ 593 mil (mediana da saída de 4 semanas)
│ ⚠ Esta semana já fica abaixo do mínimo no cenário pessimista
│ ⚠ Santander sem leitura desde 07/12 — saldo incompleto
└ [gráfico 13 semanas: saldo provável × pessimista × linha do mínimo]
  [tabela recolhível: semana · entra · sai · saldo provável · pessimista · confiança]

Alertas de saída                          7 altos · 11 médios
 ALTA  30/11  R$ 5.000  PIX para pessoa física, fora da folha   Bradesco
 ...  (frase pronta inteira na linha; filtro por gravidade)
```

- **Topo, em números grandes:** saldo de hoje e mínimo sugerido. Saldo nulo mostra o
  motivo (`saldo_motivo`) no lugar do número.
- **Aviso da semana abaixo do mínimo:** "Esta semana" (0), "Semana de DD/MM" (n > 0), nada
  se nulo. Fica no topo, porque é a resposta à pergunta 1.
- **Leitura por banco.** *(Decisão do Claude, depois da revisão.)* O gold zera o saldo
  quando um banco passa de 3 dias sem leitura — então avisar só a partir de 3 dias seria
  redundante com o saldo nulo. A tela mostra, sob o saldo, cada banco com a data da
  leitura e destaca o que **não foi lido hoje** ("Santander lido em 07/12"), antes de o
  saldo sumir.
- **Saldo nulo.** *(Decisão do Claude.)* Saldo, saldo projetado e semana abaixo do mínimo
  ficam nulos juntos. Em vez de gráfico vazio, a aba mostra o **motivo** no lugar do
  saldo, explica que sem saldo não dá para dizer se fura o mínimo, e o gráfico passa a
  mostrar o **fluxo acumulado** das 13 semanas (provável e pessimista, sem a linha do
  mínimo) — a direção do caixa continua visível. Com o Santander parado desde 07/12,
  esse deve ser o estado da aba a partir de 10/12 até reconectarem.
- **Gráfico** das 13 semanas: duas linhas (provável e pessimista) e a linha horizontal do
  mínimo. Segue o padrão de gráficos da Visão Geral (recharts) e a skill de visualização
  do repo.
- **Tabela das semanas**, recolhida, para quem quer o número exato.
- **Alertas:** lista com gravidade, data, valor, contraparte, banco e a frase pronta;
  filtro "todas / só altas". Vazia → "Nenhuma saída fora do padrão."
- Falha de rede é `Alert variant="danger"` no fluxo da página (regra do frontend).

## Fora de escopo (Parte 1)

- Mês pelo banco × DRE, semana pelo banco, Balancete pelo banco — Parte 2.
- Link do alerta para o extrato na aba Bancos — só se a aba Bancos já aceitar busca
  inicial sem refatoração (decisão do construtor); senão fica para a Parte 2.
- Editar piso, marcar alerta como visto, qualquer escrita.
- Mexer na conta do caixa projetado ou dos alertas (é do dbt).

## Medida de sucesso

Erick e Nicholson respondem "vai faltar dinheiro?" e "tem saída estranha?" abrindo a aba,
sem perguntar ao Midas nem pedir SQL.

## Entrega

Sem migration. Deploy `datacore-api` e `datacore-sistema`. Recado do HS.OS com as rotas
novas.
