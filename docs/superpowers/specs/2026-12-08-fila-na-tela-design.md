# Fila de cobrança do dia na tela (onda 1.1)

Criado em 08/12/2026. Plano: `2026-12-08-plano-sistema-open-finance.md`, onda 1, item 1.1.
Aprovado pelo Erick como proposto.

**Por quê:** o ciclo de cobrança quase não é usado (152 de 153 "sem contato"). A rota
`GET /inadimplencia/fila-do-dia` (frente 5) já diz quem cobrar hoje; falta o Financeiro
ver e agir.

**Abordagens:** bloco no topo da aba Cobrança (escolhida) · aba própria (afasta da lista e
do modal onde o contato é registrado) · card na grade (15 linhas não cabem num card).

**Desenho:**
- Primeiro bloco da aba Cobrança, "Cobrar hoje": cada empresa com etiqueta do motivo
  (promessa para hoje, promessa quebrada, virou inadimplente, sem contato), nome,
  documento, a frase da API e telefone/e-mail clicáveis (`tel:` / `mailto:`);
  "N de total_candidatos".
- "Registrar contato" abre o `ModalDaEmpresa` existente. Gravar recarrega a fila, os cards
  e a lista — quem foi contatado sai, entra o próximo.
- Fila vazia: "Ninguém para cobrar hoje." Falha da rota: aviso no lugar do bloco, o resto
  da aba segue; com a aba toda fora do ar, só o aviso geral.
- Mesmo acesso da Inadimplência. Sem mudança de API.
