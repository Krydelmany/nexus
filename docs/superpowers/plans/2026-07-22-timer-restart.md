# Timer Restart Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Permitir que um timer concluído seja restaurado à duração original e iniciado com um único toque.

**Architecture:** O plugin ganha uma ação atômica de instância `timer.restart` e encerra `running` no mesmo tick que chega a zero. O device deriva o estado concluído dos dados do widget, apresenta uma mensagem própria e escolhe entre `timer.restart` e `timer.toggle` por uma função pura testável.

**Tech Stack:** Python 3.10+, pytest, React 19, TypeScript 5.9, Vitest 4.

## Global Constraints

- Preservar `timer.reset` como restauração pausada.
- Não adicionar som, notificação, repetição automática ou edição de duração.
- Usar tipos de `shared-types`; não usar `any`.
- Não adicionar dependências.
- Os testes unitários permanecem locais, conforme a convenção atual do repositório.

---

### Task 1: Reinício atômico no plugin

**Files:**
- Create: `services/nexus-core/tests/test_timer.py`
- Modify: `services/nexus-core/plugins/timer.py`

**Interfaces:**
- Consumes: `TimerPlugin.execute(action: str, args: dict) -> dict` e `TimerPlugin.on_tick(widget_state: dict) -> dict`.
- Produces: ação de instância `restart`, que retorna `{"status": "widget_update", "widget": {...}}` com `remaining == duration` e `running is True`.

- [ ] **Step 1: Escrever testes falhos do backend**

```python
import asyncio
from plugins.timer import TimerPlugin

def _run(coro):
    return asyncio.run(coro)

def test_restart_restores_duration_and_starts():
    widget = {"id": "timer_1", "type": "timer", "duration": 60, "remaining": 0, "running": False}
    result = _run(TimerPlugin().execute("restart", {"widget_state": widget}))
    assert result["status"] == "widget_update"
    assert result["widget"]["remaining"] == 60
    assert result["widget"]["running"] is True

def test_restart_rejects_missing_or_invalid_duration():
    plugin = TimerPlugin()
    assert _run(plugin.execute("restart", {}))["status"] == "error"
    invalid = {"id": "timer_1", "type": "timer", "duration": 0, "remaining": 0, "running": False}
    assert _run(plugin.execute("restart", {"widget_state": invalid}))["status"] == "error"

def test_last_tick_stops_at_zero():
    widget = {"id": "timer_1", "type": "timer", "duration": 60, "remaining": 1, "running": True}
    result = _run(TimerPlugin().on_tick(widget))
    assert result["remaining"] == 0
    assert result["running"] is False
```

- [ ] **Step 2: Executar RED**

Run: `services/nexus-core/.venv/Scripts/python.exe -m pytest services/nexus-core/tests/test_timer.py -v`

Expected: falhas porque `restart` é desconhecida e o último tick ainda mantém `running: true`.

- [ ] **Step 3: Implementar o backend mínimo**

Adicionar `restart` a `get_actions()`. Em `execute()`, validar `widget_state` e uma `duration` numérica positiva, copiar o widget, definir `remaining = int(duration)` e `running = True`, e retornar `widget_update`. Em `on_tick()`, ao decrementar o último segundo, definir `remaining = 0` e `running = False` na mesma resposta.

- [ ] **Step 4: Executar GREEN**

Run: `services/nexus-core/.venv/Scripts/python.exe -m pytest services/nexus-core/tests/test_timer.py -v`

Expected: `3 passed`.

### Task 2: Estado concluído no device

**Files:**
- Create: `apps/device/src/components/widgets/TimerWidget.test.tsx`
- Create: `apps/device/src/components/widgets/timerWidgetLogic.ts`
- Modify: `apps/device/src/components/widgets/TimerWidget.tsx`

**Interfaces:**
- Consumes: `TimerWidgetData` e `ActionPayload` de `shared-types`.
- Produces: `getTimerTapAction(widget: TimerWidgetData): ActionPayload`, usado pelo `onClick`.

- [ ] **Step 1: Escrever testes falhos do device**

```tsx
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it, vi } from 'vitest'
import type { TimerWidget as TimerWidgetData } from 'shared-types'
import { TimerWidget } from './TimerWidget'
import { getTimerTapAction } from './timerWidgetLogic'

const makeTimer = (overrides: Partial<TimerWidgetData> = {}): TimerWidgetData => ({
  id: 'timer_1', type: 'timer', mode: 'countdown', duration: 60,
  remaining: 60, running: false, ...overrides,
})

describe('TimerWidget completion', () => {
  it('shows the completed status at zero', () => {
    const markup = renderToStaticMarkup(
      <TimerWidget widget={makeTimer({ remaining: 0 })} onAction={vi.fn()} />
    )
    expect(markup).toContain('Finalizado · toque para reiniciar')
  })

  it('restarts a completed timer and toggles an unfinished timer', () => {
    expect(getTimerTapAction(makeTimer({ remaining: 0 })).command).toBe('timer.restart')
    expect(getTimerTapAction(makeTimer({ remaining: 30 })).command).toBe('timer.toggle')
  })
})
```

- [ ] **Step 2: Executar RED**

Run: `npm exec --workspace=device vitest run -- src/components/widgets/TimerWidget.test.tsx`

Expected: falha porque a função e o texto de conclusão não existem.

- [ ] **Step 3: Implementar o device mínimo**

Adicionar:

```tsx
export function getTimerTapAction(widget: TimerWidgetData): ActionPayload {
  const command = (widget.remaining ?? 0) <= 0 && !widget.running
    ? 'timer.restart'
    : 'timer.toggle'
  return { command, args: { widget_state: widget } }
}
```

No componente, derivar `isFinished = displayed <= 0 && !isRunning`, usar `getTimerTapAction(widget)` no clique e renderizar `Finalizado · toque para reiniciar` no estado concluído.

- [ ] **Step 4: Executar GREEN**

Run: `npm exec --workspace=device vitest run -- src/components/widgets/TimerWidget.test.tsx`

Expected: `2 passed`.

### Task 3: Verificação integrada

**Files:**
- Verify: `services/nexus-core/plugins/timer.py`
- Verify: `apps/device/src/components/widgets/TimerWidget.tsx`

**Interfaces:**
- Consumes: `timer.restart` registrada no backend e emitida pelo device.
- Produces: fluxo completo sem regressões de testes, tipos ou lint.

- [ ] **Step 1: Rodar suites relacionadas**

Run: `services/nexus-core/.venv/Scripts/python.exe -m pytest services/nexus-core/tests/test_timer.py services/nexus-core/tests/test_command_registry.py -v`

Run: `npm exec --workspace=device vitest run -- src/components/widgets/TimerWidget.test.tsx`

Expected: todos os testes passam.

- [ ] **Step 2: Validar tipos e lint**

Run: `npm exec --workspace=device tsc -- --noEmit`

Run: `npm exec --workspace=device eslint -- src/components/widgets/TimerWidget.tsx`

Expected: ambos encerram com exit code 0.

- [ ] **Step 3: Revisar e versionar somente a funcionalidade**

```powershell
git diff --check -- services/nexus-core/plugins/timer.py apps/device/src/components/widgets/TimerWidget.tsx
git diff -- services/nexus-core/plugins/timer.py apps/device/src/components/widgets/TimerWidget.tsx
git add -- services/nexus-core/plugins/timer.py apps/device/src/components/widgets/TimerWidget.tsx docs/superpowers/plans/2026-07-22-timer-restart.md
git commit -m "feat: permite reiniciar timer concluido"
```

Não adicionar os arquivos de teste ao commit, conforme a convenção do repositório.
