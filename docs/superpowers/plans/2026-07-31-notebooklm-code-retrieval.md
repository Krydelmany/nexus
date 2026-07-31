# NotebookLM Code Retrieval Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Gerar os cinco dossiês de código do Nexus como texto simples recuperável pelo NotebookLM, mantendo rastreabilidade e os gates existentes.

**Architecture:** Capítulos didáticos continuam em Markdown. `render_dossier` passa a serializar cada linha do código como `Lnnnnnn | conteúdo` entre marcadores textuais, enquanto configuração, divisão e catálogo passam a aceitar `.txt` para dossiês, preservar a extensão e particionar somente entre arquivos completos.

**Tech Stack:** Python 3.10+, pytest, JSON, PowerShell, npm workspaces.

## Global Constraints

- O pacote continua com 25 fontes lógicas e no máximo 45 fontes físicas.
- Não adicionar dependência nem automação de upload.
- Não incluir segredos, estado local, oráculo privado ou caminhos absolutos.
- Código e testes atuais vencem documentação e respostas do NotebookLM.
- O teste manual externo continua `NOT_VERIFIED_EXTERNAL` até novo upload.

---

### Task 1: Plain-text dossier contract

**Files:**
- Modify: `C:\tmp\nexus-notebooklm-tests\test_render_sources.py`
- Modify: `C:\tmp\nexus-notebooklm-tests\test_config.py`
- Modify: `tools/notebooklm/render_sources.py`
- Modify: `tools/notebooklm/config.py`
- Modify: `tools/notebooklm/pack.json`

**Interfaces:**
- Consumes: `DossierSpec`, `FileRecord`, `_decode_record`, `GeneratedSource`.
- Produces: `render_dossier(...) -> GeneratedSource` em texto simples e catálogo misto `.md`/`.txt`.

- [ ] **Step 1: Write failing renderer tests**

Assert that a dossier named `80_CODE.txt` contains these markers and no generated
Markdown fence:

```python
assert "ARQUIVO: services/nexus-core/main.py" in rendered.content
assert "INICIO DO CONTEUDO" in rendered.content
assert "FIM DO ARQUIVO: services/nexus-core/main.py" in rendered.content
assert "```python" not in rendered.content
assert "L000001 | from fastapi import FastAPI" in rendered.content
```

- [ ] **Step 2: Write failing config and split tests**

Require `.md` chapters, `.txt` dossiers, rejection of other suffixes, and:

```python
parts = split_source(source, max_words=20, max_bytes=10_000)
assert all(part.name.endswith(".txt") for part in parts)
```

Também exija que um dossiê com dois registros só possa ser dividido no marcador
anterior a `ARQUIVO:`; nenhum chunk pode conter apenas parte de um arquivo.

- [ ] **Step 3: Run RED tests**

Run:

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests\test_render_sources.py C:\tmp\nexus-notebooklm-tests\test_config.py -q
```

Expected: failures caused by Markdown fences, `.txt` rejection, or `.md` part names.

- [ ] **Step 4: Implement minimal renderer and suffix handling**

Replace adaptive fences with deterministic text markers and numbered source lines.
Preserve the text after `Lnnnnnn | ` and derive split names from the logical
suffix. Treat every complete `ARQUIVO` record as the minimum divisible unit.

- [ ] **Step 5: Rename the five logical dossier outputs**

Change only `80` through `84` from `.md` to `.txt` in `source_names`, `dossiers`
and validation expected-source references.

- [ ] **Step 6: Run GREEN tests**

Run the two focused files, then all tests in `C:\tmp\nexus-notebooklm-tests`.

---

### Task 2: Truthful study guidance

**Files:**
- Modify: `tools/notebooklm/chapters/21_CONTRATOS_WIDGETS_E_LAYOUT.md`
- Modify: `tools/notebooklm/README.md`
- Modify: `docs/superpowers/specs/2026-07-27-nexus-notebooklm-study-pack-design.md`
- Modify: `tools/notebooklm/chapter_reviews.json` through the review command

**Interfaces:**
- Consumes: current `ConfigUpdatePayload`, `socket_handlers.py`, `api_routes.py`.
- Produces: explicit conflict explanation and correct upload workflow for `.md` plus `.txt`.

- [ ] **Step 1: Add the current contract divergence**

State that TypeScript declares `version` and `layout`, while the two backend emit
sites send only `layout`; explain why runtime still works and why this is not full
contract parity.

- [ ] **Step 2: Update operator guidance**

Replace “all `.md` files” with “all files in `current/upload`”; document that code
dossiers use TXT because the manual audit showed fenced code was visible but not
retrievable.

- [ ] **Step 3: Update the original design as superseded**

Record that section 14's Markdown-fence format was invalidated by runtime product
evidence and point to the 2026-07-31 design.

- [ ] **Step 4: Review affected chapters**

Run:

```powershell
python -m tools.notebooklm.build review --chapter 21
```

Review any additional chapter reported stale because `pack.json` changed.

---

### Task 3: End-to-end verification and publication

**Files:**
- Read: `current/upload/*`
- Read: `current/reports/*`
- Modify: no production source unless a gate identifies a defect

**Interfaces:**
- Consumes: clean committed generator snapshot.
- Produces: final clean package and exact manual replacement instructions.

- [ ] **Step 1: Run local generator tests and static checks**

```powershell
services\nexus-core\.venv\Scripts\python.exe -m pytest C:\tmp\nexus-notebooklm-tests -q
git diff --check
```

- [ ] **Step 2: Run a candidate build**

```powershell
npm run notebooklm:build -- --output C:\tmp\nexus-notebooklm-retrieval-e2e
```

Expected: PASS, 25 logical sources, five TXT dossiers, no fences in TXT.

- [ ] **Step 3: Inspect structural invariants**

Check exact `ConfigUpdatePayload` and both emit calls in the generated TXT files,
unique start/end markers for every classified file, matching manifest hashes and
absence of the private validation oracle.

- [ ] **Step 4: Commit intended files**

```powershell
git add docs/superpowers/specs docs/superpowers/plans tools/notebooklm
git commit -m "fix: torna codigo recuperavel no NotebookLM"
```

- [ ] **Step 5: Regenerate on clean HEAD**

```powershell
npm run notebooklm:build
```

Expected: `current/reports/RESUMO.md` reports PASS and clean worktree.

- [ ] **Step 6: Perform final manual product smoke test**

After replacing every old source, ask NotebookLM to compare
`ConfigUpdatePayload` with the real `config_update` payload. Until this answer
contains citations supporting `version` versus `layout`, report the product smoke
as pending rather than PASS.
