# Nexus — Agent Guide

Nexus is a Computer Engineering TCC project: an AI-driven reconfigurable IoT interface where a Python backend orchestrates widgets/plugins and a Raspberry Pi acts as the physical touch device.

This file contains only repository-wide instructions that coding agents need frequently.
Detailed architecture and domain documentation live under `docs/` and must be read only when relevant to the task.

## Core stack

| Area              | Technology                         | Path                         |
| ----------------- | ---------------------------------- | ---------------------------- |
| Device            | React 19 + TypeScript + Vite       | `apps/device`                |
| Desktop           | React 19 + TypeScript + Vite       | `apps/desktop`               |
| Shared contracts  | TypeScript                         | `packages/shared-types`      |
| Backend           | Python 3.10+ + FastAPI + Socket.IO | `services/nexus-core`        |
| LLM orchestration | Gemini Function Calling            | `services/nexus-core/llm.py` |

The repository uses npm workspaces for frontend/packages and a Python virtual environment under `services/nexus-core/.venv`.

## Agent operating rules

Prefer the smallest correct change.

Before editing:

1. Locate the relevant code with targeted search.
2. Read only the files required to understand the change.
3. Check nearby tests and existing patterns before introducing new abstractions.

Do not read or summarize the entire repository unless the task actually requires repository-wide analysis.

Do not repeatedly reread unchanged files.

Do not introduce dependencies when the existing stack can solve the problem reasonably.

For small and obvious changes, work directly. Do not create elaborate plans or delegate to subagents unnecessarily.

For cross-cutting, security-sensitive, architectural, or multi-service changes, inspect the affected flow before implementation.

## Context and AI usage

Treat context and external LLM calls as limited resources.

Use targeted file reads, searches, tests, and commands instead of broad repository scans.

Do not run scripts that call an external LLM merely as a generic verification step.

`services/nexus-core/scripts/eval_prompt.py` calls a real LLM and is intentionally expensive. Run it only when modifying prompt behavior or when explicitly requested.

When changing prompt behavior:

* update `PROMPT_VERSION`;
* run the relevant prompt evaluation before/after the change when practical;
* report evaluation results separately from deterministic tests.

Do not spawn subagents for simple tasks when the parent agent can complete the work directly.

## Documentation

When resuming work in a new session, read `docs/STATUS.md` first: current decisions, how to run, and pending issues.

Start with `docs/README.md` when domain documentation is needed.

Important sources:

* `docs/TCC_OVERVIEW.md` — current system/product overview
* `docs/SECURITY_TIERS.md` — trust boundaries and security model
* `services/nexus-core/DESIGN_AI_DYNAMIC.md` — dynamic widget sandbox design
* `services/nexus-core/prompts/` — actual prompt implementation

Documents under `docs/ideas/` are exploratory and are NOT sources of truth.

Prefer the current code over stale documentation when they disagree, and flag the documentation mismatch.

Do not load documentation unrelated to the current task.

## Repository invariants

Identifiers, functions, classes, variables, and filenames are written in English.

TypeScript runs in strict mode. Use contracts from `packages/shared-types` for shared widget/API structures; do not replace known types with `any`.

Backend plugins should return structured errors such as:

`{"status": "error", "message": "..."}`

instead of propagating normal operational failures into the runtime.

Tests are versioned with the code.

The backend entrypoint for development is:

`uvicorn main:socket_app --reload --port 8000`

not `main:app`.

The physical device canvas is 800×480. Shared frontend geometry belongs in `GRID_GEOMETRY` / related helpers in `packages/shared-types`. Avoid duplicating geometry constants without a strong reason.

Security boundaries in the sandbox and Tier 2 system actions must not be weakened merely to simplify implementation.

## Commands

Initial setup:

`npm run setup`

Development:

`npm run start`

Node workspaces only:

`npm run dev`

Repository-wide frontend checks:

`npm run lint`
`npm run build`

Prefer targeted verification while iterating.

Device TypeScript:

`cd apps/device && npx tsc -b --noEmit`

Desktop TypeScript:

`cd apps/desktop && npx tsc -b --noEmit`

Device tests:

`cd apps/device && npx vitest run`

Backend tests:

`cd services/nexus-core && python -m pytest tests/ -v`

For localized changes, run the relevant test file first rather than the complete suite.

Run broader checks when the change crosses modules, changes shared contracts, or before declaring a significant refactor complete.

## Change discipline

Preserve existing behavior unless the task explicitly changes it.

When fixing bugs, prefer reproducing the failure with a test when practical.

Do not silently suppress errors merely to make tests/builds pass.

Do not modify unrelated files.

Do not commit secrets, `.env` contents, generated logs, credentials, or local configuration.

Commit prefixes:

`feat:`, `fix:`, `refactor:`, `docs:`, `chore:`

Do not add AI `Co-Authored-By` lines.

Do not commit, push, merge, or create a PR unless the user/task requests it.

## Definition of done

Before reporting completion:

1. Run the narrowest relevant deterministic verification.
2. Run broader checks when the scope justifies them.
3. Review the diff for accidental unrelated changes.
4. State what changed.
5. State exactly which checks were run.
6. Mention anything that could not be verified.

Never claim a test, build, lint, runtime behavior, or external integration passed unless it was actually verified.
