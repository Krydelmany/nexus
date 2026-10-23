"""Where LLM-written candidates wait for a person, and where approved ones live.

Layout under the host-owned root (``generated_plugins/action_packages`` by default,
never versioned):

    candidates/<run_id>/provenance.json, attempt-N/...   one generation run each
    installed/<plugin_id>/plugin-spec.json, plugin/backend.py, approval.json

Approval is the only way a candidate reaches ``installed/``. It requires the run to
be ``awaiting-human-review`` and the caller to echo the exact sha256 they reviewed;
the bytes on disk are hashed again so a file changed after review is refused.
Nothing in the LLM path calls ``approve``: it is reached only from the Desktop.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .conformance import CONTRACTS_ROOT
from .spec import ActionSpecV01, parse_action_spec


RUN_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,95}$")
PLUGIN_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
DEFAULT_ROOT = Path(__file__).resolve().parents[1] / "generated_plugins" / "action_packages"


class CandidateError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


class ActionCandidateStore:
    def __init__(self, root: Path = DEFAULT_ROOT):
        self.root = Path(root)
        self.candidates_dir = self.root / "candidates"
        self.installed_dir = self.root / "installed"

    # ── runs ─────────────────────────────────────────────────────────────────

    def new_run_dir(self, plugin_id: str) -> Path:
        if not PLUGIN_ID.match(plugin_id) or not (CONTRACTS_ROOT / plugin_id).is_dir():
            raise CandidateError("unknown-contract", "Não há contrato para pedir esse plugin à IA.")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        self.candidates_dir.mkdir(parents=True, exist_ok=True)
        return self.candidates_dir / f"{plugin_id}-{stamp}-{secrets.token_hex(2)}"

    def _run_dir(self, run_id: str) -> Path:
        if not RUN_ID.match(run_id):
            raise CandidateError("unknown-candidate", "Versão não encontrada.")
        path = self.candidates_dir / run_id
        if not (path / "provenance.json").is_file():
            raise CandidateError("unknown-candidate", "Versão não encontrada.")
        return path

    def provenance(self, run_id: str) -> dict[str, Any]:
        record = _read_json(self._run_dir(run_id) / "provenance.json")
        if record is None:
            raise CandidateError("unreadable-candidate", "O registro dessa versão não pôde ser lido.")
        return record

    def summary(self, record: dict[str, Any]) -> dict[str, Any]:
        attempts = record.get("attempts") or []
        last = attempts[-1] if attempts else {}
        conformance = next((a["conformance"] for a in reversed(attempts) if a.get("conformance")), None)
        installed = self._approval(record.get("plugin_id", ""))
        return {
            "run_id": record.get("run_id"),
            "plugin_id": record.get("plugin_id"),
            "status": record.get("status"),
            "created_at": record.get("created_at"),
            "provider": record.get("provider"),
            "model": last.get("model"),
            "attempts": len(attempts),
            "tokens_in": sum(a.get("tokens_in") or 0 for a in attempts),
            "tokens_out": sum(a.get("tokens_out") or 0 for a in attempts),
            "candidate_sha256": (record.get("candidate") or {}).get("backend_sha256"),
            "conformance": None if conformance is None else {
                "status": conformance["status"], "summary": conformance["summary"],
                "scenarios": conformance["scenarios"],
            },
            "provider_error": last.get("provider_error") or record.get("error"),
            "review": record.get("review"),
            "active": installed is not None and installed.get("run_id") == record.get("run_id"),
        }

    def list(self) -> list[dict[str, Any]]:
        if not self.candidates_dir.is_dir():
            return []
        records = [
            record for path in self.candidates_dir.iterdir()
            if RUN_ID.match(path.name) and (record := _read_json(path / "provenance.json")) is not None
        ]
        records.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return [self.summary(record) for record in records]

    def detail(self, run_id: str) -> dict[str, Any]:
        record = self.provenance(run_id)
        run_dir = self._run_dir(run_id)
        candidate = record.get("candidate")
        code = None
        if candidate:
            code = (run_dir / candidate["backend"]).read_text(encoding="utf-8")
        else:
            # Show the last attempt that produced code, so a rejected run can still be read.
            for attempt in reversed(record.get("attempts") or []):
                path = run_dir / f"attempt-{attempt['index']}" / "plugin" / "backend.py"
                if path.is_file():
                    code = path.read_text(encoding="utf-8")
                    break
        attempts = [
            {key: attempt.get(key) for key in (
                "index", "kind", "model", "tokens_in", "tokens_out", "latency_ms",
                "source_policy", "provider_error", "diagnostic",
            )}
            for attempt in record.get("attempts") or []
        ]
        return {**self.summary(record), "code": code, "attempt_log": attempts}

    # ── human decision ───────────────────────────────────────────────────────

    def _decide(self, run_id: str, decision: str) -> tuple[Path, dict[str, Any]]:
        record = self.provenance(run_id)
        if record.get("status") != "awaiting-human-review":
            raise CandidateError("not-awaiting-review", "Essa versão não está esperando aprovação.")
        record["status"] = decision
        record["review"] = {"decision": decision, "decided_at": _now(), "by": "human (Desktop)"}
        return self._run_dir(run_id), record

    def approve(self, run_id: str, reviewed_sha256: str) -> tuple[ActionSpecV01, bytes, dict[str, Any]]:
        record = self.provenance(run_id)
        candidate = record.get("candidate") or {}
        if record.get("status") != "awaiting-human-review" or not candidate:
            raise CandidateError("not-awaiting-review", "Essa versão não está esperando aprovação.")
        run_dir = self._run_dir(run_id)
        source = (run_dir / candidate["backend"]).read_bytes()
        actual = hashlib.sha256(source).hexdigest()
        if reviewed_sha256 != candidate["backend_sha256"] or actual != candidate["backend_sha256"]:
            raise CandidateError("hash-mismatch", "O código mudou depois da revisão. Revise de novo.")
        plugin_id = record["plugin_id"]
        spec_bytes = (CONTRACTS_ROOT / plugin_id / "plugin-spec.json").read_bytes()
        parsed = parse_action_spec(spec_bytes)
        if parsed.status != "ok" or parsed.spec_sha256.value != record.get("spec_sha256"):
            raise CandidateError("contract-changed", "O contrato mudou depois que a IA escreveu o código.")

        approval = {"run_id": run_id, "backend_sha256": actual, "approved_at": _now(), "author": "llm",
                    "model": (record.get("attempts") or [{}])[-1].get("model")}
        target = self.installed_dir / plugin_id
        staging = self.installed_dir / f".{plugin_id}.staging"
        shutil.rmtree(staging, ignore_errors=True)
        (staging / "plugin").mkdir(parents=True)
        (staging / "plugin-spec.json").write_bytes(spec_bytes)
        (staging / "plugin" / "backend.py").write_bytes(source)
        (staging / "approval.json").write_text(json.dumps(approval, indent=2) + "\n", encoding="utf-8")
        shutil.rmtree(target, ignore_errors=True)
        staging.rename(target)

        _, record = self._decide(run_id, "approved")
        (run_dir / "provenance.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return parsed.spec, source, approval

    def reject(self, run_id: str) -> dict[str, Any]:
        run_dir, record = self._decide(run_id, "rejected-by-human")
        (run_dir / "provenance.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return self.summary(record)

    # ── installed packages ───────────────────────────────────────────────────

    def _approval(self, plugin_id: str) -> dict[str, Any] | None:
        if not PLUGIN_ID.match(plugin_id):
            return None
        return _read_json(self.installed_dir / plugin_id / "approval.json")

    def installed(self) -> list[tuple[ActionSpecV01, bytes, dict[str, Any]]]:
        """Approved packages whose bytes still match their approval record."""
        if not self.installed_dir.is_dir():
            return []
        packages = []
        for path in sorted(self.installed_dir.iterdir()):
            approval = self._approval(path.name)
            backend = path / "plugin" / "backend.py"
            if approval is None or not backend.is_file():
                continue
            source = backend.read_bytes()
            parsed = parse_action_spec((path / "plugin-spec.json").read_bytes())
            if parsed.status != "ok" or hashlib.sha256(source).hexdigest() != approval.get("backend_sha256"):
                continue
            packages.append((parsed.spec, source, approval))
        return packages

    def uninstall(self, plugin_id: str) -> bool:
        if self._approval(plugin_id) is None:
            return False
        shutil.rmtree(self.installed_dir / plugin_id)
        return True
