# Conciliação em página própria — design curto

**Pedido (Erick, 15/12/2026):** tirar a aba Conciliação do Gerenciamento Financeiro e pôr
"por fora", para o pessoal do Financeiro (papel `financeiro`) conseguir ver. Hoje a aba
vive em `/financeiro`, que só ids 1, 3 e 4 (diretoria) abrem, e a API inteira de
`/financeiro/conciliacao` exige `DIRETORIA`.

**Regra que limita (Erick, 08/12/2026):** o papel financeiro é operacional (fatura, cobra,
dá baixa). Ao expor dado bancário/gerencial a ele, mandar só o útil ao trabalho e **cortar
na API**, não só na tela.

## Abordagens

1. **Página `/conciliacao` com corte por perfil (escolhida).** Mesma tela; a API e a tela
   escondem o que é gestão para quem não é diretoria. Um lugar só, sem duplicar.
2. Abrir a aba inteira ao papel financeiro — fura a regra de 08/12 (retiradas do sócio,
   todas as saídas do banco).
3. Duas telas (operacional e gestão) — duplica a lista de pendências sem ganho.

## Quem vê o quê

| Parte | Financeiro (`admin`/`financeiro` fora da diretoria) | Diretoria (ids 1, 3, 4) |
|---|---|---|
| Data da última conciliação | sim | sim |
| % casado (cabeçalho) e card "Qualidade do casamento" | **não** | sim |
| Cards Baixar no Tiny, Faturado e não recebido, Nota sem título | sim | sim |
| Card Movimento sem título | **não** | sim |
| Pendências: recebido_aberto, pago_aberto, faturado_nao_recebido, receber_em_aberto, nota_sem_titulo, baixado_sem_movimento | sim | sim |
| Pendências: entrada_sem_titulo, saida_sem_titulo | **não** (extrato bruto, inclui aporte/retirada) | sim |
| Retiradas do sócio | **não** | sim |
| Bloco "Baixar no Tiny" (baixa automática) | **não** — mantém a decisão da spec de 15/12 | sim |

## Decisões

- Rota de tela `/conciliacao`, regra `papeis: ["admin", "financeiro"]` (os 2 usuários da
  diretoria têm papel admin). Menu: Financeiro → "Conciliação", depois de Inadimplência.
  A aba sai do Gerenciamento.
- "É diretoria" na tela = `podeAcessar("/financeiro", user)` (mesma fonte da matriz).
- API: o router passa a `FINANCEIRO`; `/socio` e as três rotas de baixa exigem
  `DIRETORIA` explicitamente; `/pendencias` com tipo de diretoria → 403 para quem não é;
  `/resumo` para quem não é diretoria devolve `rodada` só com `iniciada_em` e
  `pendencias` sem os tipos de diretoria. Mapa do agente: `resumo` e `pendencias` passam
  a `PAPEIS_FINANCEIRO`; `socio` fica `DIRETORIA_IDS`.
- Inadimplência → "Pagos no banco" continua como está.
