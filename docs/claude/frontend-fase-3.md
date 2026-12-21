# Frontend — Fase 3 do design system (concluída em 15/09/2026)

Histórico e receita, movidos do `frontend/CLAUDE.md`. Vale como roteiro se uma tela
nova (ou uma reescrita grande) precisar passar pelo mesmo processo.

## Estado

Feitas: Dashboard, Locação, Usuários, ContasReceber+ContasPagar, Financeiro, Produtos,
Serviços, Vendedores, Estoque, Clientes e Vendas — as doze. `PENDENTES_FASE_3` e
`PENDENTES_UTC` estão vazias. **A ponte de paleta foi deletada em 16/09/2026**: `blue-*`
e `slate-*` voltaram a ser paleta crua do Tailwind, e o guarda de cor as acusa em
qualquer arquivo do `src`.

Produtos e Serviços foram reaplicados em 10/09 sobre uma reescrita da fonte de dados
feita por outra frente de trabalho: as telas leem resumos agregados do Postgres
(`pages/comercial/useComercial.ts`) e Serviços pagina no servidor. Os arquivos daquela
frente seguem no `.prettierignore` para não virar colisão de diff. Ver "Estado em
10/09/2026" na spec (`frontend/docs/superpowers/specs/2026-08-25-datacorehs-design-system-design.md`).

## A receita por tela

1. **Teste de caracterização antes de mover uma linha**, observando a tela renderizada —
   nunca exportando função só para testar.
2. **Provar que o teste enxerga**: plantar a quebra, ver falhar, reverter. Sem essa prova
   a task não está entregue.
3. Quebrar em componentes por responsabilidade, com a conta pura em arquivo próprio.
4. Zerar `dark:` e paleta crua; tirar a tela de `PENDENTES_FASE_3`.
5. Responder o checklist de 10 itens **um a um** (spec, "Checklist de tela migrada").
6. Conferir no navegador nos dois temas, incluindo vazio, carregando e erro.
7. Tirar a tela do `.prettierignore` e formatar, **em commit próprio**. Até lá,
   `prettier --check` nos arquivos dela responde "formatado" — eles estão ignorados —,
   e **não formatar** arquivo dela antes: o diff do conserto some debaixo da formatação.

Quando a tela tem gêmea ou muita duplicação: **unificar e corrigir são passos separados**.
Unificar tem que passar nos testes de caracterização sem uma edição; só depois os defeitos,
cada um com plantação. Junto, não dá para saber qual dos dois quebrou.

## Lição de 09/09/2026

79 commits represados localmente colidiram com outra frente de trabalho e custaram duas
migrações refeitas. Hoje a regra da casa é commit e push direto na `main`, sem acumular.
