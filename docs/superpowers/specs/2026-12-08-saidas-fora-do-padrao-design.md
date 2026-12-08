# Saídas fora do padrão — alertas para o Midas (frente 4 do Open Finance)

Criado em 08/12/2026. Série: ver `2026-12-08-caixa-com-saldo-real-design.md` (frente 1).

## Por quê

O extrato do Open Finance tem um ano de história (desde dez/2025): dá para saber o que é
normal em cada saída e apontar o que foge disso — pagamento em dobro, fornecedor novo com
valor alto, conta recorrente que não foi paga, mês de imposto ou folha fora da curva,
PIX alto para pessoa física. Sondagem de 08/12: 14 pares de possível duplicidade em 180
dias (R$ 45 mil) e 4 contrapartes novas com ≥ R$ 5 mil em 90 dias (R$ 50 mil).

## Quem usa e decisões do Erick (08/12/2026)

O **Midas**. Uma tabela de alertas; o alerta não afirma erro — diz "olhe isto", e o Midas
decide o que levar ao Erick e ao Nicholson. As seis regras abaixo foram aprovadas como
propostas.

## Abordagens

- **Uma tabela `gold.saidas_fora_do_padrao`, um alerta por linha (escolhida).**
- Uma tabela por tipo de alerta: mais consultas para o Midas, nenhum ganho.
- Detecção estatística genérica (z-score sobre tudo): opaca — o Midas precisa dizer POR
  QUE algo é estranho, e regras nomeadas dizem.

## Universo

Saídas do `stg_movimentos_banco` (contas correntes dos itens escolhidos, classe
`externo`, `lado = 'pagar'`). Contraparte = raiz do CNPJ, CPF inteiro, ou — sem documento
— a descrição normalizada sem números (mesma chave de recorrência do `banco_sem_tiny`).
Janela dos alertas: movimentos dos últimos **90 dias** (o histórico usado para "normal"
vai até 12 meses para trás).

**Decisões do Claude (revisão de 08/12):**
- As regras por contraparte (`duplicidade`, `contraparte_nova`, `acima_do_normal`,
  `recorrente_faltou`) usam **só movimento com documento** — sem documento, a chave é a
  descrição, e "PIX ENVIADO"/"PAGAMENTO DE BOLETO" virariam uma contraparte falsa.
- Elas também **ignoram as naturezas imposto, folha, tarifa, dívida, importação e
  cartão**: todo DARF vai para a mesma raiz da Receita, parcela tem o mesmo valor todo
  mês, imposto trimestral pareceria "faltou". Essas naturezas são vigiadas no nível do mês
  (`natureza_fora_da_curva`).

## As regras (`tipo`)

| tipo | Dispara quando | `normal` / `desvio` |
|---|---|---|
| `duplicidade` | mesma contraparte, mesmo valor (≥ R$ 500), até 7 dias depois de outra saída igual. Uma linha só para o movimento POSTERIOR, apontando o anterior mais próximo em `relacionado_transacao_id` (3 iguais na semana = 2 alertas encadeados). | normal = o valor; desvio = dias entre os dois |
| `contraparte_nova` | primeira saída para a contraparte no extrato inteiro, valor ≥ R$ 5 mil, e a contraparte sem histórico no Tiny (sem linha em `stg_contraparte_categoria`, 12 meses) | normal = nulo; desvio = valor |
| `acima_do_normal` | valor ≥ 2× a mediana da contraparte nos 6 meses anteriores ao movimento, com ≥ 3 pagamentos nesse período, valor ≥ R$ 1 mil e ≥ 1,5× o maior pagamento do período (decisão de 08/12: benefício mensal entre débitos pequenos alertava todo mês) | normal = mediana; desvio = valor / mediana |
| `recorrente_faltou` | contraparte com saída em ≥ 3 dos 4 meses anteriores ao corrente, sem saída no mês corrente, e hoje > dia de costume (mediana do dia do mês) + 7, limitado ao penúltimo dia do mês. Só o mês corrente (o alerta some quando o mês vira). Linha sem movimento (`transacao_id` nulo). | normal = valor mediano; desvio = dias de atraso |
| `natureza_fora_da_curva` | soma do mês por `natureza` ≥ 1,5× a mediana dos 6 meses anteriores e diferença ≥ R$ 5 mil. Meses avaliados: os 3 últimos fechados + o corrente se já passou do dia 20. Mês sem saída da natureza conta como 0 na mediana (desde o 1º mês do extrato); mediana 0 não alerta (natureza esporádica não tem "normal"). Linha sem movimento. | normal = mediana; desvio = soma / mediana |
| `pessoa_fisica_alta` | contraparte com CPF (11 dígitos), valor ≥ R$ 5 mil, natureza ≠ folha. Sócios não entram (já são classe `socio`, fora do universo). | normal = nulo; desvio = valor |

## Colunas

`alerta_id` (texto estável: tipo + transação ou tipo + chave + mês), `tipo`,
`gravidade` (alta: duplicidade, pessoa_fisica_alta, contraparte_nova ≥ R$ 20 mil;
media: o resto), `data` (do movimento, ou o 1º dia do mês nos alertas de mês),
`transacao_id`, `relacionado_transacao_id`, `valor`, `contraparte_nome`,
`contraparte_documento`, `natureza`, `banco`, `descricao`, `normal`, `desvio`,
`explicacao` (uma frase pronta: "2º pagamento de R$ 3.200 para X em 4 dias"),
`tem_conta_no_tiny` (casamento forte ou provável — duplicidade com conta casada nas duas
pernas é menos provável de ser erro).

## Não objetivos

- Não bloqueia nada, não escreve fora do dbt, não é tela.
- Não marca alerta como resolvido (não há onde guardar; se fizer falta, volta como ajuste).

## O que fica com quem constrói

Testes: `alerta_id` único; `tipo` e `gravidade` aceitos; duplicidade sempre com `relacionado_transacao_id`;
`recorrente_faltou` e `natureza_fora_da_curva` sem `transacao_id`. Recado do HS.OS em
`docs/para-o-hsos/2026-12-08-saidas-fora-do-padrao.md`.
