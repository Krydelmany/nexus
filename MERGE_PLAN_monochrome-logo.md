# Plano de merge: feat/monochrome-nexus-logo -> main

> Commit-nota gerado por comparacao `origin/main` vs `feat/monochrome-nexus-logo`.
> Nao muda codigo. So documenta o que fazer e onde mora o risco.

## Base da comparacao (2026-09-10)

- merge-base: `78d67cf` (`feat: adiciona Widget Studio`)
- `origin/main`: `08a1d5e` (`feat: save widget studio refinements`)
- `feat/monochrome-nexus-logo`: `36efd54` (`feat: aplica identidade monocromática do Nexus`)
- `rev-list --count origin/main...mono`: 15 so na main, 2 so na mono.

So na `origin/main` (15):
`cb749b5`, `71cf77c`, `f770f88`, `245d97b`, `0328d7a`, `5d8e01d`,
`48f9403`, `3b14d9c`, `d25b99c`, `f3f431a`, `c8aeec5`,
`f418a4b`, `ae431b5`, `768c6c2`, `08a1d5e`.
Sao telemetry v1, PluginSpec v0.2, capability_broker, assurance,
package_lifecycle / package_runtime, lifecycle C3/C4 + docs/experimentos.

So na mono (2):
- `8d47282` (`feat: save widget studio refinements`)
- `36efd54` (`feat: aplica identidade monocromática do Nexus`)

ATENCAO duplicata: `8d47282` e `08a1d5e` tem mesma mensagem/autor/data
e o mesmo conteudo de widget-studio. O `08a1d5e` e um cherry-pick/replay
do `8d47282` em cima do trabalho de lifecycle. Nao faca `rebase` cego:
voce vai duplicar esse patch. Na hora do merge/rebase, descarte o
`8d47282` e mantenha so o `36efd54` como delta real da logo.

## O que a mono traz de seguro (manter no merge)

- `apps/desktop/public/nexus.svg` (novo, 12 linhas, `currentColor`)
- `apps/device/public/nexus.svg` (novo)
- `apps/desktop/src/components/shared/NexusLogo.tsx` (simplificado) +
  `NexusLogo.test.tsx`
- delecao de `apps/desktop/src/components/chat/ConstellationLogo.tsx`
- `packages/shared-types/src/branding.ts` + export em `src/index.ts`
- `apps/desktop|device/index.html` apontando p/ `nexus.svg`
- refinos de `EmptyStateGreeting.tsx`, `ChatModelPicker.tsx`,
  `Sidebar.tsx`, `RightPanel.tsx`, `themes.ts`, `ThemeContext.tsx`,
  `DeviceScreen.tsx`, `index.css`, `widget-studio.css`
- novos guards/helpers de chat: `chatModelApi.ts`, `modelRequestGuard.ts`,
  `quickAction*`, `sendChatPrompt.ts`, `coreMutationGuard.ts`

## O que a main traz e NAO pode perder

- `services/nexus-core/{assurance,capability_broker,package_lifecycle,package_runtime,plugin_contracts}/`
- `widget_decisions.py`, `telemetry_schema.py`, `telemetry_pricing.py`,
  `html_telemetry.py`, `chat_service.py` com `telemetry_scope()`
- `api_routes.py` com `_apply_layout_locked`, `/api/widget-decisions/*`,
  `/api/widget/move`, `/api/widget/config`, lock em rollback/redo/skin
- `useChatService.ts`, `chatSession.ts`, `widgetFeedback.ts` + testes
- `docs/experiments/*lifecycle*`, `ARCHITECTURE.md`, `SECURITY_TIERS.md`,
  `.github/workflows/assurance.yml`, `requirements-dev.txt`

## Conflitos reais (via `git merge-tree base origin mono`)

10 arquivos com `changed in both`:

1. `apps/desktop/src/App.tsx`
2. `apps/desktop/src/components/chat/ChatPanel.test.ts`
3. `apps/desktop/src/components/chat/ChatPanel.tsx`
4. `apps/desktop/src/components/widget-studio/widget-studio.css`
5. `apps/desktop/src/components/widget-studio/widgetStudioState.test.ts`
6. `apps/desktop/src/components/widget-studio/widgetStudioState.ts`
7. `apps/desktop/src/hooks/useDesktopController.ts`
8. `apps/desktop/src/types/desktop.ts`
9. `services/nexus-core/api_routes.py`
10. `services/nexus-core/tests/test_api_routes.py`

43 arquivos com overlap total (os 10 acima + 33 auto-mergeaveis, ex:
`WidgetGallery`, `SkinsGallery`, `WidgetStudio`, `DeviceWidget`,
`HtmlConfigModal`, `socket_handlers.py`, `ChatPanel`, `Sidebar`,
`RightPanel`, `useSocketConnection`, `SystemMonitorWidget`).
Nao use `-X ours/theirs` global: voce apaga um lado inteiro.

## Como mergear (recomendado)

```powershell
git fetch origin --prune
git checkout feat/monochrome-nexus-logo
git merge origin/main
# resolver os 10 arquivos acima manualmente
npm run lint
npm run build
cd apps/desktop; npx tsc --noEmit
cd ../device; npx tsc --noEmit
cd ../desktop; npx vitest run
cd ../../services/nexus-core; python -m pytest tests/ -v
```

Criterio por arquivo:
- `App.tsx`: as duas laterais adicionam `deviceConnected/moveWidget/applySkin/clearSkin/undo/redo`.
  O diff e quase identico; fique com a versao da `origin/main` e confira se o
  bloco `deviceConnected` no `RightPanel` da mono nao se perdeu.
- `ChatPanel.tsx/.test.ts`: prefira a logica da `origin/main`
  (telemetria/decisao humana), reaplique por cima so a parte visual da logo
  (`NexusLogo`, `EmptyStateGreeting`, visibilidade).
- `widgetStudioState.ts/.test.ts`, `widget-studio.css`, `useDesktopController.ts`,
  `types/desktop.ts`: mesma regra — main primeiro (move/skin/undo-redo,
  `QuickActionResult.widgetId`, `includeInModel`), depois reaplica CSS/tema
  monocromatico da mono. Nao inverta.
- `api_routes.py` + `test_api_routes.py`: NAO aceite a versao da mono.
  Mantenha `_apply_layout_locked`, `widget-decisions`, `telemetry_scope`,
  locks de layout. A mono quase nao toca aqui; qualquer `<<<<<<<` resolvido
  p/ o lado mono quebra lifecycle/telemetria e os testes novos da main falham.
- `branding.ts`, `nexus.svg`, `NexusLogo.tsx`, `index.html`: so existem na mono,
  merge limpo — so conferir que o build copia `public/nexus.svg`.

## Cuidados que quebram a main se ignorados

1. Nao ressuscite `/api/telemetry` antigo nem apague `/api/widget-decisions`.
2. Nao perca `telemetry_scope()` em `chat`/`chat/stream` nem os `layout_lock`.
3. Nao traga `dist/` compilado de `packages/shared-types` divergente;
   rebuild a partir de `src/branding.ts`.
4. Nao enfraqueca sandbox Tier 2 / `GRID_GEOMETRY` (800x480) p/ facilitar CSS.
5. Nao commite `.env`, logs, `.venv`.
6. Frontend e strict TS: nada de `any` novo p/ resolver conflito rapido.
7. Backend continua retornando `{"status":"error","message":"..."}` em falha
   operacional, nao exception estourada.
8. `PROMPT_VERSION` / `eval_prompt.py` (LLM real, caro): nao rodar como
   "verificacao generica" desse merge.

## Definition of done deste merge

- [ ] `git merge origin/main` sem marcadores `<<<<<<<` restantes
- [ ] `npx tsc --noEmit` passa em `apps/device` e `apps/desktop`
- [ ] `npx vitest run` (desktop) passa, em especial `ChatPanel`, `NexusLogo`,
      `WidgetStudio`, `widgetStudioState`
- [ ] `python -m pytest tests/ -v` passa, em especial `test_api_routes`,
      `test_package_*`, `test_capability_broker`, `test_assurance*`
- [ ] `npm run lint` + `npm run build` passam
- [ ] diff revisado: nenhum arquivo fora do escopo logo+conflitos
- [ ] PR de `feat/monochrome-nexus-logo` p/ `main`, sem push direto na main
