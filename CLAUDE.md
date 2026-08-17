<!--
Keep this file intentionally small.

Shared repository instructions belong in AGENTS.md.
Claude-specific path rules should go in .claude/rules/ instead of expanding this file.
-->

@AGENTS.md

# Claude Code

Treat `AGENTS.md` as the canonical shared agent instructions for Nexus.

Keep this file Claude-specific and minimal. Do not duplicate architecture, API references, repository trees, or domain documentation here.

Use planning for ambiguous, architectural, security-sensitive, or multi-file changes. For straightforward localized changes, avoid unnecessary planning overhead.

When instructions apply only to particular files or directories, prefer path-scoped rules under `.claude/rules/`.
