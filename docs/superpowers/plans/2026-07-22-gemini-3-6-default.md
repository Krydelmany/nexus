# Gemini 3.6 Flash Default Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Adicionar o Gemini 3.6 Flash ao catálogo do Nexus, torná-lo o modelo inicial e preservar o Gemini 3.5 Flash como fallback.

**Architecture:** A fonte única dos modelos continuará sendo `GEMINI_MODELS` em `llm.py`. A API e o desktop já consomem esse dicionário dinamicamente, então nenhuma alteração de contrato ou frontend é necessária.

**Tech Stack:** Python 3.10+, pytest, Google Gen AI SDK.

## Global Constraints

- Usar exatamente o identificador estável `gemini-3.6-flash` e o rótulo `3.6 Flash`.
- Manter `_FALLBACK_MODEL` como `gemini-3.5-flash`.
- Preservar todos os modelos existentes.
- Não realizar chamadas reais e faturáveis ao Gemini.
- Conforme `AGENTS.md`, o novo teste unitário permanece local e não entra em commit.

---

### Task 1: Catálogo, padrão e fallback do Gemini

**Files:**
- Create locally: `services/nexus-core/tests/test_model_config.py`
- Modify: `services/nexus-core/llm.py:21-40`

**Interfaces:**
- Consumes: `GEMINI_MODELS: dict[str, str]`, `_DEFAULT_MODEL: str`, `_FALLBACK_MODEL: str`, `get_current_model() -> str`.
- Produces: catálogo contendo `gemini-3.6-flash`, modelo inicial `gemini-3.6-flash` e fallback `gemini-3.5-flash`.

- [ ] **Step 1: Escrever o teste que descreve a configuração desejada**

```python
from llm import GEMINI_MODELS, _DEFAULT_MODEL, _FALLBACK_MODEL, get_current_model


def test_gemini_3_6_is_available_and_is_the_initial_model():
    assert GEMINI_MODELS["gemini-3.6-flash"] == "3.6 Flash"
    assert _DEFAULT_MODEL == "gemini-3.6-flash"
    assert get_current_model() == "gemini-3.6-flash"


def test_gemini_3_5_remains_available_as_fallback():
    assert GEMINI_MODELS["gemini-3.5-flash"] == "3.5 Flash"
    assert _FALLBACK_MODEL == "gemini-3.5-flash"
```

- [ ] **Step 2: Executar o teste e confirmar RED**

Run: `services/nexus-core/.venv/Scripts/python.exe -m pytest tests/test_model_config.py -v` em `services/nexus-core`.

Expected: FAIL porque `GEMINI_MODELS` ainda não contém `gemini-3.6-flash` e `_DEFAULT_MODEL` ainda aponta para `gemini-3.5-flash`.

- [ ] **Step 3: Fazer a alteração mínima em `llm.py`**

```python
GEMINI_MODELS: dict[str, str] = {
    'gemini-3.6-flash': '3.6 Flash',
    'gemini-3.5-flash': '3.5 Flash',
    # modelos existentes permanecem sem alteração
}

_DEFAULT_MODEL: str = 'gemini-3.6-flash'
_FALLBACK_MODEL: str = 'gemini-3.5-flash'
```

Atualizar o comentário adjacente para registrar que 3.6 Flash é GA desde 21/jul/2026 e que 3.5 Flash permanece como fallback independente.

- [ ] **Step 4: Executar o teste direcionado e confirmar GREEN**

Run: `services/nexus-core/.venv/Scripts/python.exe -m pytest tests/test_model_config.py -v` em `services/nexus-core`.

Expected: `2 passed`.

- [ ] **Step 5: Executar a suíte relevante do backend**

Run: `services/nexus-core/.venv/Scripts/python.exe -m pytest tests/ -v` em `services/nexus-core`.

Expected: todos os testes passam sem realizar chamadas reais ao Gemini.

- [ ] **Step 6: Verificar o diff final**

Run: `git diff --check` e `git status --short` na raiz do repositório.

Expected: sem erros de whitespace; `llm.py`, o plano e o teste local são as únicas mudanças relacionadas à implementação.
