# Caixa projetado com saldo real (Open Finance, frente 1 da entrega 4)

Criado em 08/12/2026. Série: `2026-12-07-base-bancaria-aba-bancos-design.md` (1),
`2026-12-07-conciliacao-design.md` (2), `2026-12-08-cobranca-pela-conciliacao-design.md` (3).

## Por quê

O Midas (agente CFO do HS.OS) responde "vamos ter caixa?" lendo a `gold.caixa_semanal`,
que entrega só o **fluxo** das 13 semanas: o saldo bancário não chegava ao DataCore, e a
skill `caixa-projetado` pede o saldo a quem pergunta. Desde a entrega 1 o saldo real dos
três bancos está no DataCore; desde a 2, a conciliação sabe o que já foi pago.

Somar o saldo ao fluxo como ele está hoje conta dinheiro duas vezes: os títulos a receber
pagos no banco e ainda abertos no Tiny (120, R$ 328 mil em 08/12) já estão no saldo e o
projetado ainda espera recebê-los; do lado do a pagar, o projetado usa o chute "vencido há
mais de 7 dias provavelmente foi pago", que a conciliação agora responde de verdade.

## A série combinada em 08/12/2026 (o Erick aceitou todas, nesta ordem)

1. **Caixa projetado com saldo real** — este documento.
2. Pago no banco sem conta lançada no Tiny (pendência do financeiro; ataca os 31 dias de
   atraso do lançamento).
3. O mês pelo banco (Balancete pelo regime de caixa).
4. Saídas fora do padrão.
5. Resumo de segunda-feira e cobrança do dia (o grosso é do lado do Midas).

Cada frente tem brainstorming, spec e plano próprios.

## Objetivo

A `gold.caixa_semanal` passa a entregar, pronto para o Midas, o saldo de hoje, o saldo
projetado semana a semana (normal e pessimista), um piso de caixa sugerido pelo histórico
e a semana em que o pessimista fura o piso. A pergunta "vamos ter caixa?" vira veredito
com número, sem ninguém informar saldo.

## Decisões do Erick (08/12/2026)

- **Abordagem B** (escolhida entre três):
  - A. tudo no dbt, com a regra do disponível reescrita em SQL — descartada: a regra
    passaria a morar em dois lugares (Python da aba Bancos e SQL do dbt), e um dia a tela
    e o Midas mostrariam saldos diferentes;
  - **B. o Python grava o disponível na foto diária do saldo; o dbt só lê** — escolhida;
  - C. rota na API somando na hora — descartada: o Midas consulta o banco direto, não a
    API, e o resultado não ficaria guardado.
- **O piso é sugerido pelo histórico**, não fixado por eles. A proposta abaixo pareceu
  razoável ao Erick ("se aparecer algo mais eu falo").

## Como funciona

### 1. Disponível gravado na foto diária (backend)

`operacao.pluggy_saldos_diarios` ganha a coluna `disponivel numeric` (migration nova). A
sincronização da Pluggy, ao gravar a foto do dia, grava também o disponível da conta pela
**mesma** função `app.core.bancos.disponivel` que a aba Bancos usa (Santander = saldo +
aplicação automática; Itaú e Bradesco = só o saldo; outro banco = nulo). Fotos antigas
ficam com `disponivel` nulo — não reconstruir.

Escolhida a conta: só as contas `BANK` dos itens escolhidos (um item por banco, o mesmo
`_ITENS_ESCOLHIDOS` da conciliação). Cartão nunca entra no disponível.

### 2. Saldo de partida (dbt)

Modelo novo `gold.caixa_saldo_inicial` (uma linha): a soma do `disponivel` da foto mais
recente de cada conta escolhida, `saldo_lido_em` (o `lido_em` mais antigo entre as fotos
somadas), `bancos_somados` e `bancos_sem_saldo` (texto, para a resposta citar).

- **Saldo velho não vale:** o frescor é medido como na aba Bancos, por
  `pluggy_itens.atualizado_na_pluggy` do item escolhido — **não** pela data da foto, que
  é regravada a cada sincronização mesmo com o item em erro e saldo antigo. Se algum banco
  escolhido tem `atualizado_na_pluggy` com mais de 3 dias (ou nenhuma foto com
  `disponivel`), o saldo inicial é **nulo** e `saldo_motivo` diz qual banco está parado.
  `saldo_lido_em` = o `atualizado_na_pluggy` mais antigo entre os bancos somados. Mesmo
  frescor da cobrança (3 dias). Na dúvida, nulo — saldo errado é pior que nenhum (regra da
  entrega 1). Com saldo nulo, a `caixa_semanal` continua entregando o fluxo como hoje e o
  Midas volta a pedir o saldo.
- **A projeção começa no dia seguinte ao do saldo** (chamada nossa, revisão de 08/12): o
  saldo já contém o que entrou e saiu no dia dele. `caixa_saldo_inicial.inicio_projecao`
  = dia do `saldo_lido_em` (fuso de São Paulo) + 1; com saldo nulo, `current_date`, como
  hoje. A `caixa_semanal` chama o macro com essa data. Assim o build da tarde (saldo do
  dia) projeta de amanhã, e o das 05:00 (saldo de ontem) projeta de hoje — sem dia dobrado
  nem dia perdido.

### 3. Sem dupla contagem (macro `caixa_projetado`)

O macro ganha o parâmetro `pela_conciliacao` (padrão `false`). A `caixa_semanal` chama com
`true`; o `caixa_semanal_backtest` continua `false` — a conciliação só sabe o presente, e
usá-la em datas passadas vazaria o futuro para o teste.

Com `true`:

- **A receber:** título com casamento `forte` (rodada com até 3 dias) sai do conjunto "em
  aberto" da data de referência — some da `entrada_a_vencer`, da `entrada_a_vencer_esperada`
  e da `entrada_vencida_esperada`. É a mesma regra da cobrança (entrega 3). Casamento
  `provavel` não muda nada.
- **A pagar:** conta com casamento `forte` sai da saída **conhecida** (em aberto e
  vencido), mas **continua descontando o ritmo** da sua chave e semana — o pagamento
  aconteceu de fato, então aquela parte do ritmo já foi coberta. Se ela saísse também do
  desconto, o ritmo subiria no mesmo valor e a saída voltaria pelo estimado (efeito nulo).
  Chamada nossa, revisão de 08/12. Para o que **não** casou, a regra dos 7 dias continua como está.
- **Chamada nossa — força do lado do a pagar:** só `forte` tira a conta da saída. O erro
  seguro no a pagar é o pessimista (deixar a saída); tirar uma conta que ainda não foi paga
  faria o caixa parecer folgado.
- Colunas novas para a resposta citar: `entrada_ja_recebida_no_banco` e
  `saida_ja_paga_no_banco` (o que saiu da projeção por isto, semana 0).

### 4. Saldo projetado e piso (`caixa_semanal`)

Colunas novas, repetidas em toda linha quando são da tabela inteira:

| coluna | o que é |
|---|---|
| `saldo_inicial` | o de `gold.caixa_saldo_inicial` (nulo se velho) |
| `saldo_lido_em`, `saldo_motivo` | de quando é o saldo; por que está nulo |
| `saldo_projetado` | `saldo_inicial + fluxo_acumulado` |
| `saldo_projetado_conservador` | `saldo_inicial + fluxo_acumulado_conservador` |
| `piso_sugerido` | ver abaixo |
| `semana_abaixo_do_piso` | a primeira semana em que `saldo_projetado_conservador < piso_sugerido` (nula se nenhuma) |

**Piso sugerido** (proposta aceita): a **mediana** da saída do banco em 4 semanas
seguidas, nas últimas 26 semanas do extrato. Saída = `valor_caixa < 0` das contas `BANK`
dos itens escolhidos, classes `externo` e `fatura_cartao`. **Fora:** `interno`
(transferência entre contas nossas), `aplicacao`, `socio` (retirada é decisão, não
obrigação). A mediana impede que um mês de importação infle o piso. Medido em 08/12:
≈ R$ 611 mil (mínimo 35 mil, máximo 958 mil nas janelas de 4 semanas).

Com menos de 8 semanas de extrato, o piso é nulo.

### 5. Saldo do dia, não de ontem

Nada a mudar: o `datacore-dbt.timer` já roda às 05:00, 17:45 e 20:15 UTC, e o build das
17:45 UTC (14:45 de Brasília) pega a sincronização da Pluggy (15:30 UTC) e a conciliação
(16:15 UTC) do dia. `deploy/` fica fora desta frente.

### 6. Midas (HS.OS — outra sessão)

Não edito o HS.OS daqui. Entrego à sessão de lá uma especificação: a skill
`caixa-projetado` passa a usar `saldo_inicial`/`saldo_projetado_conservador`/
`piso_sugerido`/`semana_abaixo_do_piso`, só pede saldo quando `saldo_inicial` é nulo
(citando `saldo_motivo`), cita `entrada_ja_recebida_no_banco` e `saida_ja_paga_no_banco`
em uma linha, e sugere o piso como sugestão ("pelo histórico, um colchão de ~4 semanas de
saída é R$ X"). Arquivo: `docs/para-o-hsos/2026-12-08-caixa-com-saldo-real.md` neste repo.

## Fora desta frente

- Tela do caixa projetado no DataCore (o consumidor é o Midas).
- Mudar o ritmo de pagamento/recebimento ou o backtest.
- As frentes 2 a 5.
- Contas e bancos que não são Santander, Itaú e Bradesco.

## O que não pode acontecer

- **Saldo errado com cara de certo.** Banco parado há mais de 3 dias → saldo nulo, nunca
  um total parcial apresentado como total.
- **Contar duas vezes.** O que já está no saldo (recebido ou pago no banco) não pode estar
  também no fluxo.
- **Backtest contaminado.** A conciliação não entra nas datas passadas.
- **Caixa folgado por engano.** No a pagar, na dúvida a saída fica.
- **Dado de gestão para quem não é da diretoria.** A `gold.caixa_semanal` é lida só pelo
  Midas da diretoria; nada desta frente vai para rota do papel `financeiro`.

## O que fica com quem constrói

- Como encaixar `pela_conciliacao` no macro (CTEs de "em aberto" do a receber e do a pagar).
- Fontes novas no `sources.yml` (`operacao.pluggy_saldos_diarios`, `pluggy_contas`,
  `pluggy_itens`, `pluggy_transacoes`, `conciliacao_*`) e testes dbt (`not_null` onde
  couber, saldo inicial nulo quando velho, piso nulo com pouco histórico).
- Como reproduzir `_ITENS_ESCOLHIDOS` no dbt sem duplicar regra: preferir uma view em
  `operacao` criada pela migration nova, lida pelo dbt e pelo Python — ou documentar a
  duplicação se a view não couber.
- Testes Python da gravação do `disponivel` (reaproveitar os da sincronização).
