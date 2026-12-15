# Baixa automática no Tiny do a receber casado — design

15/12/2026 · pedido do Nicholson · aprovado em conversa com o Erick

## Por quê

A conciliação (Open Finance × Tiny) já sabe quais títulos a receber foram pagos no banco:
são os casamentos da `operacao.conciliacao_casamentos`. Hoje o Financeiro baixa esses
títulos no Tiny um a um, à mão. O Nicholson pediu: "o que casou, preciso que dê baixa
automática no Tiny". Em 15/12 eram 73 títulos fortes em aberto, R$ 313 mil.

## Objetivos

- Baixar no Tiny, de uma vez, os títulos **a receber** com casamento **forte**, a partir de
  um botão na aba Conciliação, com prévia e confirmação.
- Registrar cada tentativa de baixa (quem pediu, o que foi mandado, o que o Tiny
  respondeu), para auditoria e para achar erro.
- Depois das baixas, o DataCore refletir o novo estado sem esperar a carga diária.

## Fora (não-objetivos)

- **A pagar:** fica de fora (decisão do Erick, 15/12). Continua manual.
- **Casamento provável** (R3): nunca baixa sozinho; continua precisando de alguém conferir.
- **Baixa sem botão** (ao fim de cada conciliação): descartada por ora. Pode vir depois,
  quando o registro mostrar semanas sem erro.
- **Estorno pela tela:** a API v2 não estorna baixa. Baixa errada se desfaz à mão no Tiny.
- **Juros, multa, desconto, baixa parcial:** fora. Os critérios fortes casam valor exato.

## Anti-objetivos (o que faria isto fracassar mesmo funcionando)

- Baixar um título que **não** foi pago (casamento velho, título mudado no Tiny depois da
  rodada). Por isso a revalidação no momento da baixa (abaixo) é obrigatória.
- Baixar o **mesmo** título duas vezes, ou com valor/data/conta errados.
- O Financeiro não saber o que foi baixado pelo sistema.

## Abordagens consideradas

- **A. Fila + job na VPS — escolhida (Erick, 15/12).** O botão grava um pedido na fila
  `operacao.pedidos_atualizacao`; um timer na VPS roda o job que baixa e registra cada
  título; no fim, puxa as baixas do Tiny. Mesmo caminho do "Puxar baixas do Tiny" (onda
  1.3, migration 022). Aguenta o limite da API do Tiny e sobrevive a reinício da API.
- B. A rota chama o Tiny direto: requisição presa por minutos; se cai no meio, não se sabe
  o que foi baixado. Descartada.
- C. Baixa sozinha ao fim de cada `conciliar_bancos`: contraria prévia + confirmação, e a
  baixa não se desfaz pela API. Descartada por ora.

## O que é elegível (regra única, no backend)

Um título entra na prévia e pode ser baixado se, **na última rodada** de conciliação:

1. `lado = 'receber'` e `forca = 'forte'` (critérios R1, R1R, R2, R2R);
2. o título no `tiny.contas_receber` está com `situacao = 'aberto'` (parcial fica fora —
   decisão do Claude: o saldo não bate com o valor casado), não excluído na origem;
3. o movimento casado ainda existe (o `LEFT JOIN mov` da conciliação não veio nulo) e a
   conta dele tem conta do Tiny configurada (abaixo);
4. não há baixa com sucesso já registrada para ele (tabela nova, abaixo).

A regra mora numa função só em `app/core/` (decisão do Claude), usada pela prévia e pelo job.

## O que é mandado ao Tiny

`POST https://api.tiny.com.br/api2/conta.receber.baixar.php`, corpo form
(`token`, `formato=json`, `conta=<JSON>`), com:

- `id`: o `id_tiny` do título (decisão do Claude: confirmar na implementação se o `id`
  da API é o `id_tiny` ou o `id` da tabela — o extrator sabe qual usa no `obter_conta`);
- `data`: a data do movimento no extrato, `dd/mm/aaaa`;
- `valorPago`: o valor do título (o forte casa valor exato; nos casos R2/R2R, a soma é
  exata e cada título vai com o próprio valor);
- `contaDestino`: o nome da conta bancária **no cadastro do Tiny** ligada à **conta** do
  movimento. O mapa vem da variável de ambiente `TINY_CONTA_DESTINO_POR_CONTA` (JSON) no
  `datacore-api`, preenchida pelo Erick, com chave = `operacao.contas_bancarias.chave`
  (`banco|tipo|subtipo|numero`), não o nome do banco — decisão do Claude após a revisão:
  o Bradesco tem corrente e poupança com o mesmo número (00018181-1), e mapa por banco
  mandaria a baixa de uma para a conta da outra. Em 15/12 são 4 contas BANK (Santander
  corrente, Itaú corrente, Bradesco corrente e poupança). Conta sem nome no mapa →
  título fora da prévia, com aviso. A prévia leva a chave da conta do movimento.
- `historico`: o histórico atual do título com o sufixo
  " · baixado pelo DataCore (conciliação <data do movimento>)" (decisão do Claude: deixa
  rastro no próprio Tiny; até 300 caracteres, cortando o histórico original se preciso).
  ⚠️ O `historico` é onde mora "Ref. a NF nº 123", lido pela "Nota sem título": o sufixo
  vai **depois**, nunca substitui.
- `categoria`: omitida (vale a do título).

### Revalidação antes de cada baixa (obrigatória)

Logo antes do POST, o job lê o título no Tiny (`obter_conta`). Só baixa se, no Tiny:
situação aberta e valor igual ao do DataCore. Se já estiver pago → registra
`ja_pago_no_tiny` e segue. Outra divergência → `divergente`, segue sem baixar.

### Erro, rede e repetição

- O POST **não** usa o retry genérico do `_get`. Em falha de rede/timeout, o job relê o
  título (`obter_conta`): se pago, registra sucesso; se aberto, tenta de novo uma vez; se
  ainda falhar, `erro`. Assim uma resposta perdida não vira baixa dupla nem "erro" falso.
- "Essa conta já foi paga" na resposta → `ja_pago_no_tiny` (ler o texto, não só o código:
  a doc usa o código 31 para várias coisas).
- A doc é incoerente sobre o `status_processamento` de sucesso (2 numa página, 3 em
  outra): sucesso = `retorno.status == "OK"` **e** registro com `status == "OK"`.
- 429 / bloqueio: o ritmo da `TinyAPI` já trata (`_aguardar`, `_ajustar_ritmo`).
- Um erro num título não para os outros.

## Registro (migration nova, 024)

`operacao.baixas_tiny` — uma linha por tentativa:
`id`, `pedido_id` (fila), `titulo_id`, `id_tiny`, `transacao_id`, `criterio`,
`valor`, `data_baixa`, `conta_destino`, `resultado`
(`baixado` | `ja_pago_no_tiny` | `divergente` | `erro`), `detalhe` (texto da resposta),
`pedido_por` (usuário), `criado_em`.
Índice único parcial em `titulo_id WHERE resultado = 'baixado'` — trava de banco contra
baixa dupla.

A fila (`pedidos_atualizacao`) ganha o tipo `baixar_receber` (CHECK da 022 estendido).
O pedido guarda **os ids escolhidos** na tela (coluna nova `parametros jsonb`, nula para
os tipos antigos), porque a pessoa pode desmarcar títulos.

A migration é aplicada pelo Claude (autorização de 07/12: scp → docker cp → psql).

## Job e VPS

- `app/jobs/baixar_receber.py`: lê o pedido, recalcula a elegibilidade **dos ids pedidos**
  (o que deixou de ser elegível desde a prévia é registrado como `divergente` com o
  motivo), baixa um a um, grava em `operacao.baixas_tiny` e em `execucoes_job`
  (contagens: baixado, ja_pago, divergente, erro). Termina chamando o mesmo
  `extrair_contas --tipo receber --so-reconferir` do 1.3, para o DataCore ver as baixas.
- `deploy/atender-baixar-receber.sh` + `datacore-baixar-receber.{service,timer}`, cópia do
  padrão do `atender-baixas.sh` (minutely, oneshot, espera cargas de contas). Instalado
  pelo Claude na VPS com autorização (ssh vps62).
- Código de saída: 0 tudo baixado; 4 algum `erro`/`divergente` (pedido fecha como
  sucesso com aviso); outro = falha.

## API

Todas `DIRETORIA` (ids 1, 3, 4 — inclui o Nicholson), fora da lista do agente (a escrita nunca
passa pelo token do HS.OS):

- `GET /financeiro/conciliacao/baixar-no-tiny` — prévia: os elegíveis (cliente, documento,
  nº, vencimento, valor, data e banco do movimento, critério, conta do Tiny) e os fora por
  falta de conta configurada; total.
- `POST /financeiro/conciliacao/baixar-no-tiny` — corpo `{"titulos": [id, ...]}`;
  valida que todos são elegíveis agora (senão 409 com os que saíram), grava o pedido
  (202). Um pedido aberto por vez (409 com o aberto).
- `GET /financeiro/conciliacao/baixar-no-tiny/pedido` — o último pedido e, quando
  concluído, o resumo das linhas de `baixas_tiny` dele.

## Tela (aba Conciliação, diretoria)

Bloco "Baixar no Tiny" acima das pendências (decisão do Claude):

```
Baixar no Tiny — 73 títulos a receber pagos no banco (casamento forte) · R$ 312.732,00
[x] Cliente Alfa · nº 123/01 · venc 01/12 · R$ 1.500,00 · Santander 01/12 · R1
[x] ...
                                   [ Baixar 73 títulos no Tiny (R$ 312.732,00) ]
3 fora: conta sem correspondente no Tiny configurado (Bradesco poupança)
```

- Todos marcados de saída; marcar/desmarcar tudo.
- O botão abre confirmação: "Isto baixa N títulos no Tiny e não se desfaz por aqui.
  Baixa errada se estorna à mão no Tiny." → Confirmar.
- Durante o pedido: "Baixando no Tiny… (pedido às 10:42 por fulano)", com consulta a cada
  10 s ao GET do pedido; botão desabilitado.
- Ao concluir: resumo "70 baixados · 2 já estavam pagos no Tiny · 1 com erro (ver)",
  com a lista dos que não baixaram e o motivo. A prévia recarrega.
- Falha de rede = `Alert variant="danger"`, como o resto do repo.

## Quem vê o que foi baixado

Decisão do Claude: o Financeiro trabalha no Tiny e vê o rastro no próprio título (sufixo no
`historico`, conta e data da baixa). No DataCore, o título some de "Pago no banco, falta
baixar" e de "Recebido, aberto no Tiny" depois do `--so-reconferir`. Sem rota nova para o
papel `financeiro` nesta entrega (regra da casa: o papel financeiro só vê o útil ao trabalho); se o Financeiro pedir uma
lista "baixado pelo DataCore", é leitura simples de `operacao.baixas_tiny`.

## Entrega e conferência

1. Migration 024 aplicada; variável `TINY_CONTA_DESTINO_POR_CONTA` preenchida pelo Erick
   (Claude põe o exemplo no clipboard).
2. **Primeira baixa real com 1 título**, escolhido junto com o Erick, conferido no Tiny
   (data, valor, conta, histórico) antes de liberar o lote.
3. Recado para o HS.OS: nenhum (rota fora do agente).

## Deixado para quem constrói

Nome dos componentes e arquivos; paginação da prévia (73 linhas cabem sem); texto exato
dos avisos; testes no padrão de `test_financeiro_conciliacao.py` (Tiny falso com
`requests.Session` mockada, como os testes do extrator).
