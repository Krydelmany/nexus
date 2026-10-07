# Widget Studio Implementation Plan

> **Status:** documento histórico. O estúdio atual divergiu deste plano (duas abas Layout/Widgets, skins no inspetor e drag-and-drop no canvas com dnd-kit). Use o código como fonte de verdade.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Substituir as páginas separadas de Widgets e Skins por um Estúdio de Widgets visualmente coeso, centrado no layout real do device e com ações explícitas sobre a instância selecionada.

**Architecture:** `WidgetStudio` será a única página de primeiro nível e coordenará três modos internos: device, catálogo e skins. O frontend continuará consumindo `deviceWidgets` como estado reativo do layout, delegará persistência às APIs existentes e acrescentará somente um endpoint estreito de resize que reutiliza `apply_layout_operation('reorder_widget')`.

**Tech Stack:** React 19, TypeScript strict, Vite, CSS escopado, Vitest, Python 3.10+, FastAPI, Socket.IO e pytest.

**Spec:** `docs/superpowers/specs/2026-08-26-widget-studio-design.md`

## Global Constraints

- Não adicionar dependências.
- Preservar os contratos de widget de `packages/shared-types` e nunca usar `any` para substituir um tipo conhecido.
- Manter skins limitadas a `media_player`, `system_monitor` e `button_grid`.
- Não alterar sandbox, `postMessage`, Tier 2 ou outras fronteiras de segurança.
- Derivar todas as superfícies e cores da página de `Theme`; nenhum fundo externo de preview deve ficar preso a um hex escuro.
- Respeitar `--ui-scale`, teclado, foco visível e `prefers-reduced-motion`.
- Confirmar mutações somente após resposta real; falhas não podem ser silenciadas.
- Preservar dados de skins anteriores quando apenas um refresh falhar.
- Não adicionar busca, tags, favoritos, drag-and-drop ou novos tipos de skin.
- Não modificar arquivos fora do fluxo descrito.
- Não criar commit, push ou PR sem autorização explícita do usuário. Cada tarefa termina com revisão de diff e uma mensagem de commit apenas sugerida.

## File Structure

### Novos arquivos

- `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`: shell da página, tabs, seleção e integração dos três modos.
- `apps/desktop/src/components/widget-studio/DeviceWorkspace.tsx`: palco 800×480, estado vazio e composição com inspetor.
- `apps/desktop/src/components/widget-studio/WidgetInspector.tsx`: resize, aparência, salvamento e remoção da instância selecionada.
- `apps/desktop/src/components/widget-studio/widgetCatalog.ts`: metadados canônicos do catálogo e tamanhos suportados.
- `apps/desktop/src/components/widget-studio/widgetStudioState.ts`: tipos e helpers puros de seleção/compatibilidade.
- `apps/desktop/src/components/widget-studio/widgetStudioApi.ts`: wrappers HTTP estruturados para resize e skins.
- `apps/desktop/src/components/widget-studio/widgetStudioTheme.ts`: mapeamento puro de `Theme` para variáveis CSS do estúdio.
- `apps/desktop/src/components/widget-studio/SkinDetailDialog.tsx`: diálogo acessível de detalhe da skin.
- `apps/desktop/src/components/widget-studio/widget-studio.css`: tokens, layout, motion, responsividade e foco.
- Testes adjacentes `*.test.ts`/`*.test.tsx` para cada unidade acima.
- `services/nexus-core/tests/test_widget_direct_actions.py`: cobertura do endpoint direto de resize.

### Arquivos modificados

- `services/nexus-core/api_routes.py`: request model e endpoint `/api/widget/resize`.
- `apps/desktop/src/hooks/useDesktopController.ts`: ação `resizeWidget` com resultado estruturado.
- `apps/desktop/src/App.tsx`: lazy-load e props do `WidgetStudio`; remove branches independentes.
- `apps/desktop/src/types/desktop.ts`: remove `skins` de `NavPage`.
- `apps/desktop/src/components/layout/Sidebar.tsx`: remove item `Skins`.
- `apps/desktop/src/components/widgets/DeviceMiniature.tsx`: seleção controlada opcional.
- `apps/desktop/src/components/gallery/WidgetGallery.tsx`: conteúdo embutido do modo Catálogo.
- `apps/desktop/src/components/skins/SkinsGallery.tsx`: biblioteca contextual e estados explícitos.
- `apps/desktop/src/components/layout/RightPanel.tsx`: remove somente o fluxo duplicado de salvar skin.

---

### Task 1: Canonical studio state and catalog metadata

**Files:**
- Create: `apps/desktop/src/components/widget-studio/widgetStudioState.ts`
- Create: `apps/desktop/src/components/widget-studio/widgetStudioState.test.ts`
- Create: `apps/desktop/src/components/widget-studio/widgetCatalog.ts`
- Create: `apps/desktop/src/components/widget-studio/widgetCatalog.test.ts`

**Interfaces:**
- Produces: `StudioTab`, `StoredSkinMeta`, `SkinMeta`, `SkinFilterKey`, `isSkinnableWidget(widget)`, `reconcileSelectedWidgetId(currentId, widgets)`, `filterSkins(skins, target, filter)`, `layoutConfirmsWidgetSize(widgets, widgetId, size)`.
- Produces: `WIDGET_CATALOG_ITEMS`, `catalogItemForWidget(widget)`, `supportedSizesForWidget(widget)`, `formatWidgetSize(size)`.
- Consumes: `Widget`, `WidgetSize`, `DEFAULT_WIDGET_SIZE` e `WIDGET_SIZE_DIMENSIONS` de `shared-types`.

- [ ] **Step 1: Write failing state-helper tests**

```ts
import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import {
  filterSkins,
  isSkinnableWidget,
  layoutConfirmsWidgetSize,
  reconcileSelectedWidgetId,
  type SkinMeta,
} from './widgetStudioState'

const media = { id: 'media-1', type: 'media_player', label: 'Mídia', size: 'large' } as Widget
const timer = { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' } as Widget
const skins: SkinMeta[] = [
  { id: 'skin-media', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26T12:00:00Z', html_length: 120 },
  { id: 'skin-deck', name: 'Madeira', widget_type: 'button_grid', created_at: '2026-08-26T12:00:00Z', html_length: 140 },
]

describe('widget studio state', () => {
  it('keeps a valid selection and falls back to the first remaining widget', () => {
    expect(reconcileSelectedWidgetId('timer-1', [media, timer])).toBe('timer-1')
    expect(reconcileSelectedWidgetId('missing', [media, timer])).toBe('media-1')
    expect(reconcileSelectedWidgetId(null, [])).toBeNull()
  })

  it('filters by the explicit target without hiding the full library', () => {
    expect(filterSkins(skins, media, 'compatible').map(skin => skin.id)).toEqual(['skin-media'])
    expect(filterSkins(skins, media, 'all')).toEqual(skins)
    expect(filterSkins(skins, null, 'compatible')).toEqual(skins)
  })

  it('keeps the skin boundary explicit', () => {
    expect(isSkinnableWidget(media)).toBe(true)
    expect(isSkinnableWidget(timer)).toBe(false)
  })

  it('confirms resize only from a matching layout update', () => {
    expect(layoutConfirmsWidgetSize([media], 'media-1', 'large')).toBe(true)
    expect(layoutConfirmsWidgetSize([media], 'media-1', 'small')).toBe(false)
    expect(layoutConfirmsWidgetSize([media], 'missing', 'large')).toBe(false)
  })
})
```

- [ ] **Step 2: Run the state test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/widgetStudioState.test.ts`

Expected: FAIL because `widgetStudioState.ts` does not exist.

- [ ] **Step 3: Implement the state contracts**

```ts
import type { Widget, WidgetSize } from 'shared-types'

export type StudioTab = 'device' | 'catalog' | 'skins'
export type SkinWidgetType = 'media_player' | 'system_monitor' | 'button_grid'
export type SkinFilterKey = 'all' | 'compatible' | SkinWidgetType

export interface StoredSkinMeta {
  id: string
  name: string
  widget_type: SkinWidgetType
  created_at: string
  description?: string
}

export interface SkinMeta extends StoredSkinMeta {
  html_length: number
}

const SKINNABLE_TYPES = new Set<Widget['type']>(['media_player', 'system_monitor', 'button_grid'])

export function isSkinnableWidget(widget: Widget | null | undefined): boolean {
  return Boolean(widget && SKINNABLE_TYPES.has(widget.type))
}

export function reconcileSelectedWidgetId(currentId: string | null, widgets: Widget[]): string | null {
  if (currentId && widgets.some(widget => widget.id === currentId)) return currentId
  return widgets[0]?.id ?? null
}

export function filterSkins(skins: SkinMeta[], target: Widget | null, filter: SkinFilterKey): SkinMeta[] {
  if (filter === 'all' || (filter === 'compatible' && !isSkinnableWidget(target))) return skins
  const widgetType = filter === 'compatible' ? target?.type : filter
  return skins.filter(skin => skin.widget_type === widgetType)
}

export function layoutConfirmsWidgetSize(widgets: Widget[], widgetId: string, size: WidgetSize): boolean {
  return widgets.some(widget => widget.id === widgetId && widget.size === size)
}
```

- [ ] **Step 4: Write failing catalog tests**

```ts
import { describe, expect, it } from 'vitest'
import type { Widget } from 'shared-types'
import { catalogItemForWidget, formatWidgetSize, supportedSizesForWidget, WIDGET_CATALOG_ITEMS } from './widgetCatalog'

describe('widget catalog metadata', () => {
  it('contains the existing deterministic catalog exactly once', () => {
    expect(WIDGET_CATALOG_ITEMS.map(item => item.key)).toEqual([
      'media', 'timer', 'pomodoro', 'system', 'weather', 'bitcoin', 'dolar', 'reminder', 'deck',
    ])
  })

  it('shares supported sizes with the inspector', () => {
    const media = { id: 'media-1', type: 'media_player' } as Widget
    const deck = { id: 'deck-1', type: 'button_grid', buttons: [], columns: 3 } as Widget
    expect(supportedSizesForWidget(media)).toEqual(['large'])
    expect(supportedSizesForWidget(deck)).toEqual(['tall', 'large', 'full', 'screen'])
    expect(catalogItemForWidget(media)?.key).toBe('media')
    expect(formatWidgetSize('large')).toBe('large 2×2')
  })
})
```

- [ ] **Step 5: Run the catalog test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/widgetCatalog.test.ts`

Expected: FAIL because `widgetCatalog.ts` does not exist.

- [ ] **Step 6: Extract the catalog data without changing behavior**

Create `WidgetCatalogItem` with the exact fields currently declared by `GalleryItem` in `WidgetGallery.tsx`: `key`, `name`, `description`, `quickAction`, `sizes`, `preview`, `singleton` and `match`.

Move the nine existing entries (`media` through `deck`) from `WidgetGallery.tsx` into `WIDGET_CATALOG_ITEMS` without changing labels, quick actions, sample data or size lists. Add these helpers:

```ts
export function catalogItemForWidget(widget: Widget): WidgetCatalogItem | undefined {
  return WIDGET_CATALOG_ITEMS.find(item => item.match(widget))
}

export function supportedSizesForWidget(widget: Widget): WidgetSize[] {
  const item = catalogItemForWidget(widget)
  if (item) return item.sizes
  const fallback = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type]
  return fallback ? [fallback] : []
}

export function formatWidgetSize(size: WidgetSize): string {
  const { cols, rows } = WIDGET_SIZE_DIMENSIONS[size]
  return `${size} ${cols}×${rows}`
}
```

Keep `APP_DECK_PREVIEW` local to `WidgetGallery`: it is a creation wizard card, not metadata for an installed widget type.

- [ ] **Step 7: Run both tests and review**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/widgetStudioState.test.ts src/components/widget-studio/widgetCatalog.test.ts`

Expected: PASS.

Review: `git diff --check` and `git diff -- apps/desktop/src/components/widget-studio`.

Suggested commit only if later authorized: `refactor: centraliza metadados do estudio de widgets`

---

### Task 2: Safe direct widget resize endpoint

**Files:**
- Modify: `services/nexus-core/api_routes.py:43-74,425-440`
- Create: `services/nexus-core/tests/test_widget_direct_actions.py`

**Interfaces:**
- Produces: `POST /api/widget/resize` with `{ widget_id: string, size: string }`.
- Success: `{ status: 'ok', layout: Layout }`.
- Operational failure: `{ status: 'error', message: string }`.
- Consumes: `SIZE_DIMENSIONS`, `apply_layout_operation('reorder_widget')` and `_apply_layout`.

- [ ] **Step 1: Write failing endpoint tests**

```py
import asyncio
from types import SimpleNamespace

from fastapi import FastAPI

import api_routes


def _endpoint(app: FastAPI, path: str):
    return next(route.endpoint for route in app.routes if getattr(route, 'path', None) == path)


def _layout():
    return {
        'columns': 4,
        'rows': 4,
        'widgets': [
            {'id': 'media-1', 'type': 'media_player', 'label': 'Mídia', 'size': 'large', 'gridColumn': 0, 'gridRow': 0},
        ],
    }


def test_resize_widget_uses_canonical_layout_operation(monkeypatch):
    applied = []

    async def fake_apply(ctx, sio, layout, summary='', operation='', _skip_history=False):
        applied.append((layout, summary, operation))
        ctx.current_layout = layout

    monkeypatch.setattr(api_routes, '_apply_layout', fake_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize')(
        api_routes.ResizeWidgetRequest(widget_id='media-1', size='medium')
    ))

    assert result['status'] == 'ok'
    assert result['layout']['widgets'][0]['size'] == 'medium'
    assert applied[0][2] == 'resize_widget'


def test_resize_widget_rejects_invalid_size_without_applying(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize')(
        api_routes.ResizeWidgetRequest(widget_id='media-1', size='gigantic')
    ))

    assert result == {'status': 'error', 'message': "Tamanho inválido: 'gigantic'."}
```

- [ ] **Step 2: Run the test and verify RED**

Run: `cd services/nexus-core && python -m pytest tests/test_widget_direct_actions.py -v`

Expected: FAIL because `ResizeWidgetRequest` and `/api/widget/resize` do not exist.

- [ ] **Step 3: Add the request model and endpoint**

```py
class ResizeWidgetRequest(BaseModel):
  widget_id: str
  size: str
```

Place the endpoint beside `/api/widget/remove`:

```py
  @app.post('/api/widget/resize')
  async def resize_widget(req: ResizeWidgetRequest):
    if req.size not in SIZE_DIMENSIONS:
      return {'status': 'error', 'message': f"Tamanho inválido: '{req.size}'."}

    layout = ctx.current_layout or {'columns': 2, 'rows': 4, 'widgets': []}
    result = apply_layout_operation(
      'reorder_widget',
      {'widget_id': req.widget_id, 'size': req.size},
      layout,
    )
    if result['status'] == 'error':
      return result

    updated_layout = result['resulting_layout']['layout']
    await _apply_layout(
      ctx,
      sio,
      updated_layout,
      summary=result.get('summary', ''),
      operation='resize_widget',
    )
    return {'status': 'ok', 'layout': updated_layout}
```

- [ ] **Step 4: Add missing-widget coverage**

```py
def test_resize_widget_rejects_unknown_widget(monkeypatch):
    async def should_not_apply(*args, **kwargs):
        raise AssertionError('layout must not be applied')

    monkeypatch.setattr(api_routes, '_apply_layout', should_not_apply)
    app = FastAPI()
    ctx = SimpleNamespace(current_layout=_layout())
    api_routes.register_api_routes(app, object(), ctx)

    result = asyncio.run(_endpoint(app, '/api/widget/resize')(
        api_routes.ResizeWidgetRequest(widget_id='missing', size='small')
    ))

    assert result['status'] == 'error'
    assert 'não encontrado' in result['message']
```

- [ ] **Step 5: Run focused backend tests and review**

Run: `cd services/nexus-core && python -m pytest tests/test_widget_direct_actions.py tests/test_layout_ops.py -v`

Expected: PASS.

Review: `git diff --check` and ensure the endpoint never writes a raw layout without `apply_layout_operation`.

Suggested commit only if later authorized: `feat: adiciona resize direto e validado de widgets`

---

### Task 3: Structured client API for studio mutations

**Files:**
- Create: `apps/desktop/src/components/widget-studio/widgetStudioApi.ts`
- Create: `apps/desktop/src/components/widget-studio/widgetStudioApi.test.ts`
- Modify: `apps/desktop/src/hooks/useDesktopController.ts:1-4,82-109,209-235`

**Interfaces:**
- Produces: `requestWidgetResize(widgetId, size)`, `requestSkinLibrary()`, `requestSkinDetail(skinId)`, `requestSkinStatus(widgetId)`, `requestApplySkin(skinId, widgetId)`, `requestClearSkin(widgetId)`, `requestSaveSkin(widgetId, name)`, `requestDeleteSkin(skinId)`.
- Produces from controller: `resizeWidget(widgetId, size): Promise<QuickActionResult>`.
- Every wrapper throws `Error` with a user-facing message for transport, HTTP or structured backend failure.

- [ ] **Step 1: Write failing API-wrapper tests**

```ts
import { afterEach, describe, expect, it, vi } from 'vitest'
import { requestApplySkin, requestSkinLibrary, requestWidgetResize } from './widgetStudioApi'

afterEach(() => vi.unstubAllGlobals())

describe('widget studio API', () => {
  it('sends the explicit resize target', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'ok', layout: { columns: 4, widgets: [] },
    }), { status: 200, headers: { 'Content-Type': 'application/json' } }))
    vi.stubGlobal('fetch', fetchMock)

    await requestWidgetResize('media-1', 'large')

    expect(fetchMock).toHaveBeenCalledWith(expect.stringContaining('/api/widget/resize'), expect.objectContaining({
      method: 'POST',
      body: JSON.stringify({ widget_id: 'media-1', size: 'large' }),
    }))
  })

  it('rejects optimistic skin success when the backend reports an error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify({
      status: 'error', message: 'Tipo incompatível.',
    }), { status: 200, headers: { 'Content-Type': 'application/json' } })))

    await expect(requestApplySkin('skin-1', 'timer-1')).rejects.toThrow('Tipo incompatível.')
  })

  it('surfaces library HTTP failure', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('', { status: 503 })))
    await expect(requestSkinLibrary()).rejects.toThrow('Não foi possível carregar as skins.')
  })
})
```

- [ ] **Step 2: Run the API test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/widgetStudioApi.test.ts`

Expected: FAIL because the API module does not exist.

- [ ] **Step 3: Implement one strict JSON request boundary**

```ts
import type { DeviceLayout, WidgetSize } from 'shared-types'
import { SERVER_URL } from '../../config'
import type { SkinMeta, StoredSkinMeta } from './widgetStudioState'

export interface StudioLayoutResponse {
  status: 'ok'
  layout: DeviceLayout
}

export interface SkinLibraryResponse { skins: SkinMeta[] }
export interface SkinDetailResponse { status: 'ok'; skin: StoredSkinMeta & { html: string } }
export interface SkinStatusResponse { status: 'ok'; saved: boolean; skin: StoredSkinMeta | null }
export interface SkinSaveResponse { status: 'ok' | 'duplicate'; skin: StoredSkinMeta; message: string }
export interface StudioOkResponse { status: 'ok' }

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null
}

async function requestJson<T>(path: string, init: RequestInit, fallbackMessage: string): Promise<T> {
  let response: Response
  try {
    response = await fetch(`${SERVER_URL}${path}`, init)
  } catch {
    throw new Error(fallbackMessage)
  }
  if (!response.ok) throw new Error(fallbackMessage)

  let data: unknown
  try {
    data = await response.json()
  } catch {
    throw new Error(fallbackMessage)
  }

  if (isRecord(data) && data.status === 'error') {
    throw new Error(typeof data.message === 'string' ? data.message : fallbackMessage)
  }
  return data as T
}

const jsonPost = (body: unknown): RequestInit => ({
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
})

export function requestWidgetResize(widgetId: string, size: WidgetSize) {
  return requestJson<StudioLayoutResponse>(
    '/api/widget/resize',
    jsonPost({ widget_id: widgetId, size }),
    'Não foi possível redimensionar o widget.',
  )
}

export function requestApplySkin(skinId: string, widgetId: string) {
  return requestJson<StudioLayoutResponse>(
    `/api/skins/${encodeURIComponent(skinId)}/apply`,
    jsonPost({ widget_id: widgetId }),
    'Não foi possível aplicar a skin.',
  )
}

export function requestSkinLibrary() {
  return requestJson<SkinLibraryResponse>('/api/skins', {}, 'Não foi possível carregar as skins.')
}

export function requestSkinDetail(skinId: string) {
  return requestJson<SkinDetailResponse>(
    `/api/skins/${encodeURIComponent(skinId)}`,
    {},
    'Não foi possível carregar o preview.',
  )
}

export function requestSkinStatus(widgetId: string) {
  return requestJson<SkinStatusResponse>(
    `/api/skins/status/${encodeURIComponent(widgetId)}`,
    {},
    'Não foi possível consultar a skin ativa.',
  )
}

export function requestClearSkin(widgetId: string) {
  return requestJson<StudioLayoutResponse>(
    '/api/skins/clear',
    jsonPost({ widget_id: widgetId }),
    'Não foi possível restaurar a aparência nativa.',
  )
}

export function requestSaveSkin(widgetId: string, name: string) {
  return requestJson<SkinSaveResponse>(
    '/api/skins',
    jsonPost({ widget_id: widgetId, name }),
    'Não foi possível salvar a skin.',
  )
}

export function requestDeleteSkin(skinId: string) {
  return requestJson<StudioOkResponse>(
    `/api/skins/${encodeURIComponent(skinId)}`,
    { method: 'DELETE' },
    'Não foi possível excluir a skin.',
  )
}
```

- [ ] **Step 4: Delegate controller resize and wait for the socket-confirmed layout**

```ts
type PendingResize = {
  size: WidgetSize
  resolve: () => void
  timer: ReturnType<typeof setTimeout>
}

const pendingResizesRef = useRef(new Map<string, PendingResize>())

useEffect(() => () => {
  for (const pending of pendingResizesRef.current.values()) clearTimeout(pending.timer)
  pendingResizesRef.current.clear()
}, [])

const handleLayoutUpdate = ({ widgets, columns }: { widgets: WidgetData[]; columns: number }) => {
  setDeviceWidgets(widgets)
  setCurrentColumns(columns)

  for (const [widgetId, pending] of pendingResizesRef.current) {
    if (!layoutConfirmsWidgetSize(widgets, widgetId, pending.size)) continue
    clearTimeout(pending.timer)
    pendingResizesRef.current.delete(widgetId)
    pending.resolve()
  }
}

const waitForResizeConfirmation = (widgetId: string, size: WidgetSize) => new Promise<void>((resolve, reject) => {
  const timer = setTimeout(() => {
    pendingResizesRef.current.delete(widgetId)
    reject(new Error('O backend respondeu, mas o device não confirmou o novo tamanho.'))
  }, 5_000)
  pendingResizesRef.current.set(widgetId, { size, resolve, timer })
})

const resizeWidget = async (widgetId: string, size: WidgetSize): Promise<QuickActionResult> => {
  if (pendingResizesRef.current.has(widgetId)) {
    return { status: 'error', message: 'Já existe um redimensionamento em andamento para este widget.' }
  }

  const confirmation = waitForResizeConfirmation(widgetId, size)
  try {
    await requestWidgetResize(widgetId, size)
    await confirmation
    addOperation({
      operation: 'resize_widget',
      summary: `Widget redimensionado para ${size}`,
      timestamp: new Date().toISOString(),
    })
    return { status: 'success' }
  } catch (error: unknown) {
    const message = error instanceof Error ? error.message : 'Não foi possível redimensionar o widget.'
    return { status: 'error', message }
  } finally {
    const pending = pendingResizesRef.current.get(widgetId)
    if (pending) {
      clearTimeout(pending.timer)
      pendingResizesRef.current.delete(widgetId)
    }
  }
}
```

Update the React import to include `useEffect` and `useRef`, import `layoutConfirmsWidgetSize` and `requestWidgetResize`, and return `resizeWidget` from `useDesktopController`. Do not call `setDeviceWidgets` from the HTTP response and do not send an LLM/chat command for this direct UI mutation; `handleLayoutUpdate` remains the only final source for the resized stage.

- [ ] **Step 5: Run the API test and desktop TypeScript**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/widgetStudioApi.test.ts`

Run: `cd apps/desktop && npx tsc --noEmit`

Expected: PASS.

Review: `git diff --check` and confirm every skin mutation checks both HTTP and structured status.

Suggested commit only if later authorized: `refactor: estrutura operacoes HTTP do estudio`

---

### Task 4: Unified page shell and navigation

**Files:**
- Create: `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`
- Create: `apps/desktop/src/components/widget-studio/WidgetStudio.test.tsx`
- Create: `apps/desktop/src/components/widget-studio/widget-studio.css`
- Create: `apps/desktop/src/components/widget-studio/widgetStudioTheme.ts`
- Create: `apps/desktop/src/components/layout/Sidebar.test.tsx`
- Modify: `apps/desktop/src/App.tsx:10-18,80,96-114,204-232`
- Modify: `apps/desktop/src/types/desktop.ts:3`
- Modify: `apps/desktop/src/components/layout/Sidebar.tsx:20-66`

**Interfaces:**
- `WidgetStudioProps` consumes `connected`, `deviceWidgets`, `currentColumns`, `uiScale`, `isGenerating`, `handleQuickAction`, `removeWidget`, `resizeWidget`.
- Produces one page with tab semantics and default `device` mode.
- Produces a working vertical slice immediately: the device mode reuses `DeviceMiniature`, while catalog and skins reuse their current operational components until Tasks 5, 7 and 8 refine them.

- [ ] **Step 1: Write failing shell and sidebar tests**

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetStudio } from './WidgetStudio'

it('opens as one three-mode studio with the device selected', () => {
  const markup = renderToStaticMarkup(
    <ThemeProvider>
      <WidgetStudio
        connected
        deviceWidgets={[]}
        currentColumns={4}
        uiScale={1}
        isGenerating={false}
        handleQuickAction={vi.fn()}
        removeWidget={vi.fn()}
        resizeWidget={vi.fn()}
      />
    </ThemeProvider>,
  )

  expect(markup).toContain('Seu device, por inteiro')
  expect(markup).toContain('role="tablist"')
  expect(markup).toContain('No device')
  expect(markup).toContain('Catálogo')
  expect(markup).toContain('Skins')
  expect(markup).toContain('aria-selected="true"')
})
```

In `Sidebar.test.tsx`, use this exact regression test:

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { Sidebar } from './Sidebar'

describe('Sidebar widget navigation', () => {
  it('exposes one Widgets route and no separate Skins route', () => {
    const markup = renderToStaticMarkup(
      <ThemeProvider>
        <Sidebar active="widgets" setActive={vi.fn()} activeProfile={null} onOpenProfile={vi.fn()} />
      </ThemeProvider>,
    )

    expect(markup.match(/>Widgets</g)).toHaveLength(1)
    expect(markup).not.toContain('>Skins<')
  })
})
```

- [ ] **Step 2: Run the tests and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/WidgetStudio.test.tsx src/components/layout/Sidebar.test.tsx`

Expected: WidgetStudio import fails and Sidebar still renders Skins.

- [ ] **Step 3: Implement the typed shell**

```tsx
export interface WidgetStudioProps {
  connected: boolean
  deviceWidgets: Widget[]
  currentColumns: number
  uiScale: number
  isGenerating: boolean
  handleQuickAction: (action: QuickAction, label?: string, size?: WidgetSize) => Promise<QuickActionResult>
  removeWidget: (widgetId: string, label?: string) => Promise<QuickActionResult>
  resizeWidget: (widgetId: string, size: WidgetSize) => Promise<QuickActionResult>
}

export function WidgetStudio(props: WidgetStudioProps) {
  const { T } = useTheme()
  const [activeTab, setActiveTab] = useState<StudioTab>('device')
  const [selectedWidgetId, setSelectedWidgetId] = useState<string | null>(() => props.deviceWidgets[0]?.id ?? null)

  useEffect(() => {
    setSelectedWidgetId(current => reconcileSelectedWidgetId(current, props.deviceWidgets))
  }, [props.deviceWidgets])

  return (
    <main className="widget-studio" style={studioThemeVariables(T)}>
      <div className="widget-studio__inner">
        <header className="widget-studio__header">
          <div>
            <span className="widget-studio__eyebrow">Composição · device 800 × 480</span>
            <h1>Seu device, por inteiro</h1>
            <p>Selecione uma instância para organizar e personalizar o que aparece no Nexus.</p>
          </div>
          <span className="widget-studio__connection" data-connected={props.connected}>
            {props.connected ? 'Device conectado' : 'Device desconectado'}
          </span>
        </header>
        <StudioTabs activeTab={activeTab} onChange={setActiveTab} />
        <section
          id={`studio-panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`studio-tab-${activeTab}`}
        >
          {activeTab === 'device' ? (
            <div className="widget-studio__initial-device">
              <DeviceMiniature
                widgets={props.deviceWidgets}
                columns={props.currentColumns}
                uiScale={props.uiScale}
              />
            </div>
          ) : activeTab === 'catalog' ? (
            <WidgetGallery
              handleQuickAction={props.handleQuickAction}
              removeWidget={props.removeWidget}
              deviceWidgets={props.deviceWidgets}
              isGenerating={props.isGenerating}
            />
          ) : (
            <SkinsGallery deviceWidgets={props.deviceWidgets} />
          )}
        </section>
      </div>
    </main>
  )
}
```

Implement the tabs with roving focus and selection moving together:

```tsx
const STUDIO_TABS: Array<{ id: StudioTab; label: string }> = [
  { id: 'device', label: 'No device' },
  { id: 'catalog', label: 'Catálogo' },
  { id: 'skins', label: 'Skins' },
]

function StudioTabs({ activeTab, onChange }: { activeTab: StudioTab; onChange: (tab: StudioTab) => void }) {
  const focusTab = (index: number) => {
    const normalized = (index + STUDIO_TABS.length) % STUDIO_TABS.length
    const next = STUDIO_TABS[normalized].id
    onChange(next)
    requestAnimationFrame(() => document.getElementById(`studio-tab-${next}`)?.focus())
  }

  return (
    <div className="widget-studio__tabs" role="tablist" aria-label="Modos do estúdio">
      {STUDIO_TABS.map((tab, index) => (
        <button
          key={tab.id}
          id={`studio-tab-${tab.id}`}
          type="button"
          role="tab"
          aria-selected={activeTab === tab.id}
          aria-controls={`studio-panel-${tab.id}`}
          tabIndex={activeTab === tab.id ? 0 : -1}
          onClick={() => onChange(tab.id)}
          onKeyDown={event => {
            if (event.key === 'ArrowRight') focusTab(index + 1)
            else if (event.key === 'ArrowLeft') focusTab(index - 1)
            else if (event.key === 'Home') focusTab(0)
            else if (event.key === 'End') focusTab(STUDIO_TABS.length - 1)
            else return
            event.preventDefault()
          }}
        >
          {tab.label}
        </button>
      ))}
    </div>
  )
}
```

Create `widgetStudioTheme.ts` with `studioThemeVariables(T)` (the exact map in Task 9) and import it into the shell; this keeps non-component exports out of the React component module.

- [ ] **Step 4: Replace App branches and sidebar route**

- Remove the lazy imports for `SkinsGallery` and `WidgetGallery` from `App.tsx`; import them inside `WidgetStudio` for this first working slice.
- Add one lazy import for `WidgetStudio`.
- In the non-dashboard branch, render it only when `activePage === 'widgets'` and pass the props defined above.
- Remove `'skins'` from `NavPage`.
- Remove the Skins entry from `NAV_ITEMS`; do not rename internal `'dashboard'`.

- [ ] **Step 5: Run shell tests and TypeScript**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/WidgetStudio.test.tsx src/components/layout/Sidebar.test.tsx`

Run: `cd apps/desktop && npx tsc --noEmit`

Expected: PASS with one primary navigation entry for Widgets.

Review: `git diff --check`; inspect `App.tsx`, `Sidebar.tsx` and `desktop.ts` for any orphaned `skins` page branch.

Suggested commit only if later authorized: `feat: unifica navegacao do estudio de widgets`

---

### Task 5: Selectable 800×480 device workspace

**Files:**
- Modify: `apps/desktop/src/components/widgets/DeviceMiniature.tsx:73-123`
- Create: `apps/desktop/src/components/widgets/DeviceMiniature.test.tsx`
- Create: `apps/desktop/src/components/widget-studio/DeviceWorkspace.tsx`
- Create: `apps/desktop/src/components/widget-studio/DeviceWorkspace.test.tsx`
- Modify: `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`

**Interfaces:**
- Extend `DeviceMiniature` with optional `selectedWidgetId?: string | null`, `confirmedWidgetId?: string | null` and `onSelectWidget?: (widget: Widget) => void`.
- Produce `DeviceMiniatureGrid`, a component-level unit that can be server-rendered in tests with an explicit scale.
- `DeviceWorkspace` consumes connection state, layout, selection and callbacks; it does not own mutation state.

- [ ] **Step 1: Write failing selection tests**

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { DeviceMiniatureGrid } from './DeviceMiniature'

it('marks the exact selected widget as an accessible target', () => {
  const widgets = [
    { id: 'media-1', type: 'media_player', label: 'Mídia', size: 'large' },
    { id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' },
  ] as Widget[]
  const markup = renderToStaticMarkup(
    <DeviceMiniatureGrid
      widgets={widgets}
      columns={4}
      uiScale={1}
      selectedWidgetId="timer-1"
      confirmedWidgetId="timer-1"
      onSelectWidget={vi.fn()}
    />,
  )

  expect(markup).toContain('data-widget-id="timer-1"')
  expect(markup).toContain('aria-label="Selecionar Timer, timer, tamanho small"')
  expect(markup.match(/aria-pressed="true"/g)).toHaveLength(1)
  expect(markup).toContain('data-confirmed="true"')
})
```

Add the empty-layout structural test in `DeviceWorkspace.test.tsx`:

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { DeviceWorkspace } from './DeviceWorkspace'

it('guides an empty device toward the catalog', () => {
  const markup = renderToStaticMarkup(
    <DeviceWorkspace
      connected
      widgets={[]}
      columns={4}
      uiScale={1}
      selectedWidgetId={null}
      onSelectWidget={vi.fn()}
      onOpenCatalog={vi.fn()}
      inspector={<p>Nenhum widget selecionado</p>}
    />,
  )

  expect(markup).toContain('Adicione seu primeiro widget')
  expect(markup).toContain('Abrir catálogo')
  expect(markup).toContain('type="button"')
})
```

- [ ] **Step 2: Run tests and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widgets/DeviceMiniature.test.tsx src/components/widget-studio/DeviceWorkspace.test.tsx`

Expected: `DeviceMiniatureGrid` and `DeviceWorkspace` are missing.

- [ ] **Step 3: Extract the renderable grid and add optional selection**

```tsx
export interface DeviceMiniatureGridProps {
  widgets: Widget[]
  columns: number
  uiScale: number
  selectedWidgetId?: string | null
  confirmedWidgetId?: string | null
  onSelectWidget?: (widget: Widget) => void
  onEditConfig?: (widget: HtmlWidget) => void
}

function selectionLabel(widget: Widget): string {
  const size = widget.size ?? DEFAULT_WIDGET_SIZE[widget.type] ?? 'small'
  return `Selecionar ${widget.label ?? widget.type}, ${widget.type}, tamanho ${size}`
}

export function DeviceMiniatureGrid(props: DeviceMiniatureGridProps) {
  return props.widgets.map(widget => {
    const selectable = Boolean(props.onSelectWidget)
    const selected = widget.id === props.selectedWidgetId
    return (
      <div
        key={widget.id}
        className="device-miniature__cell"
        data-widget-id={widget.id}
        data-selected={selected}
        data-confirmed={widget.id === props.confirmedWidgetId}
        style={{ ...gridPlacement(widget, props.columns), minWidth: 0, minHeight: 0 }}
      >
        <DeviceWidget widget={widget} currentColumns={props.columns} uiScale={props.uiScale} onEditConfig={props.onEditConfig} />
        {selectable && (
          <button
            type="button"
            className="device-miniature__select-target"
            aria-label={selectionLabel(widget)}
            aria-pressed={selected}
            onClick={() => props.onSelectWidget?.(widget)}
          />
        )}
      </div>
    )
  })
}
```

Keep `DeviceMiniature` backward compatible: when selection props are absent, the RightPanel output and config behavior stay unchanged.

- [ ] **Step 4: Implement DeviceWorkspace**

Render the stage and inspector slot in a two-column region. The frame keeps the full physical 800×480 ratio: a 30px-equivalent status rail plus the existing 800×450 `DeviceMiniature` content area. Empty state button must call `onOpenCatalog`; non-empty state passes selection to `DeviceMiniature`.

```tsx
<div className="device-workspace">
  <section className="device-workspace__stage" aria-label="Layout atual do device">
    <div className="device-workspace__screen" data-connected={connected}>
      <div className="device-workspace__status-rail" aria-hidden="true">
        <span>NEXUS</span>
        <span>{connected ? 'DEVICE ONLINE' : 'DEVICE OFFLINE'}</span>
        <span>800 × 480</span>
      </div>
      {widgets.length === 0 ? <EmptyDevice onOpenCatalog={onOpenCatalog} /> : (
        <DeviceMiniature
          widgets={widgets}
          columns={columns}
          uiScale={uiScale}
          selectedWidgetId={selectedWidgetId}
          confirmedWidgetId={confirmedWidgetId}
          onSelectWidget={widget => onSelectWidget(widget.id)}
        />
      )}
    </div>
  </section>
  <aside className="device-workspace__inspector" aria-label="Inspetor do widget">
    {inspector}
  </aside>
</div>
```

- [ ] **Step 5: Connect the workspace to WidgetStudio**

Replace the initial `DeviceMiniature` branch from Task 4 with `DeviceWorkspace`. Keep `selectedWidgetId` in `WidgetStudio` and pass `selectedWidget` to the inspector slot. The catalog CTA changes the tab to `catalog`.

- [ ] **Step 6: Run tests and TypeScript**

Run: `cd apps/desktop && npx vitest run src/components/widgets/DeviceMiniature.test.tsx src/components/widget-studio/DeviceWorkspace.test.tsx src/components/widget-studio/WidgetStudio.test.tsx`

Run: `cd apps/desktop && npx tsc --noEmit`

Expected: PASS.

Review the RightPanel call site to confirm it does not accidentally become selectable.

Suggested commit only if later authorized: `feat: adiciona palco selecionavel do device`

---

### Task 6: Instance inspector and skin-save relocation

**Files:**
- Create: `apps/desktop/src/components/widget-studio/WidgetInspector.tsx`
- Create: `apps/desktop/src/components/widget-studio/WidgetInspector.test.tsx`
- Modify: `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`
- Modify: `apps/desktop/src/components/layout/RightPanel.tsx:284-420,813-924`

**Interfaces:**
- `WidgetInspectorProps`: `widget`, `onResize`, `onRemove`, `onOpenSkins`, `onSkinLibraryChanged`, `onMutationConfirmed`.
- Consumes API wrappers from Task 3 plus `StoredSkinMeta` and supported sizes from Task 1.
- Produces explicit feedback states and three-second destructive confirmation.

- [ ] **Step 1: Write failing inspector-view tests**

Export a pure `WidgetInspectorView` component from the same file. Test it separately from effects:

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetInspectorView } from './WidgetInspector'

it('shows only valid media sizes and explicit appearance actions', () => {
  const markup = renderToStaticMarkup(
    <ThemeProvider>
      <WidgetInspectorView
        widget={{ id: 'media-1', type: 'media_player', label: 'Mídia', size: 'large', _skin_html: '<div />' } as Widget}
        supportedSizes={['large']}
        skinStatus={{ phase: 'ready', saved: false, skin: null }}
        operation={{ phase: 'idle', message: null }}
        removeConfirm={false}
        onResize={vi.fn()}
        onOpenSkins={vi.fn()}
        onRestore={vi.fn()}
        onSave={vi.fn()}
        onRemove={vi.fn()}
      />
    </ThemeProvider>,
  )

  expect(markup).toContain('Mídia')
  expect(markup).toContain('large 2×2')
  expect(markup).toContain('Ver skins compatíveis')
  expect(markup).toContain('Restaurar aparência nativa')
  expect(markup).toContain('Salvar na biblioteca')
  expect(markup).not.toContain('small 1×1')
})
```

Add the non-skinnable regression in the same test file:

```tsx
it('keeps non-skinnable widgets on their native appearance', () => {
  const markup = renderToStaticMarkup(
    <ThemeProvider>
      <WidgetInspectorView
        widget={{ id: 'timer-1', type: 'timer', label: 'Timer', size: 'small' } as Widget}
        supportedSizes={['small', 'medium']}
        skinStatus={{ phase: 'idle', saved: false, skin: null }}
        operation={{ phase: 'idle', message: null }}
        removeConfirm={false}
        onResize={vi.fn()}
        onOpenSkins={vi.fn()}
        onRestore={vi.fn()}
        onSave={vi.fn()}
        onRemove={vi.fn()}
      />
    </ThemeProvider>,
  )

  expect(markup).toContain('Aparência nativa')
  expect(markup).not.toContain('Ver skins compatíveis')
  expect(markup).not.toContain('Salvar na biblioteca')
})
```

- [ ] **Step 2: Run the inspector test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/WidgetInspector.test.tsx`

Expected: FAIL because the component does not exist.

- [ ] **Step 3: Implement view types and explicit operation state**

```ts
export type InspectorOperation = {
  phase: 'idle' | 'pending' | 'success' | 'error'
  message: string | null
}

export type SkinStatus =
  | { phase: 'idle' | 'loading'; saved: false; skin: null }
  | { phase: 'ready'; saved: boolean; skin: StoredSkinMeta | null }
  | { phase: 'error'; saved: false; skin: null; message: string }
```

Render size controls as `aria-pressed` buttons using `formatWidgetSize` from Task 1. Disable only the active/pending operation. Use `role="status"`/`role="alert"` for feedback. Reuse `getSkinSavePresentation` and `shouldShowSkinSaveFeedback` from `src/utils/skinSaveState.ts` so the moved flow preserves its tested duplicate/saved presentation.

- [ ] **Step 4: Implement the stateful inspector container**

- On widget/HTML change, call `requestSkinStatus` only for skinnable widgets that have `_skin_html`.
- Resize: await `onResize`; show success and call `onMutationConfirmed(widget.id)` only when result is `success` (the controller has already observed the matching socket layout).
- Restore: await `requestClearSkin(widget.id)`; on success call `onMutationConfirmed(widget.id)` and report errors instead of swallowing them.
- Save: when the active HTML is unsaved, render a labelled `Nome da skin` input. Trim the value, keep the action disabled while it is empty, call `requestSaveSkin`, handle `duplicate` as informative success, update `SkinStatus` with the returned skin, then call `onSkinLibraryChanged()`.
- Remove: first click enables confirmation for `3_000ms`; second click awaits `onRemove`.
- Clear timers on widget change and unmount.

Mount the container as `<WidgetInspector key={selectedWidget.id} ... />`. The key scopes pending/feedback state to the selected instance, prevents a late response for widget A from appearing on widget B, and still lets the user select another instance while A completes. Within one mounted inspector, disable every mutation that could concurrently affect that same widget until the active operation settles.

- [ ] **Step 5: Remove the duplicate RightPanel skin-save flow**

Delete only:

- `savingWidgetId`, `skinNameInput`, `skinSaving`, `savedSkinsByWidgetId`, `skinSaveFeedback` state;
- status-check effect and `handleSaveSkin`;
- JSX under `SALVAR SKIN`;
- imports used exclusively by that block.

Preserve `DeviceMiniature`, undo/redo, clear-all, metrics and HTML config behavior. Keep `src/utils/skinSaveState.ts` and its test because `WidgetInspector` now consumes those helpers.

- [ ] **Step 6: Wire inspector into DeviceWorkspace**

Pass the selected widget and callbacks. `onOpenSkins` switches to the skins tab without clearing selection. Increment a `skinLibraryRevision` number after save so the library reloads once. `WidgetStudio` owns a short-lived `confirmedWidgetId`: clear it, set it to the confirmed ID on the next animation frame, and reset it after `360ms`; pass it through `DeviceWorkspace`/`DeviceMiniature` so the selection pulse runs once and never represents a pending request. Clear that timer on unmount.

- [ ] **Step 7: Run focused tests and TypeScript**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/WidgetInspector.test.tsx src/utils/skinSaveState.test.ts src/components/widget-studio/WidgetStudio.test.tsx`

Run: `cd apps/desktop && npx tsc --noEmit`

Expected: PASS.

Review `RightPanel.tsx` for unused imports and confirm only the duplicate save UI was removed.

Suggested commit only if later authorized: `feat: adiciona inspetor contextual de widgets`

---

### Task 7: Refactor the catalog into the studio visual system

**Files:**
- Modify: `apps/desktop/src/components/gallery/WidgetGallery.tsx:1-456`
- Create: `apps/desktop/src/components/gallery/WidgetGallery.test.tsx`
- Modify: `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`
- Modify: `apps/desktop/src/components/widget-studio/widget-studio.css`

**Interfaces:**
- `WidgetGallery` keeps its existing four operational props.
- It imports `WIDGET_CATALOG_ITEMS`; it no longer owns page-level header/background/padding.
- It renders one `<section className="studio-catalog">` suitable for the `catalog` tab panel.

- [ ] **Step 1: Write failing structural catalog tests**

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import { ThemeProvider } from '../../contexts/ThemeContext'
import { WidgetGallery } from './WidgetGallery'

it('renders the deterministic catalog as an embedded studio section', () => {
  const markup = renderToStaticMarkup(
    <ThemeProvider>
      <WidgetGallery
        handleQuickAction={vi.fn()}
        removeWidget={vi.fn()}
        deviceWidgets={[{
          id: 'timer-1',
          type: 'timer',
          label: 'Timer 25 min',
          size: 'small',
          mode: 'countdown',
          duration: 1_500,
          remaining: 1_500,
          running: false,
        }]}
        isGenerating={false}
      />
    </ThemeProvider>,
  )

  expect(markup).toContain('studio-catalog')
  expect(markup).toContain('Adicionar componentes nativos')
  expect(markup).toContain('Controle de Mídia')
  expect(markup).toContain('Deck de Programas')
  expect(markup).toContain('Timer 25 min')
  expect(markup).toContain('no device')
  expect(markup).not.toContain('Galeria de Widgets')
})
```

- [ ] **Step 2: Run the test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/gallery/WidgetGallery.test.tsx`

Expected: FAIL because the current page shell/title differs.

- [ ] **Step 3: Move behavior-preserving data imports**

Remove local `GalleryItem` and `GALLERY_ITEMS`; import `WIDGET_CATALOG_ITEMS`. Keep the existing feedback timers, singleton/multi-instance logic, size selection, modal and direct actions unchanged.

- [ ] **Step 4: Replace inline page/card styles with semantic classes**

Use this structure:

```tsx
<section className="studio-catalog" aria-labelledby="studio-catalog-title">
  <header className="studio-section-heading">
    <div>
      <span className="widget-studio__eyebrow">Componentes validados</span>
      <h2 id="studio-catalog-title">Adicionar componentes nativos</h2>
      <p>Escolha o tamanho antes de adicionar. Variações de conteúdo continuam no Assistente.</p>
    </div>
  </header>
  <div className="studio-card-grid studio-card-grid--catalog">
    {/* existing cards, now with studio-card/studio-card__* classes */}
  </div>
</section>
```

Keep dynamic accent colors, preview size and animation delay as CSS variables/inline values only where data-driven.

- [ ] **Step 5: Mount the catalog tab**

In `WidgetStudio`, render `WidgetGallery` when `activeTab === 'catalog'`, passing the original controller props. Keep the component mounted only for the active tab; losing transient size selection matches the previous page navigation behavior.

- [ ] **Step 6: Run tests and TypeScript**

Run: `cd apps/desktop && npx vitest run src/components/gallery/WidgetGallery.test.tsx src/components/widget-studio/widgetCatalog.test.ts src/components/widget-studio/WidgetStudio.test.tsx`

Run: `cd apps/desktop && npx tsc --noEmit`

Expected: PASS.

Review that every existing catalog item, quick action and size list survived the extraction.

Suggested commit only if later authorized: `refactor: integra catalogo ao estudio de widgets`

---

### Task 8: Contextual skin library with honest async states

**Files:**
- Create: `apps/desktop/src/components/widget-studio/SkinDetailDialog.tsx`
- Create: `apps/desktop/src/components/widget-studio/SkinDetailDialog.test.tsx`
- Create: `apps/desktop/src/components/skins/skinLibraryState.ts`
- Create: `apps/desktop/src/components/skins/skinLibraryState.test.ts`
- Modify: `apps/desktop/src/components/skins/SkinsGallery.tsx:1-474`
- Create: `apps/desktop/src/components/skins/SkinsGallery.test.tsx`
- Modify: `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`

**Interfaces:**
- `SkinsGalleryProps`: `deviceWidgets`, `targetWidget`, `reloadToken`, `onOpenDevice`, `onMutationConfirmed`.
- `SkinLibraryState` preserves previous data on refresh failure.
- Apply always consumes `targetWidget.id`; never calls `find` by type.
- `SkinDetailDialog` consumes `skin`, `html`, `open`, `onClose`, `returnFocusRef`.

- [ ] **Step 1: Write failing reducer tests**

```ts
import { describe, expect, it } from 'vitest'
import { INITIAL_SKIN_LIBRARY_STATE, skinLibraryReducer } from './skinLibraryState'

it('keeps previous skins when refresh fails', () => {
  const loading = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 1 })
  const ready = skinLibraryReducer(loading, {
    type: 'success',
    requestId: 1,
    skins: [{ id: 'skin-1', name: 'Terminal', widget_type: 'media_player', created_at: '2026-08-26', html_length: 120 }],
    htmls: { 'skin-1': '<div />' },
  })
  const refreshing = skinLibraryReducer(ready, { type: 'request', requestId: 2 })
  const stale = skinLibraryReducer(refreshing, { type: 'failure', requestId: 2 })

  expect(stale.phase).toBe('ready')
  expect(stale.skins).toHaveLength(1)
  expect(stale.refreshError).toBe('Não foi possível atualizar as skins. Dados anteriores preservados.')
})

it('shows an actionable error when the initial load fails', () => {
  const loading = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 1 })
  const failed = skinLibraryReducer(loading, { type: 'failure', requestId: 1 })
  expect(failed.phase).toBe('error')
  expect(failed.skins).toEqual([])
})

it('ignores a response from an older request', () => {
  const current = skinLibraryReducer(INITIAL_SKIN_LIBRARY_STATE, { type: 'request', requestId: 2 })
  const stale = skinLibraryReducer(current, {
    type: 'success',
    requestId: 1,
    skins: [{ id: 'old', name: 'Antiga', widget_type: 'media_player', created_at: '2026-08-26', html_length: 1 }],
    htmls: {},
  })
  expect(stale).toBe(current)
})
```

- [ ] **Step 2: Run the reducer test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/skins/skinLibraryState.test.ts`

Expected: FAIL because the reducer does not exist.

- [ ] **Step 3: Implement the reducer**

Use phases `loading | ready | error`, store `skins`, `htmls`, `refreshing` and `refreshError`. Ignore stale responses with an integer `requestId`, following the proven Metrics reducer pattern.

```ts
import type { SkinMeta } from '../widget-studio/widgetStudioState'

export interface SkinLibraryState {
  phase: 'loading' | 'ready' | 'error'
  skins: SkinMeta[]
  htmls: Record<string, string>
  refreshing: boolean
  refreshError: string | null
  activeRequestId: number
}

export type SkinLibraryAction =
  | { type: 'request'; requestId: number }
  | { type: 'success'; requestId: number; skins: SkinMeta[]; htmls: Record<string, string> }
  | { type: 'failure'; requestId: number }

export const INITIAL_SKIN_LIBRARY_STATE: SkinLibraryState = {
  phase: 'loading',
  skins: [],
  htmls: {},
  refreshing: false,
  refreshError: null,
  activeRequestId: 0,
}

export function skinLibraryReducer(state: SkinLibraryState, action: SkinLibraryAction): SkinLibraryState {
  if (action.type !== 'request' && action.requestId !== state.activeRequestId) return state

  switch (action.type) {
    case 'request':
      return {
        ...state,
        phase: state.skins.length > 0 ? 'ready' : 'loading',
        refreshing: state.skins.length > 0,
        refreshError: null,
        activeRequestId: action.requestId,
      }
    case 'success':
      return {
        phase: 'ready',
        skins: action.skins,
        htmls: action.htmls,
        refreshing: false,
        refreshError: null,
        activeRequestId: action.requestId,
      }
    case 'failure':
      return state.skins.length > 0
        ? {
            ...state,
            phase: 'ready',
            refreshing: false,
            refreshError: 'Não foi possível atualizar as skins. Dados anteriores preservados.',
          }
        : { ...state, phase: 'error', refreshing: false, refreshError: null }
  }
}
```

- [ ] **Step 4: Write failing accessible-dialog test**

Use this server-renderable structural test; browser verification in Task 10 covers the interactive focus loop:

```tsx
import { createRef } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import type { SkinMeta } from './widgetStudioState'
import { SkinDetailDialog } from './SkinDetailDialog'

it('exposes an accessible labelled skin detail dialog', () => {
  const skin: SkinMeta = {
    id: 'skin-1',
    name: 'Terminal Vivo',
    widget_type: 'media_player',
    created_at: '2026-08-26',
    html_length: 120,
    description: 'Prompt de referência do visual.',
  }
  const markup = renderToStaticMarkup(
    <SkinDetailDialog
      open
      skin={skin}
      html="<div>preview</div>"
      onClose={vi.fn()}
      returnFocusRef={createRef<HTMLButtonElement>()}
    />,
  )

  expect(markup).toContain('role="dialog"')
  expect(markup).toContain('aria-modal="true"')
  expect(markup).toContain('aria-labelledby="skin-detail-title"')
  expect(markup).toContain('Terminal Vivo')
  expect(markup).toContain('Prompt de referência do visual.')
  expect(markup).toContain('Fechar detalhes')
})
```

The implementation must copy the focus trap/return pattern from `MetricsHelpDialog`, not just its visual CSS.

- [ ] **Step 5: Implement SkinDetailDialog**

Move `SkinPreviewLarge` and detail copy from `SkinsGallery`. Add:

- `role="dialog"`, `aria-modal="true"`, `aria-labelledby`;
- initial focus on close button;
- Escape close;
- Tab/Shift+Tab trap;
- return focus on close;
- backdrop click only when `event.target === event.currentTarget`.

- [ ] **Step 6: Write failing SkinsGallery view tests**

Export a pure `SkinsGalleryView` and test three states:

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import type { Widget } from 'shared-types'
import type { SkinMeta, SkinFilterKey } from '../widget-studio/widgetStudioState'
import { SkinsGalleryView, type SkinsGalleryViewProps } from './SkinsGallery'

const deckSkin: SkinMeta = {
  id: 'deck-skin', name: 'Casa Neon', widget_type: 'button_grid', created_at: '2026-08-26', html_length: 120,
}
const mediaSkin: SkinMeta = {
  id: 'media-skin', name: 'Player Terminal', widget_type: 'media_player', created_at: '2026-08-26', html_length: 160,
}

function renderSkinView({
  targetWidget = null,
  filter = 'all',
  skins = [],
  phase = 'ready',
  refreshError = null,
}: {
  targetWidget?: Widget | null
  filter?: SkinFilterKey
  skins?: SkinMeta[]
  phase?: 'loading' | 'ready' | 'error'
  refreshError?: string | null
} = {}) {
  const props: SkinsGalleryViewProps = {
    state: {
      phase,
      skins,
      htmls: {},
      refreshing: false,
      refreshError,
      activeRequestId: 1,
    },
    targetWidget,
    filter,
    busySkinId: null,
    deleteConfirmSkinId: null,
    selectedSkinId: null,
    feedbackBySkinId: {},
    onFilterChange: vi.fn(),
    onApply: vi.fn(),
    onDelete: vi.fn(),
    onOpenDetail: vi.fn(),
    onClearTarget: vi.fn(),
    onOpenDevice: vi.fn(),
    onRetry: vi.fn(),
  }
  return renderToStaticMarkup(<SkinsGalleryView {...props} />)
}

it('uses the selected instance as the explicit skin target', () => {
  const markup = renderSkinView({
    targetWidget: { id: 'deck-second', type: 'button_grid', label: 'Casa', buttons: [], columns: 2 } as Widget,
    filter: 'compatible',
    skins: [deckSkin, mediaSkin],
  })
  expect(markup).toContain('Aplicar em Casa')
  expect(markup).toContain('Compatíveis')
  expect(markup).toContain(deckSkin.name)
  expect(markup).not.toContain(mediaSkin.name)
})

it('keeps all skins visible without a target', () => {
  const markup = renderSkinView({ targetWidget: null, filter: 'all', skins: [deckSkin, mediaSkin] })
  expect(markup).toContain(deckSkin.name)
  expect(markup).toContain(mediaSkin.name)
  expect(markup).toContain('Selecione um widget para aplicar')
})

it('renders initial and preserved-data failures distinctly', () => {
  expect(renderSkinView({ phase: 'error' })).toContain('Tentar novamente')
  expect(renderSkinView({ phase: 'ready', refreshError: 'Dados anteriores preservados.', skins: [deckSkin] }))
    .toContain('Dados anteriores preservados')
})

it('gives an empty library one concrete next action', () => {
  const markup = renderSkinView({ phase: 'ready', skins: [] })
  expect(markup).toContain('Sua biblioteca ainda está vazia')
  expect(markup).toContain('Ver widgets ativos')
})
```

Define the view contract beside the component so render-only tests do not need effects:

```ts
export interface SkinCardFeedback {
  phase: 'idle' | 'pending' | 'success' | 'error'
  message: string | null
}

export interface SkinsGalleryViewProps {
  state: SkinLibraryState
  targetWidget: Widget | null
  filter: SkinFilterKey
  busySkinId: string | null
  deleteConfirmSkinId: string | null
  selectedSkinId: string | null
  feedbackBySkinId: Record<string, SkinCardFeedback>
  onFilterChange: (filter: SkinFilterKey) => void
  onApply: (skin: SkinMeta) => void
  onDelete: (skin: SkinMeta) => void
  onOpenDetail: (skin: SkinMeta) => void
  onClearTarget: () => void
  onOpenDevice: () => void
  onRetry: () => void
}
```

- [ ] **Step 7: Refactor async behavior and targeting**

- Replace inline fetches with Task 3 wrappers.
- Load list and details under reducer request IDs.
- Initialize filter as `compatible` only for a skinnable target; otherwise `all`.
- When the target changes, update filter but keep the full-library toggle available.
- In the full library, incompatible cards remain visible but use text plus disabled state (`Tipo incompatível`); without a target they use `Selecione um widget para aplicar`. Color is never the sole cue.
- `applySkin(skin)` must return early unless `targetWidget` exists and types match, then await `requestApplySkin(skin.id, targetWidget.id)`.
- After a successful apply response, call `onMutationConfirmed(capturedTargetId)`; never pulse on transport or structured backend failure.
- Capture the target ID at request start and keep it in the operation key (`${targetId}:${skin.id}`). If selection changes before completion, do not render the old target's success/error on the new target; the backend mutation still completes against the captured explicit ID.
- Delete uses a first click to expose a three-second confirmation explaining that widgets already using the HTML remain unchanged; the second click awaits `requestDeleteSkin`. Clear awaits `requestClearSkin`. Both set per-card/per-target operation state and clean their timers on unmount.
- Do not set `applied=true` before the request succeeds.

- [ ] **Step 8: Mount the skins tab**

Pass `selectedWidget`, `skinLibraryRevision`, `onOpenDevice={() => setActiveTab('device')}` and the same `onMutationConfirmed` callback from `WidgetStudio`. The library receives all `deviceWidgets` only to render layout context/counts; it may not derive an apply target with `find`.

- [ ] **Step 9: Run skin tests and TypeScript**

Run: `cd apps/desktop && npx vitest run src/components/skins/skinLibraryState.test.ts src/components/skins/SkinsGallery.test.tsx src/components/widget-studio/SkinDetailDialog.test.tsx src/components/widget-studio/widgetStudioApi.test.ts`

Run: `cd apps/desktop && npx tsc --noEmit`

Expected: PASS.

Review with `rg -n "catch \{ /\* noop \*/ \}|deviceWidgets\.find\(w => w\.type === skin\.widget_type\)" apps/desktop/src/components/skins` and expect no matches.

Suggested commit only if later authorized: `refactor: torna biblioteca de skins contextual e confiavel`

---

### Task 9: Complete Nexus visual system, motion and accessibility

**Files:**
- Modify: `apps/desktop/src/components/widget-studio/widget-studio.css`
- Modify: `apps/desktop/src/components/widget-studio/widgetStudioTheme.ts`
- Modify: `apps/desktop/src/components/widget-studio/WidgetStudio.tsx`
- Modify: `apps/desktop/src/components/widget-studio/DeviceWorkspace.tsx`
- Modify: `apps/desktop/src/components/widget-studio/WidgetInspector.tsx`
- Modify: `apps/desktop/src/components/gallery/WidgetGallery.tsx`
- Modify: `apps/desktop/src/components/skins/SkinsGallery.tsx`
- Modify: `apps/desktop/src/components/widget-studio/SkinDetailDialog.tsx`
- Create: `apps/desktop/src/components/widget-studio/widgetStudioStyle.test.ts`

**Interfaces:**
- `studioThemeVariables(T)` maps Theme to CSS custom properties.
- CSS classes are scoped below `.widget-studio`.
- Motion names: `studio-enter`, `studio-panel-enter`, `studio-selection-pulse`, `studio-tab-enter`.

- [ ] **Step 1: Write failing CSS contract test**

```ts
import { describe, expect, it } from 'vitest'
import studioCss from './widget-studio.css?raw'

describe('widget studio visual contract', () => {
  it('contains responsive, focus and reduced-motion rules', () => {
    expect(studioCss).toContain('.widget-studio')
    expect(studioCss).toContain('.device-miniature__cell[data-selected="true"]')
    expect(studioCss).toContain('.device-miniature__cell[data-confirmed="true"]')
    expect(studioCss).toContain(':focus-visible')
    expect(studioCss).toContain('@media (max-width: 1099px)')
    expect(studioCss).toContain('@media (prefers-reduced-motion: reduce)')
    expect(studioCss).toContain('@keyframes studio-panel-enter')
    expect(studioCss).toContain('@keyframes studio-selection-pulse')
    expect(studioCss).toContain('@keyframes studio-tab-enter')
  })

  it('uses the real studio motion names instead of the missing msgIn keyframe', () => {
    expect(studioCss).toContain('@keyframes studio-enter')
    expect(studioCss).not.toContain('animation: msgIn')
  })
})
```

- [ ] **Step 2: Run the style test and verify RED**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio/widgetStudioStyle.test.ts`

Expected: FAIL until the complete CSS contract exists.

- [ ] **Step 3: Map theme variables explicitly**

```ts
import type { CSSProperties } from 'react'
import type { Theme } from '../../themes'

export function studioThemeVariables(T: Theme): CSSProperties {
  return {
    '--studio-bg': T.bg,
    '--studio-device-canvas': T.bg,
    '--studio-surface': T.s1,
    '--studio-surface-raised': T.s2,
    '--studio-surface-soft': T.s3,
    '--studio-border': T.border,
    '--studio-border-strong': T.borderV,
    '--studio-text': T.t1,
    '--studio-muted': T.t2,
    '--studio-subdued': T.t3,
    '--studio-accent': T.violet,
    '--studio-signal': T.cyan,
    '--studio-success': T.green,
    '--studio-warning': T.amber,
    '--studio-danger': T.rose,
    '--studio-display': "'Outfit', 'Inter', sans-serif",
    '--studio-body': "'Inter', -apple-system, BlinkMacSystemFont, sans-serif",
    '--studio-mono': T.mono,
    '--studio-shadow': T.shadow,
  } as CSSProperties
}
```

- [ ] **Step 4: Implement the asymmetric stage and signature trace**

- Page inner max-width `1380px`, fluid padding `clamp(22px, 3vw, 42px)`.
- Wide workspace columns `minmax(0, 1fr) minmax(280px, 340px)`.
- Stage surface uses theme variables, a subtle grid tied to real columns, 14–16px radius and one shadow.
- Selected cell uses outline plus `::after` horizontal signal trace clipped at the stage edge.
- Inspector header repeats the signal dot; do not add a second decorative glow system.

- [ ] **Step 5: Implement restrained motion**

```css
@keyframes studio-enter {
  from { opacity: 0; transform: translateY(8px); }
  to { opacity: 1; transform: translateY(0); }
}

@keyframes studio-selection-pulse {
  0% { box-shadow: 0 0 0 0 color-mix(in srgb, var(--studio-signal) 34%, transparent); }
  100% { box-shadow: 0 0 0 8px transparent; }
}

@keyframes studio-panel-enter {
  from { opacity: 0; transform: translateX(6px); }
  to { opacity: 1; transform: translateX(0); }
}

@keyframes studio-tab-enter {
  from { opacity: 0; }
  to { opacity: 1; }
}

.device-miniature__cell[data-confirmed="true"] {
  animation: studio-selection-pulse 360ms ease-out both;
}
```

Use one orchestrated entry: header `0ms`, tabs `60ms`, workspace/cards `110ms`; cap card staggering after index 8. Remove all references to the nonexistent `msgIn` animation in refactored components.

- [ ] **Step 6: Add focus, responsive and reduced-motion rules**

All studio text and control dimensions that scale for accessibility use `calc(<base> * var(--ui-scale, 1))`; keep the 800×480 preview geometry itself unscaled except for its existing fit transform.

```css
.widget-studio :where(button, [role="tab"]):focus-visible {
  outline: 2px solid var(--studio-signal);
  outline-offset: 3px;
}

@media (max-width: 1099px) {
  .device-workspace { grid-template-columns: 1fr; }
  .device-miniature__cell[data-selected="true"]::after { display: none; }
}

@media (max-width: 759px) {
  .widget-studio__header { align-items: flex-start; flex-direction: column; }
  .widget-studio__tabs { overflow-x: auto; }
  .studio-card-grid { grid-template-columns: 1fr; }
}

@media (prefers-reduced-motion: reduce) {
  .widget-studio *,
  .widget-studio *::before,
  .widget-studio *::after {
    animation-duration: 0.01ms !important;
    animation-iteration-count: 1 !important;
    scroll-behavior: auto !important;
    transition-duration: 0.01ms !important;
  }
  .device-miniature__cell[data-selected="true"]::after { display: none; }
}
```

- [ ] **Step 7: Remove remaining inline design duplication**

Keep inline styles only for runtime values: theme CSS variable map, preview scale/dimensions, accent color, grid placement and capped animation delay. Move static padding, radii, font sizes, borders, transitions and layout to the scoped stylesheet.

In `DeviceMiniature`, replace the fixed outer `background: '#050507'` with `background: 'var(--studio-device-canvas, #050507)'`: the studio supplies the themed variable while existing RightPanel callers retain their current fallback. Skin-card and detail-preview containers must likewise use `--studio-surface-*`; the isolated iframe may keep its own validated skin HTML and injected device tokens.

- [ ] **Step 8: Run style, component, TypeScript and lint checks**

Run: `cd apps/desktop && npx vitest run src/components/widget-studio src/components/gallery/WidgetGallery.test.tsx src/components/skins`

Run: `cd apps/desktop && npx tsc --noEmit`

Run: `cd apps/desktop && npx eslint src/components/widget-studio src/components/gallery/WidgetGallery.tsx src/components/skins/SkinsGallery.tsx src/components/widgets/DeviceMiniature.tsx src/components/layout/RightPanel.tsx src/App.tsx`

Expected: PASS. Fix `react-refresh/only-export-components` by moving any non-component helper into `widgetStudioState.ts`, `widgetStudioApi.ts` or `widgetStudioTheme.ts`, never by disabling the rule.

Review visual restraint: one stage shadow, one selected trace, no gratuitous gradient hero, no always-on animation across all cards.

Suggested commit only if later authorized: `feat: aplica identidade visual ao estudio de widgets`

---

### Task 10: Integration, regression and visual verification

**Files:**
- Modify only files needed to fix evidence-backed integration failures.
- Update: `docs/superpowers/plans/2026-08-26-widget-studio.md` checkboxes during execution.

**Interfaces:**
- Verifies the complete spec; produces no new feature surface.

- [ ] **Step 1: Run the full desktop test suite**

Run: `cd apps/desktop && npx vitest run`

Expected: all desktop tests pass. Record exact file/test counts.

- [ ] **Step 2: Run desktop TypeScript, repository lint and build**

Run: `cd apps/desktop && npx tsc --noEmit`

Run: `npm run lint`

Run: `npm run build`

Expected: exit code 0. If build rewrites tracked `packages/shared-types/dist/*` without source changes, do not include those generated diffs.

- [ ] **Step 3: Run focused backend and complete backend suites**

Run: `cd services/nexus-core && python -m pytest tests/test_widget_direct_actions.py tests/test_layout_ops.py tests/test_stores.py -v`

Then: `cd services/nexus-core && python -m pytest tests/ -v`

Expected: all tests pass; report warnings separately.

- [ ] **Step 4: Start the real development stack**

Run from the repository root: `npm run start`

Confirm the backend entrypoint resolves to `uvicorn main:socket_app --reload --port 8000`, not `main:app`.

- [ ] **Step 5: Validate the user journeys in a browser**

At minimum verify:

1. Sidebar contains Widgets and no separate Skins item.
2. Widgets opens in `No device` with the real current layout.
3. Mouse and keyboard selection update the exact inspector target.
4. Resize succeeds only for offered sizes and visibly updates after backend/socket confirmation.
5. Remove uses three-second confirmation.
6. Catalog add, duplicate and remove feedback remain correct.
7. Skins without a target shows the full library.
8. A selected media/monitor/deck filters to compatible skins but `Todas` remains available.
9. Applying a skin targets the selected ID, including the second of two decks.
10. Backend-offline/apply failure shows an error and never `✓ Aplicada`.
11. Saving an active skin occurs in the inspector; the old RightPanel block is absent.
12. Detail dialog supports focus, Tab loop, Escape and return focus.

- [ ] **Step 6: Validate visual states**

Capture/inspect at least:

- dark iOS, light iOS and mono themes;
- viewport ≥1200px, around 900px and <760px;
- populated layout and empty layout;
- populated skins, empty skins, initial error and stale refresh;
- default motion and emulated `prefers-reduced-motion: reduce`;
- `--ui-scale` at 1 and 1.3.

Check contrast, clipping, target trace alignment, scroll containment, keyboard focus, card density and iframe previews.

- [ ] **Step 7: Audit final diff**

Run: `git status --short`

Run: `git diff --check`

Run: `git diff --stat`

Run targeted searches:

```text
rg -n "activePage === 'skins'|page: 'skins'|Galeria de Widgets|Galeria de Skins|animation: 'msgIn|catch \{ /\* noop \*/ \}" apps/desktop/src
```

Expected: no obsolete route/title/missing-animation/silent-catch matches in the refactored flow. Review the entire diff and exclude unrelated or generated changes.

- [ ] **Step 8: Report completion without publishing**

Report:

- what changed visually and functionally;
- exact checks and counts;
- visual scenarios actually inspected;
- anything unverified;
- current git status.

Do not commit or push. If the user later authorizes publication, suggested final commit grouping is:

- `feat: cria estudio unificado de widgets`
- optional separate backend commit: `feat: adiciona resize direto e validado de widgets`
