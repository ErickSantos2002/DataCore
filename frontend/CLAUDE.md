# CLAUDE.md — frontend

DataCoreHS — painel React 19 + TypeScript + Vite 7 sobre os dados do Tiny ERP (vendas,
serviços, locação, estoque, contas, financeiro, comissão, conciliação). Build servido por
nginx (`Dockerfile`, `traefik/nginx.conf`). Visão geral, serviços e git: `../CLAUDE.md`.

## Comandos

```bash
npm ci                 # sem node_modules nada abaixo roda
npm run dev            # Vite na porta 5174
npm run build          # vite build → dist/
npm test               # vitest run (jsdom, setup em src/test/setup.ts)
npm run test:watch
npm run lint           # eslint . — o número de avisos não pode subir
npm run format         # prettier --write . (respeita .prettierignore)

npx vitest run src/pages/ContasPagar.test.tsx          # um arquivo
npx vitest run -t "nome do teste"                       # um teste
TZ=UTC npm test && TZ=America/Sao_Paulo npm test        # a suíte tem que passar nos dois
```

Barra de entrega: suíte verde nos dois fusos, `tsc` limpo, `prettier --check .` limpo e
lint sem aumento de avisos (em 24/09/2026 eram 9 avisos e 0 erros; recontar antes de
comparar). Nada pode regredir.

`.env` (ver `.env.example`) define `VITE_API_URL` (auth, `<api>/auth`) e `VITE_NOTAS_URL`
(dados, `<api>`). Sem elas o app aponta para a API de **produção** — não dirigir modal de
exclusão nem escrita contra dado real. A API mora em `../backend/`.

## Arquitetura

**Dois clientes, um interceptor.** `services/http.ts` expõe `criarHttp(baseURL)`, que cria
a instância axios e injeta o `Bearer` do `localStorage`. `services/api.ts` (auth) e
`services/notasapi.ts` (dados) têm cada um a sua instância; os demais `services/*.ts`
(caixa, conciliação, custos, inadimplência...) também passam por `criarHttp`. `services/` é a **única**
porta de rede — nada fora dela faz chamada com `axios` (teste pode importar tipo).

**Permissão é matriz declarativa.** `src/auth/permissoes.ts` é fonte única: `PERMISSOES`
mapeia rota → regra (`publico` | `autenticado` | `papeis` | `usuarios`). `RequirePermissao`
e a `Sidebar` leem a mesma matriz. Rota nova sem entrada na matriz é **negada**.
`/financeiro` e `/locacao` liberam por **id de usuário nomeado** (1, 3, 4) por decisão da
chefia: não trocar por papel. `/estoque` é `autenticado` (empresa inteira) de propósito. O
backend espelha essa matriz nas rotas do agente (`backend/app/core/security.py`): mudou
aqui, muda lá.

**Providers moram nas rotas, não no `main.tsx`.** `router.tsx` monta cada context no menor
ramo que só contém consumidores dele; quando dois conjuntos se cruzam (`ServicosProvider`,
`ContasPagarProvider`, `ContasReceberProvider`), o provider aparece em dois pontos em vez
de subir. `main.tsx` guarda só tema, sessão e router. Todas as páginas são `React.lazy`
com `Suspense` — sem isso o build vira um chunk de 1,7 MB.

**Conta pura fora do componente.** Tela migrada vira casca enxuta em `pages/<tela>/`:
cabeçalho, filtros, KPIs, gráficos, tabela em componentes, e a lógica num `.ts` sem React
(`pages/contas/contas.ts`, `pages/dashboard/metaTrimestral.ts`).

**As gêmeas.** ContasReceber e ContasPagar são a mesma tela: `pages/contas/TelaDeContas.tsx`
parametrizada por `ConfiguracaoDeContas`. Só entra ali divergência de **domínio** — o
`DialetoDeContas` (`situacoesQuitadas`, `campoDaEmissao`, `chaveQuitado`).

**`src/lib/` resolve os dois erros recorrentes.** `datas.ts` converte data de calendário
sem passar por `new Date` (`YYYY-MM-DD` em UTC volta um dia); `dinheiro.ts` lê o valor do
Tiny nos dois formatos (`1.234,56` e `1234.56`) sem transformar `1.234` em R$ 1,23. Usar
sempre. Também lá: `periodo.ts`, `planilha.ts` (exportação), `pdf.ts`.

⚠️ O defeito de `datas.ts` **só existe a oeste de Greenwich**: em `TZ=UTC` o teste que o
trava passa com o defeito presente. Por isso a suíte roda nos dois fusos, e o teste tem de
construir o instante em hora local, numa data cuja virada atravesse o fuso — meio-dia não
testa nada.

`pages/comercial/useComercial.ts` (e os `hooksFalsos.ts` de comercial/serviços) vieram de
outra frente de trabalho e seguem no `.prettierignore`; não reformatar.

## Design system — as regras que os testes cobram

`src/design-system/tokens/` e `styles.css` são **cópia verbatim** do Health & Safety Design
System (Claude Design). **Nunca editar** — mudança de token acontece lá e desce por sync;
por isso a pasta está no `.prettierignore` e há teste travando isso. Ver `ORIGEM.md`.

Os primitivos em `ui/{core,data,feedback,forms,navigation}` são port nosso, exportados pelos
barrels (`import { Button, Alert } from "../design-system/ui"`, caminho relativo — não há
`paths` no `tsconfig.json`, e `@/` passa no Vite mas quebra o `tsc`).

`tailwind.config.js` (v3.4.17, CommonJS — **não migrar para v4**) expõe **classes de token**
(`bg-surface`, `text-conteudo-muted`, `text-action`, `bg-tint-*`,
`z-dropdown|overlay|tooltip|toast`) que saem de `var(--...)` e reagem ao tema. A antiga
ponte de paleta (`blue-*`, `slate-*` remapeados) foi apagada em 16/09/2026: paleta crua do
Tailwind é proibida em todo o `src`.

Os guardas em `src/test/guarda-*.test.ts` (nove hoje: alert, clique-fora, cores, ícones,
papéis-token, planilha, primitivos, tema-do-gráfico, usemobile) falham a suíte se, entre
outras coisas:

- houver hexadecimal cravado (`[#1a71a8]`) em `.ts/.tsx/.css`/`index.html`, ou paleta crua
  (`text-gray-500`, `bg-blue-600`);
- uma classe de token levar modificador de opacidade (`bg-surface/40`) — o Tailwind não
  aplica alfa sobre `var()` com hex e a regra simplesmente não é gerada;
- um primitivo usar `style={{}}` para aparência (só `width`/`height` vindos de dado), fizer
  hover por estado de React (exceção: `Tooltip.tsx`, que vive em portal), ou for
  interativo sem `focus-visible:ring-2`;
- um ícone vier de servidor remoto (é `lucide-react`).

Antes de contornar um guarda, leia o teste: ele diz o porquê. Outras travas:
`dependencias.test.ts` (fica no Tailwind 3), `fonte.test.ts`, `prettierignore.test.ts`,
`tailwind-config.test.ts`.

Padrões de tela: `Modal` com prop `erro`, montado só quando aberto · `Pagination` devolve
`null` com zero resultados (pressupõe `TableEmpty` no consumidor) · `ChartEmpty` com
`height` obrigatório · **falha de rede é `Alert variant="danger"` no fluxo da página, não
Toast** (toast some em 4 s e deixa a pessoa diante de tela vazia; toast é para confirmar
ação que a pessoa acabou de tomar).

Tela nova ou reescrita grande: seguir a receita da Fase 3 (caracterização antes, provar que
o teste enxerga, unificar e corrigir em passos separados) —
`../docs/claude/frontend-fase-3.md`.

## Convenções

- Interface em português, sentence case, sem emoji; frase de erro completa com ponto final.
- `focus-visible` com anel de 2px, nunca `focus`.
- Commit: conventional commits em português, **sem acento** na mensagem
  (`fix(contas): ordenar volta para a primeira pagina`).
- Comentário explica **por que**, com o defeito concreto que a decisão evitou. É o estilo
  do repo — seguir.

## Documentação

- `docs/superpowers/specs/2026-08-25-datacorehs-design-system-design.md` — o documento que
  governa o design system (inclui o "Checklist de tela migrada").
- `docs/superpowers/plans/` — planos das fases e o adendo dos padrões de tela.
- `docs/superpowers/2026-08-31-contas-achados.md` — os achados das gêmeas.
- `README.md` está desatualizado (descreve a estrutura anterior ao design system).
