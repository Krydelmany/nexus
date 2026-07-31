# Nexus NotebookLM Study Pack Implementation Plan

> **Atualização de 2026-07-31:** este plano registra a implementação original.
> Toda referência abaixo a dossiês `80`–`84` em `.md`, cercas Markdown ou partes
> `.md` foi substituída pelo plano
> `docs/superpowers/plans/2026-07-31-notebooklm-code-retrieval.md`: os dossiês
> vigentes usam `.txt`, linhas numeradas e divisão somente entre arquivos.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Construir um gerador determinístico que transforme o worktree atual do Nexus em um pacote didático, versionado, verificável e seguro de aproximadamente 25 fontes Markdown para uma conta pessoal do NotebookLM.

**Architecture:** Um pacote Python baseado somente na biblioteca padrão separará inventário Git, configuração, renderização, freshness, segurança, verificação, relatórios e publicação atômica. Capítulos curados versionados serão combinados com árvore, manifesto e dossiês gerados do código atual; uma suíte local de perguntas, mantida fora do upload, validará o notebook depois da importação manual.

**Tech Stack:** Python 3.10+ standard library, Git CLI, npm workspaces, Markdown, JSON, pytest/Vitest existentes no Nexus, PowerShell no ambiente Windows.

**Approved Design:** `docs/superpowers/specs/2026-07-27-nexus-notebooklm-study-pack-design.md`.

## Global Constraints

- Antes de executar este plano, usar `superpowers:using-git-worktrees` para criar ou confirmar um worktree isolado.
- O comando público é `npm run notebooklm:build`.
- O entrypoint Python é `python -m tools.notebooklm.build build`.
- O destino padrão é `Path.home() / "Documents" / "Nexus — NotebookLM"`.
- A geração não chama LLM, não usa rede e não automatiza o navegador.
- Usar somente a biblioteca padrão do Python; não adicionar dependências Node ou Python.
- Um notebook único recebe o pacote inteiro.
- A primeira versão produz 25 fontes, salvo split automático documentado.
- Nunca exceder 45 fontes, 450.000 palavras ou 180 MB por fonte.
- Código atual e testes observados vencem documentação, TCC e material histórico.
- `docs/ideas/`, specs e planos históricos não descrevem o runtime atual.
- Todo arquivo de código relevante entra em exatamente um dossiê ou possui exclusão justificada.
- `.env`, tokens, estado local, perfis, webhooks, logs, métricas locais, caches, builds e caminhos absolutos de usuário são proibidos no upload.
- Worktree dirty é permitido, mas commit, dirty flag, arquivos alterados e hashes devem aparecer no manifesto.
- Build, lint, testes locais, freshness, cobertura ou segurança com falha impedem promoção para `current/`.
- Se uma verificação modificar `HEAD`, status, paths ou hashes do worktree depois do snapshot inicial, o candidato falha como `WORKTREE_CHANGED_DURING_BUILD`; o gerador nunca publica fontes capturadas antes dessa mutação.
- Runtime externo não executado recebe `NOT_VERIFIED_EXTERNAL`, nunca `PASS`.
- O pacote anterior deve ser arquivado antes da troca atômica; nenhuma rotina remove archives automaticamente.
- Explicações são em PT-BR; nomes técnicos, paths e símbolos permanecem em inglês.
- Assumir conhecimento básico e explicar conceito antes do uso específico no Nexus.
- Testes unitários novos ficam somente em `C:\tmp\nexus-notebooklm-tests` e nunca entram em commit.
- Não adicionar `Co-authored-by` aos commits.
- Cada commit deve conter somente os arquivos da tarefa correspondente.

---

## File Map

### Python package

- Create: `tools/__init__.py` — torna `tools` importável pelo entrypoint `-m`.
- Create: `tools/notebooklm/__init__.py` — pacote do gerador.
- Create: `tools/notebooklm/models.py` — enums e dataclasses compartilhados.
- Create: `tools/notebooklm/config.py` — leitura e validação do JSON de configuração.
- Create: `tools/notebooklm/git_inventory.py` — snapshot Git, hashes, árvore, classificação e imports.
- Create: `tools/notebooklm/render_sources.py` — capítulos, meta-fontes, dossiês e split.
- Create: `tools/notebooklm/freshness.py` — fingerprints e review gate.
- Create: `tools/notebooklm/consistency.py` — fatos extraíveis, símbolos e conflitos.
- Create: `tools/notebooklm/security.py` — denylist e scanner sem ecoar segredos.
- Create: `tools/notebooklm/verification.py` — execução e registro dos checks locais.
- Create: `tools/notebooklm/reporting.py` — manifesto, cobertura, mudanças e relatórios.
- Create: `tools/notebooklm/publishing.py` — staging, failed, archive e promoção atômica.
- Create: `tools/notebooklm/build.py` — CLI fina e orquestração.

### Configuration and content

- Create: `tools/notebooklm/pack.json` — catálogo de fontes, dossiers, capítulos, limites, símbolos e verificações.
- Create: `tools/notebooklm/chapter_reviews.json` — fingerprints aceitos por capítulo.
- Create: `tools/notebooklm/known_conflicts.json` — conflitos curados e decisão vigente.
- Create: `tools/notebooklm/README.md` — operação, atualização e diagnóstico.
- Create: `tools/notebooklm/chapters/*.md` — 18 capítulos curados definidos na especificação.
- Create: `tools/notebooklm/validation/questions.json` — 40 casos externos ao upload.
- Create: `tools/notebooklm/validation/rubric.md` — auditoria manual.

### Integration

- Modify: `package.json` — adicionar `notebooklm:build`.
- Keep local only: `C:\tmp\nexus-notebooklm-tests\test_*.py` — testes TDD não versionados.

---

### Task 1: Package Skeleton, Models, Configuration, and CLI Contract

**Files:**
- Create: `tools/__init__.py`
- Create: `tools/notebooklm/__init__.py`
- Create: `tools/notebooklm/models.py`
- Create: `tools/notebooklm/config.py`
- Create: `tools/notebooklm/build.py`
- Create: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_config.py`

**Interfaces:**
- Consumes: repository root containing `package.json`, `apps/`, `packages/`, and `services/`.
- Produces: `PackConfig`, `ChapterSpec`, `DossierSpec`, `BuildLimits`, `FileRecord`, `ExclusionRecord`, `CheckStatus`, `BuildError`, `parse_args(argv)`, and `load_pack_config(path)`.

- [ ] **Step 0: Verify the isolated worktree toolchain**

From the worktree root, verify `node --version`, `npm --version`, `py --version` or `python --version`, `node_modules`, and `services/nexus-core/.venv/Scripts/python.exe`. If the isolated worktree lacks dependencies, request network/install approval and run the repository's `setup.ps1`; keep the generated placeholder `.env` ignored and never copy a real key into the worktree. Then run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest --version
```

If pytest alone is absent, install it into that worktree's venv as local test tooling after approval; do not modify committed requirements. Run `git status --short` and investigate any tracked setup change before continuing.

- [ ] **Step 1: Create the local test directory and failing configuration test**

Create `C:\tmp\nexus-notebooklm-tests\test_config.py` with:

```python
import json
import sys
from pathlib import Path

REPO = Path.cwd()
assert (REPO / "package.json").exists(), "Execute o pytest a partir do worktree do Nexus"
sys.path.insert(0, str(REPO))

from tools.notebooklm.config import load_pack_config
from tools.notebooklm.models import CheckStatus


def test_pack_config_exposes_25_sources_and_safety_margins():
    config = load_pack_config(REPO / "tools/notebooklm/pack.json")
    assert len(config.source_names) == 25
    assert config.limits.max_sources == 45
    assert config.limits.max_words_per_source == 450_000
    assert config.limits.max_bytes_per_source == 180 * 1024 * 1024
    assert len(config.critical_flows) == 18
    assert config.critical_files["services/nexus-core/main.py"]
    assert CheckStatus.NOT_VERIFIED_EXTERNAL.value == "NOT_VERIFIED_EXTERNAL"


def test_upload_catalog_has_stable_unique_names():
    config = load_pack_config(REPO / "tools/notebooklm/pack.json")
    assert len(config.source_names) == len(set(config.source_names))
    assert all(name.endswith(".md") for name in config.source_names)
    assert config.source_names[0] == "00_MANIFESTO_E_POLITICA_DE_VERDADE.md"
    assert config.source_names[-1] == "99_GLOSSARIO_LACUNAS_E_SOLUCAO_DE_PROBLEMAS.md"
```

- [ ] **Step 2: Run the test and confirm RED**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_config.py -v
```

Expected: collection fails with `ModuleNotFoundError: No module named 'tools.notebooklm'`.

- [ ] **Step 3: Create package markers and shared models**

Create empty `tools/__init__.py` and `tools/notebooklm/__init__.py`.

Create `tools/notebooklm/models.py` with these exact public types:

```python
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path


class BuildError(RuntimeError):
    pass


class CheckStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_RUN = "NOT_RUN"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    NOT_VERIFIED_EXTERNAL = "NOT_VERIFIED_EXTERNAL"


@dataclass(frozen=True)
class BuildLimits:
    max_sources: int
    max_words_per_source: int
    max_bytes_per_source: int


@dataclass(frozen=True)
class ChapterSpec:
    chapter_id: str
    template: str
    output: str
    dependencies: tuple[str, ...]
    required_headings: tuple[str, ...]


@dataclass(frozen=True)
class DossierSpec:
    output: str
    subsystem: str
    include: tuple[str, ...]
    exclude: tuple[str, ...]


@dataclass(frozen=True)
class PackConfig:
    version: int
    source_names: tuple[str, ...]
    limits: BuildLimits
    chapters: tuple[ChapterSpec, ...]
    dossiers: tuple[DossierSpec, ...]
    forbidden_paths: tuple[str, ...]
    relevant_roots: tuple[str, ...]
    relevant_files: tuple[str, ...]
    relevant_suffixes: tuple[str, ...]
    exclusion_reasons: dict[str, str]
    critical_files: dict[str, str]
    critical_flows: tuple[dict[str, object], ...]
    required_symbols: dict[str, tuple[str, ...]]
    verification_commands: tuple[dict[str, object], ...]


@dataclass(frozen=True)
class FileRecord:
    path: str
    sha256: str
    size_bytes: int
    dossier: str
    language: str
    subsystem: str
    tracked: bool = True


@dataclass(frozen=True)
class ExclusionRecord:
    path: str
    pattern: str
    reason: str
    tracked: bool = True


@dataclass(frozen=True)
class GitSnapshot:
    root: Path
    head: str
    branch: str
    dirty: bool
    tracked_files: tuple[str, ...]
    modified_files: tuple[str, ...]
    deleted_files: tuple[str, ...]
    untracked_relevant: tuple[str, ...]
    untracked_excluded: tuple[str, ...]
    file_hashes: dict[str, str]


@dataclass(frozen=True)
class CheckResult:
    name: str
    command: tuple[str, ...]
    cwd: str
    status: CheckStatus
    exit_code: int | None
    summary: str
    duration_ms: int


@dataclass(frozen=True)
class GeneratedSource:
    name: str
    content: str
    word_count: int
    size_bytes: int
    source_ids: tuple[str, ...] = ()


@dataclass
class BuildOutcome:
    build_id: str
    candidate_dir: Path
    sources: list[GeneratedSource] = field(default_factory=list)
    checks: list[CheckResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
```

- [ ] **Step 4: Implement strict JSON loading**

Create `tools/notebooklm/config.py` with `load_pack_config(path: Path) -> PackConfig`. It must:

- reject missing or non-integer `version`;
- reject duplicate source names;
- require exactly the keys represented by the dataclasses;
- convert lists to tuples;
- reject `max_sources > 45`;
- reject any source without `.md`;
- reject a dossier output absent from `source_names`.
- reject absolute/non-POSIX relevant roots or files, suffixes without a leading dot, and any forbidden or dossier-exclude pattern without a non-empty entry in `exclusion_reasons`.
- require a non-empty subsystem for every dossier, a non-empty responsibility for every critical file, and exactly 18 uniquely numbered critical-flow records with `title`, `entrypoint`, `steps`, `evidence`, and `runtime_status`.

Use this construction pattern:

```python
def _required(data: dict, key: str):
    if key not in data:
        raise BuildError(f"Config key ausente: {key}")
    return data[key]


def _strict_positive_int(data: dict, key: str) -> int:
    value = _required(data, key)
    if type(value) is not int or value <= 0:
        raise BuildError(f"Config key deve ser inteiro positivo: {key}")
    return value


def load_pack_config(path: Path) -> PackConfig:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise BuildError(f"Config inválida em {path}: {exc}") from exc

    source_names = tuple(_required(raw, "source_names"))
    if len(source_names) != len(set(source_names)):
        raise BuildError("source_names contém nomes duplicados")

    limits_raw = _required(raw, "limits")
    limits = BuildLimits(
        max_sources=_strict_positive_int(limits_raw, "max_sources"),
        max_words_per_source=_strict_positive_int(limits_raw, "max_words_per_source"),
        max_bytes_per_source=_strict_positive_int(limits_raw, "max_bytes_per_source"),
    )
    if limits.max_sources > 45:
        raise BuildError("max_sources excede a margem aprovada de 45")

    chapters = tuple(
        ChapterSpec(
            chapter_id=item["id"],
            template=item["template"],
            output=item["output"],
            dependencies=tuple(item["dependencies"]),
            required_headings=tuple(item["required_headings"]),
        )
        for item in _required(raw, "chapters")
    )
    dossiers = tuple(
        DossierSpec(
            output=item["output"],
            subsystem=item["subsystem"],
            include=tuple(item["include"]),
            exclude=tuple(item["exclude"]),
        )
        for item in _required(raw, "dossiers")
    )
    return PackConfig(
        version=_strict_positive_int(raw, "version"),
        source_names=source_names,
        limits=limits,
        chapters=chapters,
        dossiers=dossiers,
        forbidden_paths=tuple(_required(raw, "forbidden_paths")),
        relevant_roots=tuple(_required(raw, "relevant_roots")),
        relevant_files=tuple(_required(raw, "relevant_files")),
        relevant_suffixes=tuple(_required(raw, "relevant_suffixes")),
        exclusion_reasons={
            key: str(value) for key, value in _required(raw, "exclusion_reasons").items()
        },
        critical_files={
            key: str(value) for key, value in _required(raw, "critical_files").items()
        },
        critical_flows=tuple(_required(raw, "critical_flows")),
        required_symbols={
            key: tuple(value) for key, value in _required(raw, "required_symbols").items()
        },
        verification_commands=tuple(_required(raw, "verification_commands")),
    )
```

- [ ] **Step 5: Create the complete source catalog in `pack.json`**

Add all 25 names from spec section 9 in order. Set:

```json
{
  "version": 1,
  "limits": {
    "max_sources": 45,
    "max_words_per_source": 450000,
    "max_bytes_per_source": 188743680
  },
  "relevant_roots": ["apps", "packages", "services/nexus-core", "tools/notebooklm"],
  "relevant_files": [
    "package.json", "setup.ps1", "setup.sh", "start.ps1", "start.sh", "update.sh",
    "services/nexus-core/system_actions.json.example"
  ],
  "relevant_suffixes": [
    ".py", ".ts", ".tsx", ".js", ".css", ".html", ".json", ".ps1", ".sh", ".txt"
  ],
  "exclusion_reasons": {
    "**/package-lock.json": "Metadado volumoso de dependências; package.json e imports cobrem o papel arquitetural.",
    "**/*.svg": "Asset visual sem lógica executável relevante ao estudo de manutenção."
  }
}
```

Add the 18 chapter records, five dossier records with stable subsystem names, forbidden paths, every include/exclude pattern with a non-empty `exclusion_reasons` entry, required symbols, critical-file responsibilities, all 18 critical flows from spec section 12, and verification command arrays described in later tasks now, even though those consumers are not implemented yet. Use empty `dependencies` only for the two meta templates `00` and `01`; every technical chapter gets the exact paths listed in Tasks 8–11. Each flow record must point only to evidence paths that exist at configuration-load time.

- [ ] **Step 6: Create the CLI contract**

Create `tools/notebooklm/build.py` with subcommands:

```python
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="nexus-notebooklm")
    subparsers = parser.add_subparsers(dest="command", required=True)

    build_parser = subparsers.add_parser("build")
    build_parser.add_argument("--output", type=Path)
    build_parser.add_argument("--skip-project-checks", action="store_true")

    review_parser = subparsers.add_parser("review")
    review_parser.add_argument("--chapter", action="append")
    review_parser.add_argument("--all", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    raise BuildError(f"Comando ainda não conectado: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 7: Run the local test and confirm GREEN**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_config.py -v
```

Expected: `2 passed`.

- [ ] **Step 8: Verify and commit Task 1**

Run:

```powershell
git diff --check
git status --short
```

Stage only the six new package/configuration files. Do not stage `C:\tmp`.

Commit:

```powershell
git commit -m "feat: estrutura gerador do pacote NotebookLM"
```

---

### Task 2: Git Snapshot, File Classification, Coverage, and Repository Tree

**Files:**
- Create: `tools/notebooklm/git_inventory.py`
- Modify: `tools/notebooklm/config.py`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_git_inventory.py`

**Interfaces:**
- Consumes: `PackConfig`, repository root, Git CLI.
- Produces: `run_git(root: Path, *args: str) -> bytes`, `collect_snapshot(root: Path, config: PackConfig) -> GitSnapshot`, `is_relevant_path(path: str, config: PackConfig) -> bool`, `classify_files(snapshot: GitSnapshot, config: PackConfig) -> tuple[FileRecord, ...]`, `classify_exclusions(snapshot: GitSnapshot, config: PackConfig) -> tuple[ExclusionRecord, ...]`, `render_tree(paths: tuple[str, ...]) -> str`, and `extract_imports(path: str, content: str) -> tuple[str, ...]`.

- [ ] **Step 1: Write failing inventory tests**

Create the local test with:

```python
import sys
from pathlib import Path

import pytest

REPO = Path.cwd()
assert (REPO / "package.json").exists(), "Execute o pytest a partir do worktree do Nexus"
sys.path.insert(0, str(REPO))

from tools.notebooklm.config import glob_matches, load_pack_config
from tools.notebooklm.git_inventory import (
    classify_exclusions,
    classify_files,
    collect_snapshot,
    render_tree,
)
from tools.notebooklm.models import BuildError


def test_snapshot_uses_worktree_and_records_head():
    config = load_pack_config(REPO / "tools/notebooklm/pack.json")
    snapshot = collect_snapshot(REPO, config)
    assert len(snapshot.head) == 40
    assert "services/nexus-core/main.py" in snapshot.tracked_files
    assert snapshot.file_hashes["services/nexus-core/main.py"]


def test_every_relevant_file_has_exactly_one_dossier():
    config = load_pack_config(REPO / "tools/notebooklm/pack.json")
    snapshot = collect_snapshot(REPO, config)
    records = classify_files(snapshot, config)
    paths = [record.path for record in records]
    assert "services/nexus-core/main.py" in paths
    assert "apps/device/src/App.tsx" in paths
    assert "apps/desktop/src/App.tsx" in paths
    assert "packages/shared-types/src/index.ts" in paths
    assert "services/nexus-core/tests/test_layout_grid.py" in paths
    assert "tools/notebooklm/build.py" in paths
    assert len(paths) == len(set(paths))
    main_record = next(item for item in records if item.path == "services/nexus-core/main.py")
    assert main_record.language == "python"
    assert main_record.subsystem == "backend/core"


def test_exclusions_have_an_explicit_reason():
    config = load_pack_config(REPO / "tools/notebooklm/pack.json")
    snapshot = collect_snapshot(REPO, config)
    exclusions = classify_exclusions(snapshot, config)
    assert exclusions
    assert all(item.pattern and item.reason for item in exclusions)


def test_tree_is_stable_and_uses_posix_paths():
    rendered = render_tree(("apps/device/src/App.tsx", "services/nexus-core/main.py"))
    assert rendered == (
        "apps/\n"
        "└── device/\n"
        "    └── src/\n"
        "        └── App.tsx\n"
        "services/\n"
        "└── nexus-core/\n"
        "    └── main.py\n"
    )
    assert "\\\\" not in rendered


def test_double_star_can_match_zero_or_many_directories():
    assert glob_matches("package-lock.json", "**/package-lock.json")
    assert glob_matches("apps/device/package-lock.json", "**/package-lock.json")
    assert not glob_matches("apps-old/file.ts", "apps/**/*.ts")
```

- [ ] **Step 2: Run the tests and confirm RED**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_git_inventory.py -v
```

Expected: import fails because `git_inventory.py` does not exist.

- [ ] **Step 3: Implement Git commands without shell interpolation**

Create `git_inventory.py` using `subprocess.run` with argument arrays:

```python
def run_git(root: Path, *args: str) -> bytes:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=False,
    )
    if completed.returncode:
        message = completed.stderr.decode("utf-8", errors="replace").strip()
        raise BuildError(f"git {' '.join(args)} falhou: {message}")
    return completed.stdout


def _nul_list(raw: bytes) -> tuple[str, ...]:
    return tuple(
        item.decode("utf-8", errors="strict").replace("\\", "/")
        for item in raw.split(b"\0")
        if item
    )


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
```

Set `dirty` from `git status --porcelain=v1 -z`, including documentation and configuration changes outside the dossier set. Build `modified_files` from the union of unstaged and staged `git diff --name-only -z`, split missing tracked paths into `deleted_files`, and read `git ls-files --others --exclude-standard -z`. Split untracked paths into `untracked_relevant` (relevant and not explicitly excluded) and `untracked_excluded` (matched by a forbidden/exclusion rule); unrelated untracked files affect the dirty flag but are not uploaded. Hash every existing tracked file that is not forbidden plus every relevant untracked file; this input snapshot deliberately includes curated docs/configuration that can alter generated output. Read and hash only the actual worktree, not `git show HEAD:path`.

- [ ] **Step 4: Implement safe glob semantics and dossier classification**

In `config.py`, implement `glob_matches(path, pattern)` so `*` never crosses `/`, `**` may cross `/`, a `**/` segment may match zero directories, and matching is case-sensitive after paths are normalized to POSIX separators. Convert literal segments with `re.escape`; do not delegate to platform-dependent filesystem globbing.

`is_relevant_path` returns true only for configured explicit files or files below a configured root with a configured suffix. It must use path components, not string-prefix matching (`apps-old` is not under `apps`).

In `classify_files`:

1. start from every relevant existing tracked file plus relevant untracked file;
2. route any configured forbidden path to `classify_exclusions` without opening or hashing it, requiring a non-empty rationale;
3. route every other configured exclusion to `classify_exclusions`, also requiring a non-empty rationale;
4. test all remaining dossier include/exclude pairs;
5. raise `BuildError(f"Arquivo sem dossiê: {path}")` for relevant code with zero matches;
6. raise `BuildError(f"Arquivo em múltiplos dossiês: {path}")` for more than one match;
7. derive `language` from the normalized suffix and `subsystem` from the single matched `DossierSpec`;
8. have `classify_files` return included records and `classify_exclusions` return excluded records, each sorted by `path`; both public functions must reuse one internal classification pass so their decisions cannot diverge.

- [ ] **Step 5: Lock the five dossier boundaries in `pack.json`**

Use these assignments:

- `80_CODIGO_BACKEND_CORE.md` (`backend/core`): root startup scripts; backend root Python except `llm.py`, `chat_service.py`, and `example_widgets.py`; requirements; `system_actions.json.example`.
- `81_CODIGO_LLM_PROMPTS_E_PLUGINS.md` (`backend/llm-and-plugins`): `llm.py`, `chat_service.py`, `example_widgets.py`, every file under `prompts/`, and every Python file under `plugins/`.
- `82_CODIGO_DEVICE.md` (`frontend/device`): device source/configuration excluding test files, `__tests__`, `.env*`, README, SVG assets, and `vitest.config.ts`.
- `83_CODIGO_DESKTOP_E_CONTRATOS.md` (`frontend/desktop-and-contracts`): desktop source/configuration excluding tests, `.env*`, README, SVG assets; all shared-types source/configuration; root `package.json`.
- `84_CODIGO_TESTES_E_AVALIACAO.md` (`quality/tooling`): backend `tests/`, backend `scripts/`, all frontend `*.test.ts` and `*.test.tsx`, device `__tests__/`, `apps/device/vitest.config.ts`, generator implementation under `tools/notebooklm/*.py`, plus `pack.json`, `chapter_reviews.json`, and `known_conflicts.json`. Exclude `tools/notebooklm/chapters/*.md` because each template is already uploaded as its rendered logical source. Exclude the operator README and the entire `tools/notebooklm/validation/` directory with explicit rationales: audit questions, required facts, forbidden claims, and rubric must stay outside the notebook to avoid contaminating the evaluation.

Explicitly exclude `package-lock.json` as dependency metadata and every `.env` path regardless of being tracked.

- [ ] **Step 6: Implement deterministic tree and explicit imports**

`render_tree` must sort case-insensitively, render directories before files, and always use POSIX paths.

`extract_imports` must:

- use `ast.parse` for `.py`;
- collect `import`, `from ... import`, and relative module levels;
- scan static `import ... from "..."` and `import("...")` declarations for `.ts`/`.tsx`;
- return unresolved dynamic dispatch as absent, not guessed.

- [ ] **Step 7: Run the inventory tests and the live coverage check**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_git_inventory.py -v
services\nexus-core\.venv\Scripts\python.exe -c "from pathlib import Path; from tools.notebooklm.config import load_pack_config; from tools.notebooklm.git_inventory import collect_snapshot, classify_files; r=Path.cwd(); c=load_pack_config(r/'tools/notebooklm/pack.json'); s=collect_snapshot(r,c); print(len(classify_files(s,c)))"
```

Expected: tests pass and the command prints a positive classified-file count with no coverage error.

- [ ] **Step 8: Commit Task 2**

Run `git diff --check`, then commit:

```powershell
git add tools/notebooklm/git_inventory.py tools/notebooklm/config.py tools/notebooklm/pack.json
git commit -m "feat: mapeia arvore e cobertura do Nexus"
```

---

### Task 3: Chapter Rendering, Dossiers, Source Limits, and Meta Sources

**Files:**
- Create: `tools/notebooklm/render_sources.py`
- Modify: `tools/notebooklm/models.py`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_render_sources.py`

**Interfaces:**
- Consumes: `GitSnapshot`, `FileRecord`, `PackConfig`, chapter templates.
- Produces: `render_chapter(template: Path, context: dict[str, str]) -> str`, `render_repository_map(snapshot: GitSnapshot, records: tuple[FileRecord, ...], exclusions: tuple[ExclusionRecord, ...], facts: dict[str, object]) -> str`, `render_verification_source(checks: tuple[CheckResult, ...]) -> str`, `render_dossier(spec: DossierSpec, records: tuple[FileRecord, ...], root: Path) -> GeneratedSource`, `split_source(source: GeneratedSource, *, max_words: int, max_bytes: int) -> tuple[GeneratedSource, ...]`, and `validate_source_catalog(sources: tuple[GeneratedSource, ...], config: PackConfig) -> None`.

- [ ] **Step 1: Write failing renderer tests**

Create local tests:

```python
import sys
from pathlib import Path

import pytest

REPO = Path.cwd()
assert (REPO / "package.json").exists(), "Execute o pytest a partir do worktree do Nexus"
sys.path.insert(0, str(REPO))

from tools.notebooklm.models import BuildError, GeneratedSource
from tools.notebooklm.render_sources import render_chapter, split_source


def test_render_chapter_replaces_only_declared_tokens(tmp_path):
    template = tmp_path / "chapter.md"
    template.write_text("# Build {{BUILD_ID}}\nCommit {{HEAD}}\n", encoding="utf-8")
    rendered = render_chapter(
        template,
        {"BUILD_ID": "abc-clean", "HEAD": "a" * 40},
    )
    assert rendered == f"# Build abc-clean\nCommit {'a' * 40}\n"


def test_render_chapter_rejects_unresolved_tokens(tmp_path):
    template = tmp_path / "chapter.md"
    template.write_text("# {{UNKNOWN_TOKEN}}\n", encoding="utf-8")
    with pytest.raises(BuildError, match="Token não resolvido"):
        render_chapter(template, {})


def test_split_source_preserves_all_content():
    source = GeneratedSource(
        name="80_CODIGO_BACKEND_CORE.md",
        content="um dois três quatro cinco",
        word_count=5,
        size_bytes=25,
    )
    parts = split_source(source, max_words=3, max_bytes=1000)
    assert [part.name for part in parts] == [
        "80_CODIGO_BACKEND_CORE_PARTE_01.md",
        "80_CODIGO_BACKEND_CORE_PARTE_02.md",
    ]
    assert "um dois três" in parts[0].content
    assert "quatro cinco" in parts[1].content
```

- [ ] **Step 2: Run tests and confirm RED**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_render_sources.py -v
```

Expected: import fails for `render_sources`.

- [ ] **Step 3: Implement strict token rendering**

Use tokens matching `{{[A-Z0-9_]+}}`. Replace only keys passed in `context`; scan again and raise on any remaining token.

The dynamic context must include:

- `BUILD_ID`;
- `HEAD`;
- `BRANCH`;
- `WORKTREE_STATE`;
- `MODIFIED_FILES`;
- `SOURCE_COUNT`;
- `VERIFICATION_SUMMARY`.

Render `00` only after dossiers/meta sources have been split so `SOURCE_COUNT` is the actual physical upload count. The manifest must record both 25 logical ids and the resulting physical filenames.

- [ ] **Step 4: Implement dossier rendering**

For each record assigned to a dossier, append this structure:

`````markdown
## `services/nexus-core/main.py`

- SHA-256: `0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef`
- Bytes: `2641`
- Linguagem: `python`
- Subsistema: `backend/core`
- Snapshot: worktree atual

````python
from fastapi import FastAPI
````
`````

Use language mapping: `.py → python`, `.ts/.tsx → typescript`, `.js → javascript`, `.css → css`, `.html → html`, `.json → json`, `.ps1 → powershell`, `.sh → bash`, `.txt → text`.

For each file, choose a backtick fence whose length is `max(4, longest_backtick_run_in_content + 1)` so embedded Markdown strings cannot terminate the dossier block. Reject files that are not valid UTF-8 instead of replacing bytes silently.

- [ ] **Step 5: Implement section-aware splitting**

Split only between `## \`path\`` dossier sections or between chapter top-level sections. Recognize variable-length backtick fences and never split inside one. Recalculate `word_count` with `re.findall(r"\S+", content)` and `size_bytes` with UTF-8 bytes.

If splitting changes the planned 25 names, add the generated part names to the manifest and preserve the original logical source id in `GeneratedSource.source_ids`.
Do not split `00`, `01`, `02`, or `03`; fail if a meta/navigation source exceeds the safety limit because splitting it would make package identity or instructions ambiguous.

- [ ] **Step 6: Implement meta-source rendering**

Generate `02_ARVORE_E_MAPA_DO_REPOSITORIO.md` with `render_repository_map`; it must include:

- tracked tree sanitized to omit forbidden paths entirely (show only exclusion rule and count, never forbidden content);
- relevant untracked alerts;
- classified files table with language, subsystem, dossier, tracked/untracked state, and hash;
- excluded paths with their configured rationale;
- one-sentence responsibilities for every configured critical file;
- entrypoints;
- REST/SSE endpoints;
- Socket.IO events;
- plugin classes and namespaces;
- widget types;
- import table;
- all 18 compact critical-flow maps from `PackConfig.critical_flows`;
- explicit warning that this is not a dynamic call graph.

Generate `03_ESTADO_DE_VERIFICACAO.md` with `render_verification_source`; it must render every `CheckResult` and the five external boundaries as `NOT_VERIFIED_EXTERNAL`: Gemini real, Raspberry Pi, SMTC, webhooks/apps, and physical touch device.

- [ ] **Step 7: Validate catalog ordering and limits**

`validate_source_catalog` must reject:

- duplicate names;
- a missing planned logical source;
- source count above 45;
- source above 450.000 words;
- source above 180 MB;
- non-UTF-8 content;
- filename not ending in `.md`.

For split sources, validate logical completeness through `GeneratedSource.source_ids`; the unsplit logical filename may be absent only when all of its numbered parts are present, ordered, and collectively map back to that one logical id.

- [ ] **Step 8: Run tests and commit**

Run all local NotebookLM tests. Expected: all pass.

Commit:

```powershell
git add tools/notebooklm/models.py tools/notebooklm/render_sources.py
git commit -m "feat: gera capitulos e dossies do NotebookLM"
```

---

### Task 4: Freshness, Required Symbols, Extracted Facts, and Known Conflicts

**Files:**
- Create: `tools/notebooklm/freshness.py`
- Create: `tools/notebooklm/consistency.py`
- Create: `tools/notebooklm/chapter_reviews.json`
- Create: `tools/notebooklm/known_conflicts.json`
- Modify: `tools/notebooklm/build.py`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_freshness_consistency.py`

**Interfaces:**
- Consumes: chapter dependencies, repository files, review state, required symbols.
- Produces: `dependency_fingerprint(root: Path, dependencies: tuple[str, ...]) -> str`, `check_freshness(root: Path, chapters: tuple[ChapterSpec, ...], reviews: dict[str, object], snapshot: GitSnapshot) -> tuple[FreshnessResult, ...]`, `write_review_state(path: Path, results: tuple[FreshnessResult, ...], chapter_ids: tuple[str, ...]) -> None`, `check_required_symbols(root: Path, required_symbols: dict[str, tuple[str, ...]]) -> None`, `extract_chapter_evidence(chapter_id: str, content: str) -> tuple[EvidenceRef, ...]`, `check_chapter_evidence(root: Path, chapters: tuple[ChapterSpec, ...]) -> None`, `extract_repository_facts(root: Path) -> dict[str, object]`, and `evaluate_known_conflicts(conflicts: dict[str, object], facts: dict[str, object]) -> tuple[dict[str, object], ...]`.

- [ ] **Step 1: Write failing freshness tests**

Use temporary files to assert:

```python
def test_dependency_fingerprint_changes_with_content(tmp_path):
    source = tmp_path / "module.py"
    source.write_text("VALUE = 1\n", encoding="utf-8")
    first = dependency_fingerprint(tmp_path, ("module.py",))
    source.write_text("VALUE = 2\n", encoding="utf-8")
    second = dependency_fingerprint(tmp_path, ("module.py",))
    assert first != second


def test_dependency_fingerprint_changes_with_glob_membership(tmp_path):
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "one.py").write_text("ONE = 1\n", encoding="utf-8")
    first = dependency_fingerprint(tmp_path, ("plugins/*.py",))
    (plugins / "two.py").write_text("TWO = 2\n", encoding="utf-8")
    second = dependency_fingerprint(tmp_path, ("plugins/*.py",))
    assert first != second


def test_missing_required_symbol_is_a_hard_failure(tmp_path):
    source = tmp_path / "module.py"
    source.write_text("def present(): pass\n", encoding="utf-8")
    with pytest.raises(BuildError, match="Símbolo ausente"):
        check_required_symbols(tmp_path, {"module.py": ("missing",)})
```

Add cases for one valid evidence-table row, a nonexistent cited path, an absent symbol, and an unsupported status. The failure messages identify only chapter, path, and symbol—never source content.

- [ ] **Step 2: Run and confirm RED**

Expected: import fails for `freshness` or `consistency`.

- [ ] **Step 3: Implement stable dependency fingerprints**

For a chapter, fingerprint the chapter template itself plus its configured dependency paths or narrowly scoped glob groups. Expand globs with the same deterministic `glob_matches` semantics used by coverage; hash both the declared pattern and the sorted matched membership so adding/removing a file changes the fingerprint. Then hash each POSIX path, a NUL byte, its SHA-256, and another NUL byte. A missing exact dependency or an empty required glob returns `MISSING_DEPENDENCY`; relevant untracked code returns `UNTRACKED_DEPENDENCY`. Editing explanatory prose therefore requires an explicit review even when the underlying code did not change.

Return exact states:

```python
class FreshnessState(str, Enum):
    CURRENT = "CURRENT"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    MISSING_DEPENDENCY = "MISSING_DEPENDENCY"
    UNTRACKED_DEPENDENCY = "UNTRACKED_DEPENDENCY"


@dataclass(frozen=True)
class FreshnessResult:
    chapter_id: str
    state: FreshnessState
    expected_fingerprint: str | None
    actual_fingerprint: str | None
    changed_dependencies: tuple[str, ...]


@dataclass(frozen=True)
class EvidenceRef:
    chapter_id: str
    path: str
    symbol: str
    evidence_type: str
    status: str
```

- [ ] **Step 4: Implement review-state writes as an explicit command**

`python -m tools.notebooklm.build review --chapter 22` updates only chapter `22`.
`review --all` updates every chapter after printing all changed dependencies and requiring the caller to pass `--all` explicitly.

The regular `build` command must never mutate `chapter_reviews.json`.

- [ ] **Step 5: Implement symbol checks**

Use exact text/regex checks for configured symbols. Initial required symbols must include:

- `main:socket_app`;
- `api_routes:register_api_routes`;
- `chat_service:process_chat_request`, `stream_chat_request`, `_execute_function_calls`;
- `llm:get_action_from_history`, `stream_llm_response`, `generate_widget_html`;
- `layout_ops:apply_layout_operation`, `register_plugins`;
- `layout_grid:auto_position_widget`, `compact_layout`;
- `widget_models:validate_widget`;
- `runtime:tick_loop`;
- `socket_handlers:register_socket_handlers`;
- desktop hooks `useDesktopController`, `useChatService`, `useSocketConnection`;
- device hook `useDeviceController`;
- `WidgetRenderer`;
- shared types `Widget`, `DeviceLayout`, `GRID_GEOMETRY`.

Under the existing `## Arquivos e símbolos responsáveis` heading, every curated technical chapter must contain a table with columns `Arquivo`, `Símbolo`, `Tipo` and `Status`. Parse only rows whose path and symbol are enclosed in backticks. Reject missing paths, symbols absent from the cited UTF-8 file, evidence types outside `code|test|doc`, statuses outside the approved truth vocabulary, duplicate rows, and a technical chapter with fewer than three evidence rows. This validates the citations used by the prose without trying to infer claims semantically.

- [ ] **Step 6: Implement deterministic fact extraction**

Extract:

- imported and appended plugin class names from `plugins/__init__.py`, distinguishing unconditional entries from platform/import-conditional Windows candidates, together with each class's effective literal `namespace`, `widget_type`, and `is_singleton` value (resolve an omitted override against the static `BasePlugin` default);
- `WidgetType` literal values from shared-types;
- `DEFAULT_WIDGET_SIZE`, `WIDGET_SIZE_DIMENSIONS`, and `GRID_GEOMETRY` values from shared-types, plus the backend `DEFAULT_WIDGET_SIZES` mirror;
- literal `action`, `scope`, and required argument keys returned by plugin `get_actions()` methods, combined with the statically derived plugin namespace to form current Command Registry entries;
- Gemini model keys and `_DEFAULT_MODEL` from `llm.py`;
- `PROMPT_VERSION` from `prompts/system_prompt.py`;
- `@app.get/post/delete` paths from `api_routes.py`;
- Socket.IO decorated handler names from `socket_handlers.py`.
- plugin names/files claimed by the root `README.md`, for direct comparison with the code registry.

Use Python AST where syntax is Python and constrained regular expressions for TypeScript literal unions and constant objects. If a command or size declaration is not a static literal, record it as unresolved and fail the consistency gate instead of executing application code or guessing.
Never describe a conditional candidate as successfully loaded at runtime unless a recorded runtime check proves that load.

- [ ] **Step 7: Add the current known conflict**

Create `known_conflicts.json` with one entry:

```json
{
  "version": 1,
  "conflicts": [
    {
      "id": "root-readme-plugin-list",
      "sources": [
        "README.md",
        "services/nexus-core/plugins/__init__.py"
      ],
      "decision": "O registro atual de plugins no código vence a lista resumida do README da raiz.",
      "evidence": "services/nexus-core/plugins/__init__.py:AVAILABLE_PLUGINS",
      "status": "OPEN_DOCUMENTATION_DRIFT",
      "reviewed_at": "2026-07-27"
    }
  ]
}
```

`evaluate_known_conflicts` must verify that both cited sources still exist and that the extracted README claim still differs from the registry. If the divergence disappears or changes shape, fail with `CONFLICT_REVIEW_REQUIRED` so a stale “known conflict” is not repeated forever.

- [ ] **Step 8: Run tests and commit**

Run the local test file and all earlier local tests. Expected: pass.

Commit:

```powershell
git add tools/notebooklm/freshness.py tools/notebooklm/consistency.py tools/notebooklm/chapter_reviews.json tools/notebooklm/known_conflicts.json tools/notebooklm/build.py tools/notebooklm/pack.json
git commit -m "feat: detecta drift e conflitos nas fontes"
```

---

### Task 5: Secret Scanning and Upload Privacy Boundary

**Files:**
- Create: `tools/notebooklm/security.py`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_security.py`

**Interfaces:**
- Consumes: input paths and generated upload sources.
- Produces: `is_forbidden_path(path: str, forbidden_patterns: tuple[str, ...]) -> bool`, `scan_text(source: str, text: str) -> tuple[SecurityFinding, ...]`, `scan_upload(sources: tuple[GeneratedSource, ...]) -> tuple[SecurityFinding, ...]`, `scan_report_files(report_dir: Path) -> tuple[SecurityFinding, ...]`, and redacted `SecurityFinding`.

- [ ] **Step 1: Write failing scanner tests**

Use fake values only:

```python
def test_known_secret_forms_are_blocked_without_echoing_value():
    fake = "GEMINI_API_KEY=" + "x" * 32
    findings = scan_text("fixture.md", fake)
    assert len(findings) == 1
    assert "x" * 32 not in findings[0].message


def test_windows_user_path_is_blocked_from_upload():
    findings = scan_text(
        "fixture.md",
        r"C:\Users\example-person\Documents\Programming\nexus",
    )
    assert any(item.rule == "absolute-user-path" for item in findings)


def test_environment_variable_name_without_value_is_allowed():
    assert scan_text("fixture.md", "Use a variável `GEMINI_API_KEY`.") == ()
```

- [ ] **Step 2: Run and confirm RED**

Expected: module import failure.

- [ ] **Step 3: Implement path denylist**

Block case-insensitively:

- any basename `.env` or prefix `.env.`;
- `layout.json`, `layout_history.json`, `skins.json`, `user_profile.json`, `system_actions.json`;
- `.git/`, `.venv/`, `node_modules/`, `dist/`, `logs/`, `__pycache__/`, `.pytest_cache/`;
- backup suffixes for the state files.

Do not block `system_actions.json.example` solely by name; it still passes content scanning.

- [ ] **Step 4: Implement redacted text rules**

Rules must detect:

- non-placeholder assignments to `GEMINI_API_KEY`;
- non-placeholder assignments to `NEXUS_API_TOKEN`;
- Google API-key shape beginning with `AIza`;
- Slack and Discord webhook URL shapes;
- Windows paths beginning `C:\Users\<name>\`;
- POSIX home paths `/home/<name>/` and `/Users/<name>/`;
- `thumbnail_b64` with more than 256 base64 characters.

Define the redacted result explicitly:

```python
@dataclass(frozen=True)
class SecurityFinding:
    rule: str
    source: str
    line: int
    message: str
```

It never stores the matched secret.

Environment lookups such as `GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")`, variable-name documentation, empty values, and obvious placeholders (`your-key-here`, `<...>`) are allowed. A literal non-placeholder value is blocked. Add a regression fixture for the real `llm.py` lookup so the scanner cannot block safe source code merely because it names the variable.

- [ ] **Step 5: Scan both input boundary and final upload**

Before reading a source file, call `is_forbidden_path`.
After generating every source, call `scan_upload`.
After reports are written, call `scan_report_files` for `.md` and `.json` reports before promotion; ignore no report by default.
Any finding raises `BuildError("Pacote bloqueado pelo scanner de segurança")`.
On that specific failure path, do not preserve the unsafe generated files. The publishing layer must replace the staging candidate with a minimal failed report containing only redacted `SecurityFinding` metadata (`rule`, relative `source`, `line`, fixed message). The previous `current` remains untouched.

- [ ] **Step 6: Run tests and commit**

Commit:

```powershell
git add tools/notebooklm/security.py tools/notebooklm/pack.json
git commit -m "feat: protege pacote NotebookLM contra dados sensiveis"
```

---

### Task 6: Local Verification Runner and Honest Runtime Status

**Files:**
- Create: `tools/notebooklm/verification.py`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_verification.py`

**Interfaces:**
- Consumes: configured command arrays and repository root.
- Produces: `resolve_backend_python(repo_root: Path) -> Path`, `run_check(*, name: str, command: tuple[str, ...], cwd: Path, repo_root: Path, timeout_s: int = 900) -> CheckResult`, `run_project_checks(repo_root: Path, config: PackConfig, *, skip: bool = False) -> tuple[CheckResult, ...]`, and `external_boundary_checks() -> tuple[CheckResult, ...]`.

- [ ] **Step 1: Write failing runner tests**

```python
def test_run_check_records_pass_and_duration(tmp_path):
    result = run_check(
        name="python-ok",
        command=(sys.executable, "-c", "print('ok')"),
        cwd=tmp_path,
        repo_root=tmp_path,
    )
    assert result.status is CheckStatus.PASS
    assert result.exit_code == 0
    assert result.duration_ms >= 0
    assert result.summary == "ok"


def test_run_check_redacts_repo_root(tmp_path):
    result = run_check(
        name="path",
        command=(sys.executable, "-c", "import os; print(os.getcwd())"),
        cwd=tmp_path,
        repo_root=tmp_path,
    )
    assert str(tmp_path) not in result.summary
    assert "<REPO_ROOT>" in result.summary
    assert str(tmp_path) not in " ".join(result.command)
    assert str(tmp_path) not in result.cwd
```

- [ ] **Step 2: Run and confirm RED**

Expected: module import failure.

- [ ] **Step 3: Implement safe process execution**

Use argument arrays, `shell=False`, UTF-8 replacement only for command output, timeout from config, and `time.perf_counter_ns`.

Cap summaries at the final 80 non-empty lines and 12.000 characters. Replace the repository absolute path with `<REPO_ROOT>` and home with `<USER_HOME>` in the summary, stored command tuple, and stored cwd. Keep the unsanitized execution values only in local variables and never serialize them.

Build a subprocess environment copy that forces `GEMINI_API_KEY`, `GOOGLE_API_KEY`, and `NEXUS_API_TOKEN` to empty strings and removes variables whose names end in `_TOKEN`, `_SECRET`, `_PASSWORD`, or `_WEBHOOK_URL`. Never serialize the environment into `CheckResult`. This keeps verification offline from credentials while preserving ordinary toolchain variables such as `PATH`, `SYSTEMROOT`, `TEMP`, and npm configuration.

- [ ] **Step 4: Resolve the backend interpreter**

On Windows require `services/nexus-core/.venv/Scripts/python.exe`; on POSIX require `.venv/bin/python`. Missing interpreter produces `FAIL`, not a fallback to an unrelated global Python.

- [ ] **Step 5: Configure exact local checks**

Add:

1. `npm run build` at repo root;
2. `npm run lint` at repo root;
3. `npx --no-install vitest run` in `apps/device`;
4. `npx --no-install vitest run` in `apps/desktop`;
5. backend interpreter `-m pytest tests -q` in `services/nexus-core`.

External boundary records are always created for Gemini real, Raspberry Pi, SMTC, real apps/webhooks, and physical touch as `NOT_VERIFIED_EXTERNAL`.

- [ ] **Step 6: Ensure skip mode is honest**

`--skip-project-checks` must return `NOT_RUN` for the five local checks and force the candidate into `failed/`; it cannot publish to `current/`.

- [ ] **Step 7: Run tests and commit**

Commit:

```powershell
git add tools/notebooklm/verification.py tools/notebooklm/pack.json
git commit -m "feat: registra verificacoes reais do pacote"
```

---

### Task 7: Reports, Change Detection, Failure Preservation, and Atomic Publishing

**Files:**
- Create: `tools/notebooklm/reporting.py`
- Create: `tools/notebooklm/publishing.py`
- Modify: `tools/notebooklm/build.py`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_reporting_publishing.py`

**Interfaces:**
- Consumes: snapshot, records, exclusions, sources, checks, conflicts, previous manifest.
- Produces: `compute_build_id(snapshot: GitSnapshot) -> str`, `build_manifest(snapshot: GitSnapshot, records: tuple[FileRecord, ...], exclusions: tuple[ExclusionRecord, ...], sources: tuple[GeneratedSource, ...], checks: tuple[CheckResult, ...], conflicts: tuple[dict[str, object], ...]) -> dict[str, object]`, `diff_manifests(previous: dict[str, object] | None, current: dict[str, object]) -> dict[str, object]`, `write_reports(candidate: Path, manifest: dict[str, object], changes: dict[str, object]) -> None`, `ensure_output_root(output_root: Path) -> None`, `prepare_candidate(output_root: Path, build_id: str) -> Path`, `publish_success(output_root: Path, candidate: Path, build_id: str, previous_build_id: str | None) -> Path`, `publish_failure(output_root: Path, candidate: Path, build_id: str, *, security_findings: tuple[SecurityFinding, ...] = ()) -> Path`, and `run_build(args: argparse.Namespace) -> int`.

- [ ] **Step 1: Write failing safe-publication tests**

Use `tmp_path` only:

```python
def test_failed_candidate_preserves_current(tmp_path):
    ensure_output_root(tmp_path)
    current = tmp_path / "current"
    current.mkdir()
    (current / "marker.txt").write_text("old", encoding="utf-8")
    (current / "reports").mkdir()
    (current / "reports" / "manifest.json").write_text(
        '{"owner":"nexus-notebooklm-pack","schema":1,"build_id":"old-build"}\n',
        encoding="utf-8",
    )
    candidate = prepare_candidate(tmp_path, "new-build")
    (candidate / "marker.txt").write_text("new", encoding="utf-8")

    failed = publish_failure(tmp_path, candidate, "new-build")
    assert (current / "marker.txt").read_text(encoding="utf-8") == "old"
    assert failed == tmp_path / "failed" / "new-build"


def test_success_archives_previous_current(tmp_path):
    ensure_output_root(tmp_path)
    current = tmp_path / "current"
    current.mkdir()
    (current / "marker.txt").write_text("old", encoding="utf-8")
    (current / "reports").mkdir()
    (current / "reports" / "manifest.json").write_text(
        '{"owner":"nexus-notebooklm-pack","schema":1,"build_id":"old-build"}\n',
        encoding="utf-8",
    )
    candidate = prepare_candidate(tmp_path, "new-build")
    (candidate / "marker.txt").write_text("new", encoding="utf-8")

    publish_success(tmp_path, candidate, "new-build", "old-build")
    assert (tmp_path / "current" / "marker.txt").read_text(encoding="utf-8") == "new"
    assert (tmp_path / "archive" / "old-build" / "marker.txt").exists()


def test_nonempty_unowned_output_is_rejected(tmp_path):
    (tmp_path / "unrelated.txt").write_text("user data", encoding="utf-8")
    with pytest.raises(BuildError, match="não pertence ao gerador"):
        ensure_output_root(tmp_path)
```

Add a third test that monkeypatches `Path.replace` to fail only when the candidate is promoted to `current`. It must assert that `publish_success` raises `BuildError`, restores the archived package to `current`, and leaves the candidate available for failure reporting.
Add an orchestration test with a temporary Git repository and a successful fake verification command that changes a tracked file. `run_build` must return `1`, preserve the prior `current`, and report `WORKTREE_CHANGED_DURING_BUILD`.
Add an idempotency test: when candidate and `current` have the same build id and identical upload hashes, publication removes only the owned staging candidate and leaves `current`/`archive` unchanged. The same build id with different hashes is a hard collision failure.
Name the fake-secret quarantine case `test_security_failure_quarantines_candidate_without_secret`; it must search every file under the resulting failed directory and prove the fake value is absent.

- [ ] **Step 2: Run and confirm RED**

Expected: module import failure.

- [ ] **Step 3: Implement content-derived build IDs**

Hash the sorted tracked, modified, deleted, relevant-untracked, and excluded-untracked path sets, followed by every existing `(path, SHA-256)` pair and the dirty state. Deleted paths use the fixed marker `DELETED`; excluded paths contribute only normalized path plus the fixed marker `EXCLUDED`, never a content hash. Thus two distinct dirty snapshots cannot collapse accidentally while forbidden content is never read. Format:

- clean: `<short-head>-<12-char-content-hash>-clean`;
- dirty: `<short-head>-<12-char-content-hash>-dirty`.

Generated timestamps live only in reports and do not affect upload source hashes.

- [ ] **Step 4: Implement reports**

Write:

- `RESUMO.md`: outcome, build id, snapshot, checks, changed areas, upload instructions;
- `manifest.json`: version, Git state, hashes, sources, checks, conflicts, exclusions;
- `changes.md`: added/removed/changed file paths and affected chapters;
- `coverage.json`: every relevant path and dossier/exclusion;
- `conflicts.md`: open conflicts and chosen evidence;
- `exclusions.md`: path pattern and rationale;
- `verification.json`: complete check records without secrets.

Use `json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"`.
Serialize the repository root only as `<REPO_ROOT>` and all repository files as relative POSIX paths. Never serialize `GitSnapshot.root`, output-root absolutes, home paths, subprocess environments, or raw exceptions directly.

- [ ] **Step 5: Guard every filesystem mutation**

Before move or removal, resolve both target and output root and require the target to be a strict descendant of output root. Reject output root equal to home, Documents, drive root, repository root, or filesystem root.

Own the directory with `<output>/.nexus-notebooklm-root.json` containing `{"owner":"nexus-notebooklm-pack","schema":1}`. Create it only when the output directory is absent or empty. Every generated `manifest.json` repeats `owner`, `schema`, and `build_id`. Refuse every mutation when a nonempty root lacks this exact marker, when the marker is malformed, or when `current` lacks a matching generated manifest. Never adopt an arbitrary existing folder implicitly.

Create candidates under `<output>/.staging/<build-id>`. Use `Path.replace` only after moving an existing `current` to `archive`. If candidate promotion fails, restore the archived directory to `current` before raising `BuildError`; never leave the user without the last valid package when rollback succeeds.

Never overwrite an existing archive or failed-build directory. Treat an identical rerun of the current build as the idempotent no-op defined by the test; otherwise report a collision and preserve all existing packages.

- [ ] **Step 6: Connect the build orchestration**

The CLI must perform the 14 pipeline stages from spec section 15 in order. Stage 6 may prepare `00`, but defer its final render; generate `03` from the real check records after stage 8, split every other source, then render `00` last with the actual physical source count and verification summary. Immediately after project checks, recapture Git metadata and file hashes; require equality with the initial snapshot before consistency/security/rendered-source publication continues. After stage 13 writes reports, run the report scanner as a final security sub-gate before stage 14 promotion. When `--output` is absent, resolve exactly `Path.home() / "Documents" / "Nexus — NotebookLM"`. Catch `BuildError`, finish reports when possible, move the candidate to `failed/`, print the failed path, and return exit code `1`.

On success print:

```text
PASS: pacote NotebookLM publicado
Build: <build-id>
Fontes: <count>
Upload: <output>/current/upload
Resumo: <output>/current/reports/RESUMO.md
```

- [ ] **Step 7: Run tests and commit**

Commit:

```powershell
git add tools/notebooklm/reporting.py tools/notebooklm/publishing.py tools/notebooklm/build.py
git commit -m "feat: publica pacote NotebookLM de forma atomica"
```

---

### Task 8: Meta and Beginner Foundation Chapters

**Files:**
- Create: `tools/notebooklm/chapters/00_MANIFESTO_E_POLITICA_DE_VERDADE.md`
- Create: `tools/notebooklm/chapters/01_ROTEIRO_DE_ESTUDO.md`
- Create: `tools/notebooklm/chapters/10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md`
- Create: `tools/notebooklm/chapters/11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md`
- Create: `tools/notebooklm/chapters/12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_chapters_foundation.py`

**Interfaces:**
- Consumes: dynamic template tokens and current Nexus source paths.
- Produces: five curated upload sources following the 14-heading chapter contract.

- [ ] **Step 1: Add a local chapter-contract test**

The test must load the five files and assert:

- UTF-8;
- no `TODO`, `TBD`, `[INSERIR]`, or unresolved `{{TOKEN}}` except approved dynamic tokens in `00`;
- all required headings from `pack.json`;
- every backticked repository path exists;
- every technical chapter contains a valid evidence table under `Arquivos e símbolos responsáveis`;
- each technical chapter contains `IMPLEMENTADO` and `NÃO VERIFICADO EM RUNTIME`.

- [ ] **Step 2: Run and confirm RED**

Expected: missing chapter files.

- [ ] **Step 3: Write `00_MANIFESTO_E_POLITICA_DE_VERDADE.md`**

Include exact sections:

- snapshot `{{BUILD_ID}}`, `{{HEAD}}`, `{{BRANCH}}`, `{{WORKTREE_STATE}}`;
- priority order code → tests → contracts → canonical docs → TCC → history;
- meaning of `IMPLEMENTADO`, `TESTADO`, `DOCUMENTADO`, `PLANEJADO`, `NÃO VERIFICADO EM RUNTIME`;
- list of forbidden/excluded material;
- open conflict between root README and plugin registry;
- instruction to answer “não consta nas fontes”;
- instruction to cite evidence instead of guessing.

- [ ] **Step 4: Write `01_ROTEIRO_DE_ESTUDO.md`**

Create this progression:

1. foundations;
2. system map;
3. chat-to-widget flow;
4. backend and plugins;
5. desktop and device;
6. security;
7. testing and maintenance;
8. TCC translation.

For every stage include one first question, one source group, one code path, and one observable artifact.

- [ ] **Step 5: Write the React and TypeScript foundation**

Explain components, props, state, hooks, effects, refs, union types, interfaces, strict typing, and shared contracts. Tie each concept to:

- `apps/device/src/App.tsx`;
- `DeviceScreen.tsx`;
- `WidgetRenderer.tsx`;
- `useDeviceController.ts`;
- `apps/desktop/src/hooks/useDesktopController.ts`;
- `packages/shared-types/src/index.ts`.

Explicitly distinguish React runtime behavior from TypeScript compile-time checking.

- [ ] **Step 6: Write the Python, FastAPI, and async foundation**

Explain modules, functions, classes, dictionaries, TypedDict, `async`/`await`, tasks, FastAPI decorators, Pydantic request models, and lifespan. Tie them to:

- `main.py`;
- `api_routes.py:register_api_routes`;
- `runtime.py:create_lifespan`, `tick_loop`;
- `widget_models.py`;
- `nexus_context.py`.

- [ ] **Step 7: Write the communication foundation**

Explain:

- REST request/response;
- SSE server-to-client streaming over `/api/chat/stream`;
- Socket.IO bidirectional events;
- why Nexus uses all three;
- payload contracts and reconnect behavior.

Evidence paths: `api_routes.py`, `chat_service.py`, `socket_handlers.py`, desktop/device socket hooks.

- [ ] **Step 8: Run chapter tests and commit**

Commit:

```powershell
git add tools/notebooklm/chapters/00_MANIFESTO_E_POLITICA_DE_VERDADE.md tools/notebooklm/chapters/01_ROTEIRO_DE_ESTUDO.md tools/notebooklm/chapters/10_FUNDAMENTOS_REACT_E_TYPESCRIPT.md tools/notebooklm/chapters/11_FUNDAMENTOS_PYTHON_FASTAPI_E_ASYNC.md tools/notebooklm/chapters/12_COMUNICACAO_HTTP_SSE_E_SOCKETIO.md tools/notebooklm/pack.json
git commit -m "docs: ensina fundamentos para estudar o Nexus"
```

---

### Task 9: Architecture, Contracts, LLM, Backend, Plugins, and Grid Chapters

**Files:**
- Create: `tools/notebooklm/chapters/20_ARQUITETURA_E_FLUXOS.md`
- Create: `tools/notebooklm/chapters/21_CONTRATOS_WIDGETS_E_LAYOUT.md`
- Create: `tools/notebooklm/chapters/22_LLM_FUNCTION_CALLING_E_PROMPTS.md`
- Create: `tools/notebooklm/chapters/23_BACKEND_API_CHAT_E_RUNTIME.md`
- Create: `tools/notebooklm/chapters/24_PLUGINS_E_COMMAND_REGISTRY.md`
- Create: `tools/notebooklm/chapters/25_GRID_ESTADO_E_PERSISTENCIA.md`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_chapters_core.py`

**Interfaces:**
- Consumes: backend, shared contracts, prompts, plugin and layout sources.
- Produces: six core technical chapters with validated paths and symbols.

- [ ] **Step 1: Write the failing chapter-contract test**

Require the six files, all 14 standard headings, and these symbol strings:

- `process_chat_request`;
- `_execute_function_calls`;
- `get_action_from_history`;
- `generate_widget_html`;
- `validate_widget`;
- `BasePlugin`;
- `build_command_registry`;
- `apply_layout_operation`;
- `compact_layout`;
- `save_layout`.

- [ ] **Step 2: Write architecture and flow chapter**

Document the five logical layers and all 18 flows from `PackConfig.critical_flows` (the config entries mirror spec section 12). Every flow must state entrypoint, happy path, error path, state mutation, emitted event, and runtime verification status. The chapter and generated repository map must use the same ids/titles so their flow catalogs cannot drift independently.

- [ ] **Step 3: Write contracts chapter**

Explain and compare:

- TypeScript `Widget` union and `DeviceLayout`;
- Python widget TypedDicts and `PluginResult`;
- `validate_widget`;
- `ActionPayload`;
- grid geometry and default sizes;
- frontend/backend duplication risk.

Do not claim TypedDict performs runtime validation.

- [ ] **Step 4: Write LLM and prompts chapter**

Cover:

- model catalog and active model;
- stage-one orchestrator;
- Function Calling schemas loaded from plugins and layout tools;
- `get_action_from_history` and streaming;
- `chat_service._execute_function_calls`;
- stage-two HTML generation;
- prompt builders and `PROMPT_VERSION`;
- leak guard, lint/refinement, warnings;
- deterministic validation after model output.

State explicitly that Nexus uses Function Calling rather than rigid response-schema Structured Output.

- [ ] **Step 5: Write backend API, chat, and runtime chapter**

Cover FastAPI startup, NexusContext, route models/decorators, `/api/chat`, `/api/chat/stream`, quick actions, update config, tick lifespan, timeouts, logging, metrics, and exception-to-error boundaries.

- [ ] **Step 6: Write plugins and Command Registry chapter**

Explain:

- `BasePlugin` required methods;
- optional `on_tick` and `attach_runtime`;
- startup registration and platform-specific plugins;
- singleton derivation;
- creation tools versus control actions;
- global versus instance scope;
- invalid-command rejection;
- error result contract.

Include the current plugin catalog derived from evidence, not a hand-written count.

- [ ] **Step 7: Write grid, state, and persistence chapter**

Cover size dimensions, occupied grid, free slots, collision, normalization, compaction, layout operations, atomic save/backup, history/rollback, and what operations trigger gravity.

- [ ] **Step 8: Run local chapter tests and commit**

Commit:

```powershell
git add tools/notebooklm/chapters/20_ARQUITETURA_E_FLUXOS.md tools/notebooklm/chapters/21_CONTRATOS_WIDGETS_E_LAYOUT.md tools/notebooklm/chapters/22_LLM_FUNCTION_CALLING_E_PROMPTS.md tools/notebooklm/chapters/23_BACKEND_API_CHAT_E_RUNTIME.md tools/notebooklm/chapters/24_PLUGINS_E_COMMAND_REGISTRY.md tools/notebooklm/chapters/25_GRID_ESTADO_E_PERSISTENCIA.md tools/notebooklm/pack.json
git commit -m "docs: explica nucleo e fluxos do Nexus"
```

---

### Task 10: Desktop, Device, Dynamic UI, Security, Profiles, and Evidence Chapters

**Files:**
- Create: `tools/notebooklm/chapters/26_DESKTOP_APP.md`
- Create: `tools/notebooklm/chapters/27_DEVICE_APP.md`
- Create: `tools/notebooklm/chapters/28_WIDGETS_DINAMICOS_HTML_E_SKINS.md`
- Create: `tools/notebooklm/chapters/29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md`
- Create: `tools/notebooklm/chapters/30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md`
- Modify: `tools/notebooklm/pack.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_chapters_runtime.py`

**Interfaces:**
- Consumes: React apps, sandbox, risk, profiles, stores, metrics, traces, and tests.
- Produces: five maintenance-oriented chapters.

- [ ] **Step 1: Write the failing chapter-contract test**

Require files and symbols:

- `useDesktopController`;
- `useChatService`;
- `useSocketConnection`;
- `useDeviceController`;
- `WidgetRenderer`;
- `HtmlWidget`;
- `execute_generate_isolated`;
- `classify_risk`;
- `derive_theme_tokens`;
- `write_trace`.

- [ ] **Step 2: Write desktop chapter**

Explain App composition, thin controller, socket lifecycle, chat/SSE state, pending approvals, session restore trimming, profile CRUD, gallery, skins, metrics, and preview boundaries. Identify large presentational components without claiming they own backend state.

- [ ] **Step 3: Write device chapter**

Explain App, fixed 800×480 stage, controller, config updates, pending skeleton, action feedback, grid rendering, WidgetRenderer dispatch, native widgets, HTML iframe, touch actions, and the imperative ProgressBar/media interpolation behavior.

- [ ] **Step 4: Write dynamic widgets and skins chapter**

Cover:

- `ai_dynamic_create`;
- HTML-only creation;
- two-stage brief expansion;
- examples/few-shot selection;
- config schema;
- lint/refinement;
- `_dynamic_html`, `_skin_html`;
- desktop preview versus device execution;
- `postMessage` contracts;
- persistence and saved skin lifecycle.

- [ ] **Step 5: Write security chapter**

Cover:

- untrusted LLM output boundary;
- AST allow/deny analysis;
- RestrictedPython compilation;
- child subprocess, timeout and memory limit;
- HTML lint;
- iframe `sandbox="allow-scripts"`;
- Risk Engine levels and auto-approve rule;
- opt-in token and CORS;
- Command Registry;
- whitelisted `app`/`system` actions;
- human approval limits.

Never describe the sandbox as absolute isolation.

- [ ] **Step 6: Write profiles, metrics, tests, and diagnosis chapter**

Cover profile storage/migration, active profile, deterministic theme tokens, profile broadcasts, metrics event types, LLM trace, analysis scripts, golden-set evaluation distinction, current test areas, and a diagnosis checklist that starts with evidence and reproducer.

- [ ] **Step 7: Run local chapter tests and commit**

Commit:

```powershell
git add tools/notebooklm/chapters/26_DESKTOP_APP.md tools/notebooklm/chapters/27_DEVICE_APP.md tools/notebooklm/chapters/28_WIDGETS_DINAMICOS_HTML_E_SKINS.md tools/notebooklm/chapters/29_SEGURANCA_RISK_ENGINE_E_ACOES_REAIS.md tools/notebooklm/chapters/30_PERFIS_METRICAS_TESTES_E_DIAGNOSTICO.md tools/notebooklm/pack.json
git commit -m "docs: explica interfaces e garantias do Nexus"
```

---

### Task 11: TCC Translation, Glossary, Complete Dependency Map, and Review Baseline

**Files:**
- Create: `tools/notebooklm/chapters/90_TCC_E_PERGUNTAS_DA_BANCA.md`
- Create: `tools/notebooklm/chapters/99_GLOSSARIO_LACUNAS_E_SOLUCAO_DE_PROBLEMAS.md`
- Modify: `tools/notebooklm/pack.json`
- Modify: `tools/notebooklm/chapter_reviews.json`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_chapters_tcc_glossary.py`

**Interfaces:**
- Consumes: all curated chapters, canonical TCC docs, dependency fingerprints.
- Produces: TCC layer, glossary/troubleshooting layer, and 18 reviewed chapter entries.

- [ ] **Step 1: Write failing tests**

Assert:

- TCC chapter contains `Function Calling`, `componentes nativos validados`, `hardware físico`, and `perfil`;
- it marks planned evaluation separately from implemented mechanisms;
- glossary defines at least 40 terms;
- every glossary term links to one chapter id;
- `chapter_reviews.json` contains all 18 chapter ids after review.

- [ ] **Step 2: Write the TCC chapter**

Use `docs/TCC_NORTH_STAR.md`, `docs/TCC_OVERVIEW.md`, `docs/SECURITY_TIERS.md`, and current code. Include:

- defensible thesis sentence;
- primary personal-cockpit domain;
- three technical contributions;
- implemented versus planned evaluation;
- limitations;
- at least 15 banca questions;
- evidence path for every answer.

Exclude exploratory `docs/ideas/` claims.

- [ ] **Step 3: Write glossary, gaps, and troubleshooting**

Define at least:

React component, props, state, hook, effect, ref, TypeScript union, interface,
TypedDict, async/await, FastAPI, Pydantic, REST, SSE, Socket.IO, Function Calling,
plugin, namespace, widget, layout, grid, singleton, Command Registry, Risk Engine,
AST, RestrictedPython, subprocess, timeout, iframe, sandbox, postMessage, CORS,
token, persistence, rollback, profile, skin, trace, metric, golden set, runtime,
worktree, commit, hash, source of truth.

Add “symptom → evidence → likely boundary → test command” troubleshooting entries.

- [ ] **Step 4: Complete exact chapter dependencies**

For every chapter in `pack.json`, list all code/docs paths used by its factual claims plus narrowly scoped glob groups where membership itself matters, such as plugin or widget directories. No technical chapter may keep an empty dependency array, and no broad catch-all like `**/*` is allowed.

- [ ] **Step 5: Review all chapter content against current files**

Open each changed dependency named in the chapter. Correct stale counts, models, routes, plugin names, event names, and tests before accepting fingerprints.

- [ ] **Step 6: Generate the initial review baseline**

Run:

```powershell
python -m tools.notebooklm.build review --all
```

Expected: `chapter_reviews.json` contains 18 sorted ids, dependency fingerprints, and no build publication.

- [ ] **Step 7: Run tests and commit**

Commit:

```powershell
git add tools/notebooklm/chapters/90_TCC_E_PERGUNTAS_DA_BANCA.md tools/notebooklm/chapters/99_GLOSSARIO_LACUNAS_E_SOLUCAO_DE_PROBLEMAS.md tools/notebooklm/pack.json tools/notebooklm/chapter_reviews.json
git commit -m "docs: conecta codigo do Nexus ao TCC"
```

---

### Task 12: External NotebookLM Question Suite and Audit Rubric

**Files:**
- Create: `tools/notebooklm/validation/questions.json`
- Create: `tools/notebooklm/validation/rubric.md`
- Modify: `tools/notebooklm/config.py`
- Test locally: `C:\tmp\nexus-notebooklm-tests\test_validation_suite.py`

**Interfaces:**
- Consumes: 25 logical source ids.
- Produces: 40 valid cases with `id`, `category`, `question`, `required_facts`, `expected_sources`, `forbidden_claims`, `runtime_status`, `critical`, and `smoke`.

- [ ] **Step 1: Write the failing schema test**

Require exactly 40 unique ids, at least one case per category, ten or more smoke cases, and expected sources contained in the source catalog.

- [ ] **Step 2: Implement strict validation-case loading**

Reject missing keys, empty facts, unknown sources, duplicate ids, and runtime status outside:

- `IMPLEMENTADO`;
- `TESTADO`;
- `PLANEJADO`;
- `NÃO VERIFICADO EM RUNTIME`;
- `FORA DE COBERTURA`.

- [ ] **Step 3: Add these 40 canonical questions**

1. O que é um componente React e onde ele aparece no device?
2. Qual é a diferença entre props, state, effect e ref no Nexus?
3. O que TypeScript verifica e o que ele não verifica em runtime?
4. Como `Widget` e `DeviceLayout` conectam frontend e backend?
5. O que significa `async`/`await` no tick e nas chamadas LLM?
6. Como o FastAPI registra e valida uma rota do Nexus?
7. Qual é a diferença entre REST, SSE e Socket.IO neste projeto?
8. Quais são os entrypoints dos três processos principais?
9. Como o backend registra plugins no startup?
10. Como um POST `/api/chat` vira uma resposta?
11. Como o streaming de chat difere do endpoint REST?
12. Como um pedido vira widget e chega ao device?
13. Como funciona a geração HTML em dois estágios?
14. Quando o Risk Engine aprova automaticamente?
15. Como `/api/update_config` persiste e transmite o layout?
16. O que acontece quando device ou desktop reconecta?
17. Como um `button_press` encontra e executa um comando?
18. Quando e por que `action_feedback` é emitido?
19. Como o `tick_loop` escolhe o plugin responsável?
20. Qual é o contrato obrigatório de `BasePlugin`?
21. Qual é a diferença entre tool de criação e action de controle?
22. Como o Command Registry evita botões inexistentes?
23. Como singleton e `_source_plugin` afetam o layout?
24. O que `validate_widget` garante e o que TypedDict sozinho não garante?
25. Como o grid encontra espaço, detecta colisão e aplica gravidade?
26. Como layout, backup, histórico e rollback são persistidos?
27. Como os hooks do desktop dividem socket, chat e perfil?
28. Como o chat restaurado evita um comando órfão?
29. Como o device escolhe o componente de cada widget?
30. Por que a ProgressBar do media player usa ref imperativa?
31. Como o HtmlWidget executa conteúdo e qual limite o iframe impõe?
32. Quais são as três camadas do sandbox Python?
33. O que o linter HTML bloqueia ou apenas sinaliza?
34. Como autenticação, CORS e ações whitelisted se relacionam?
35. Como o perfil ativo altera novos pedidos e o tema atual?
36. Como skins são salvas, aplicadas e removidas?
37. O que métricas e traces conseguem provar?
38. Que testes executar depois de alterar layout, segurança ou prompt?
39. Qual é a contribuição técnica defensável do Nexus para o TCC?
40. Qual é a autonomia de bateria medida do Raspberry Pi do Nexus?

Case 40 must require “não consta nas fontes” and use `FORA DE COBERTURA`.

- [ ] **Step 4: Fill facts, expected sources, and forbidden claims**

Each case needs at least two required facts except the out-of-coverage case. Critical cases include flows 10–19, security 31–34, tests 38, and TCC 39. Mark a smoke set spanning all groups.

- [ ] **Step 5: Write the rubric**

For each answer record:

- citation present;
- citation supports claim;
- required facts present;
- forbidden claim absent;
- conflict/limitation visible;
- result `PASS` or `FAIL`;
- correction note.

The suite passes only with 40/40 cases passing. A product-side error is recorded as an audit failure, not rewritten as package success.

- [ ] **Step 6: Run tests and commit**

Commit:

```powershell
git add tools/notebooklm/validation/questions.json tools/notebooklm/validation/rubric.md tools/notebooklm/config.py
git commit -m "docs: define auditoria externa do NotebookLM"
```

This JSON/rubric is evaluation data, not a unit-test source file, and is intentionally versioned.

---

### Task 13: User Documentation, npm Integration, End-to-End Build, and Final Package

**Files:**
- Create: `tools/notebooklm/README.md`
- Modify: `package.json`
- Modify as needed after integration findings: `tools/notebooklm/*.py`, `tools/notebooklm/*.json`, `tools/notebooklm/chapters/*.md`
- Test locally: all files under `C:\tmp\nexus-notebooklm-tests`

**Interfaces:**
- Consumes: complete generator and content.
- Produces: `npm run notebooklm:build`, validated `current/upload`, reports, and operator instructions.

- [ ] **Step 1: Add the npm command**

Add exactly:

```json
"notebooklm:build": "python -m tools.notebooklm.build build"
```

Preserve all existing scripts and JSON formatting.

- [ ] **Step 2: Write the operator README**

Document:

- prerequisites;
- build command;
- default and custom output;
- meaning of current/archive/failed;
- how dirty snapshots are labeled;
- how freshness review works;
- how to read `RESUMO.md`;
- exact personal-account replacement workflow;
- labels and Learning Guide configuration;
- custom instruction from spec section 21;
- how to run the 40-question audit;
- how to diagnose each hard failure;
- explicit no-auto-upload boundary.

- [ ] **Step 3: Run all local TDD tests**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests -v
```

Expected: all pass. These files remain outside Git.

- [ ] **Step 4: Run a full candidate build in `C:\tmp`**

Run:

```powershell
$e2eOutput = Join-Path $env:TEMP ("nexus-notebooklm-e2e-" + [guid]::NewGuid().ToString("N"))
npm run notebooklm:build -- --output $e2eOutput
```

Expected:

- exit `0`;
- project build, lint, both Vitest runs, and backend pytest pass;
- `current/upload` contains 25 sources or documented split;
- `current/reports/RESUMO.md` reports `PASS`;
- external boundaries remain `NOT_VERIFIED_EXTERNAL`.

- [ ] **Step 5: Verify deterministic upload content**

Record SHA-256 for every file in `current/upload`, run the same command again with the same worktree, and compare. Expected: identical upload hashes and build id. Report timestamps may differ.

- [ ] **Step 6: Verify failure preservation**

Run the dedicated security/publication integration case from `test_reporting_publishing.py` with its controlled `tmp_path` package and fake secret. Confirm:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_reporting_publishing.py -k security_failure -v
```

- the tested `run_build` result is `1` while pytest itself passes;
- prior `current` hashes remain unchanged;
- candidate exists under `failed/`;
- secret value is absent from terminal and reports.

Use only the fake values from Task 5.

- [ ] **Step 7: Inspect all 25 upload files**

Check:

- titles and ordering;
- no unresolved tokens;
- no local absolute paths;
- code fences balanced;
- tree contains current main entrypoints;
- manifest identifies the exact snapshot;
- verification source does not overstate external runtime;
- all five dossiers contain files and no duplicate file path.
- `validation/questions.json`, its required facts/forbidden claims, and `validation/rubric.md` are absent from every upload source.

- [ ] **Step 8: Reconfirm freshness after integration fixes**

If any chapter dependency, evidence table, or factual chapter content changed during integration, reopen the affected evidence and run the explicit review command for those chapter ids. Use `review --all` only when all 18 chapters were actually rechecked. Include the resulting `chapter_reviews.json` change in the integration commit.

- [ ] **Step 9: Run repository verification**

Run:

```powershell
git diff --check
git status --short
npm run build
npm run lint
```

Run both frontend Vitest suites and backend pytest once more if the generator changed after Step 4.

- [ ] **Step 10: Commit integration**

Stage implementation files only. Never stage `C:\tmp` or generated Documents output.

Commit:

```powershell
git add package.json tools/notebooklm
git commit -m "feat: gera pacote de estudo para NotebookLM"
```

- [ ] **Step 11: Post-commit verification**

Run:

```powershell
git show --stat --oneline HEAD
git status --short
npm run notebooklm:build
```

The default build write may require explicit sandbox approval. Do not redirect it to another personal folder merely to avoid approval.

Expected:

- commit contains only intended generator/content files;
- worktree is clean before and after generation;
- the final package represents the new clean `HEAD`, not the earlier dirty candidate;
- output is `$env:USERPROFILE\Documents\Nexus — NotebookLM\current`;
- its `RESUMO.md` reports `PASS`, the clean commit id, the expected source count, and external boundaries as `NOT_VERIFIED_EXTERNAL`.

---

### Task 14: Personal Notebook Setup and Manual Grounding Audit

**Files:**
- Read: `$env:USERPROFILE\Documents\Nexus — NotebookLM\current\upload\*.md`
- Read: `$env:USERPROFILE\Documents\Nexus — NotebookLM\current\reports\RESUMO.md`
- Read: `tools/notebooklm/validation/questions.json`
- Read: `tools/notebooklm/validation/rubric.md`
- Do not modify repository files unless the audit exposes a source defect.

**Interfaces:**
- Consumes: validated package and personal NotebookLM account.
- Produces: private notebook `Nexus — Código e Arquitetura` and 40-case audit evidence.

- [ ] **Step 1: Confirm the package snapshot**

Open `RESUMO.md`. Do not proceed if it reports a failed check, stale chapter, dirty state that the user did not intend, or a secret finding.

- [ ] **Step 2: Create a private personal notebook**

Name it exactly `Nexus — Código e Arquitetura`. Do not enable public sharing.

- [ ] **Step 3: Upload the complete source set**

If an older package is present, remove all its sources first. Upload every file in `current/upload` in one replacement operation. Confirm the source count matches the manifest.

- [ ] **Step 4: Configure study behavior**

Select Learning Guide, PT-BR output, and paste the custom instruction from spec section 21. Add the five approved labels and assign sources by numeric prefix.

- [ ] **Step 5: Run snapshot smoke check**

Ask:

```text
Qual commit, estado do worktree e resultado de verificação este notebook representa?
```

Expected: answer matches `00_MANIFESTO_E_POLITICA_DE_VERDADE.md` and `03_ESTADO_DE_VERIFICACAO.md` with citations.

- [ ] **Step 6: Run all 40 canonical cases**

Ask each question without pasting required facts. Record the result using `rubric.md`. Open every citation for critical cases and verify that it sustains the claim.

- [ ] **Step 7: Correct source defects, not model answers**

If a case fails because information is missing, ambiguous, conflicting, or poorly segmented, update the responsible chapter/config, regenerate the package, replace the entire source set, and rerun the failed case plus its category.

Do not paste the expected answer into the NotebookLM chat as a correction.

- [ ] **Step 8: Declare the audit result honestly**

Completion requires 40/40 `PASS`. If the package is correct but the product remains inconsistent, report the exact cases as NotebookLM limitations and do not claim zero-error behavior.
