# Baixar no Tiny — para o Midas

Onda 1.3 do Open Finance (09/12/2026). Dois campos novos em uma rota que o agente já lê:

**`GET /inadimplencia/pagos-no-banco`** — títulos a receber que o banco mostra como pagos e
o Tiny ainda tem em aberto (a lista de baixas do financeiro). Papel: `admin` e `financeiro`.
Nada muda na lista de rotas do `app/datacore_consultas.py`.

## Campos novos

- `tiny_lido_em` — quando o DataCore leu o contas a receber do Tiny pela última vez **e
  reconferiu os títulos abertos** (o fim da leitura). `null` se nunca. Se está velho, a
  lista pode conter título que já foi baixado no Tiny: dizer "a lista reflete o Tiny de
  dd/mm hh:mm".
- `conciliacao.bancos_parados[]` — `banco`, `atualizado_em`: banco que a Pluggy não atualiza
  há mais de 3 dias (ou nunca). É o mesmo aviso do `lancar-no-tiny`. Não vazio = a lista
  pode estar incompleta; avisar **antes** dela e nunca chamá-la de completa.

## Lista × `gold.semana_pelo_banco.recebido_ainda_sem_baixa`

Os dois falam de "pago no banco sem baixa no Tiny", mas não são o mesmo número:

| | `pagos-no-banco` | `recebido_ainda_sem_baixa` |
|---|---|---|
| unidade | **títulos** | **movimentos** do extrato |
| valor | valor do **título** | valor do **movimento** |
| quando muda | a cada leitura do Tiny e rodada da conciliação | **só quando o dbt roda** |

Um movimento pode quitar vários títulos (ou o contrário), e o valor pago pode diferir do
título. Por isso os totais não batem em geral. Para "o que falta baixar agora", usar a lista;
para a série semanal, o gold.

O `POST /inadimplencia/puxar-baixas` (botão da tela) não é para o agente: fica fora da lista
de rotas dele e devolve 403.
