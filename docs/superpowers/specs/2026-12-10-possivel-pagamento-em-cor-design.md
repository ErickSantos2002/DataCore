# Possível pagamento em cor própria — Inadimplência e Conciliação

Pedido do Nicholson (áudio de 10/12/2026), aceito pelo Erick: o que "já bateu" com o
banco, mas ainda precisa ser conferido, ganha cor diferente e vai para o fim da lista. O
pessoal do financeiro corre atrás primeiro do que não está resolvido, do maior valor para
o menor.

## O que é "já bateu"

É o casamento **provável** da conciliação (R3 boleto sem CNPJ, P2 valor e data sem CNPJ).
O casamento forte já sai da cobrança desde 08/12 (conta como quitado). O provável só
aparecia como "possível pagamento (banco)" dentro do modal da empresa, e a empresa seguia
na lista como se nada tivesse sido pago.

Tamanho hoje: 7 títulos a receber prováveis (~R$ 14 mil) e 12 a pagar (~R$ 173 mil).

## Inadimplência — aba Cobrança (financeiro + diretoria)

- **API** (`EmpresaDaLista`): campo novo `valor_possivel_pagamento` = soma do saldo dos
  títulos vencidos da empresa com `possivel_pagamento_em`. O provável segue sem quitar:
  total, faixas, safra e ciclo não mudam.
- **Ordem:** a empresa com tudo o que está vencido coberto por possível pagamento
  (`valor_possivel_pagamento >= valor_vencido`) vai para o fim, em qualquer ordenação
  (decisão do Claude: o grupo vale para toda coluna, senão a cor perde o sentido ao trocar
  de ordenação). Na ordenação por valor, a chave passa a ser o que sobra a cobrar
  (`valor_vencido - valor_possivel_pagamento`).
- **Tela:** a linha da empresa toda coberta ganha fundo `bg-tint-success`. Na coluna
  "Valor devido", abaixo do valor, aparece em letra pequena "possível pagamento R$ X"
  sempre que houver (cobertura parcial ou total).
- **Modal:** dentro de cada filial, os títulos com possível pagamento vão para o fim do
  grupo e ganham o mesmo fundo.
- Financeiro vê / diretoria vê: os dois veem o mesmo. O valor de possível pagamento é
  operacional (diz a quem não cobrar); critério e extrato continuam só na Conciliação.

## Conciliação (diretoria)

- Nas listas "Recebido, aberto no Tiny" e "Pago, aberto no Tiny", os prováveis vão para o
  fim (`ORDER BY (forca = 'provavel'), ordem DESC`), cada grupo do maior valor para o
  menor, e as linhas deles ganham fundo `bg-tint-success`. Paginação no servidor segue
  valendo (a ordem é do SQL).
- As outras listas não têm casamento e não mudam.

## Fora

- Exportação Excel da Cobrança: sai na mesma ordem da API, sem cor.
- Fila do dia e card "Pago no banco": não mudam.
- Rotas do agente (Midas): campo novo é aditivo; nenhuma rota some.

## Abordagens consideradas

1. **Ordem e cor no SQL + tela (escolhida).** A ordem tem de ser do servidor, porque a
   lista é paginada.
2. Só cor na tela, ordem como está: não atende "ir atrás do que não está resolvido primeiro".
3. Filtro "esconder possível pagamento": esconde o que ainda precisa ser conferido.
