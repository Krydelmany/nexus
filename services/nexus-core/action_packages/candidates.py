"""Where candidates wait for a person, and where approved ones live.

A candidate is written by the LLM or pasted by a person (``author`` in the
provenance); both pass the same checks and wait for the same approval. A proposal
is a contract the LLM drafted from a person's request; approving it creates the
contract that candidates are then written for.

Layout under the host-owned root (``generated_plugins/action_packages`` by default,
never versioned):

    candidates/<run_id>/provenance.json, attempt-N/...   one run each
    installed/<plugin_id>/plugin-spec.json, plugin/backend.py, approval.json
    proposals/<proposal_id>/provenance.json, attempt-N/  one request each
    contracts/<plugin_id>/plugin-spec.json, requirement.md, conformance.json,
                          labels.json, approval.json     approved proposals
    led-owner.json                                       which plugin has the LED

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

from .conformance import APPROVED_CONTRACTS_DIR, contract_folders, find_contract
from .proposal import RESERVED_IDS, contract_files, proposal_sha256, write_record
from .spec import ActionSpecV01, parse_action_spec


RUN_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,95}$")
PROPOSAL_ID = re.compile(r"^proposal-[0-9]{8}-[0-9]{6}-[0-9a-f]{4}$")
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

    def contract_dir(self, plugin_id: str) -> Path | None:
        return find_contract(plugin_id, self.root)

    def new_run_dir(self, plugin_id: str) -> Path:
        if not PLUGIN_ID.match(plugin_id) or self.contract_dir(plugin_id) is None:
            raise CandidateError("unknown-contract", "Não há contrato para esse plugin.")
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
            "author": record.get("author", "llm"),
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

    def _decide(self, run_id: str, decision: str, *, operator_id: str | None = None) -> tuple[Path, dict[str, Any]]:
        record = self.provenance(run_id)
        if record.get("status") != "awaiting-human-review":
            raise CandidateError("not-awaiting-review", "Essa versão não está esperando aprovação.")
        reviewer = operator_id or "human (Desktop)"
        record["status"] = decision
        record["review"] = {
            "decision": decision,
            "decided_at": _now(),
            "by": reviewer,
            "operator_id": operator_id or "local-dev",
        }
        return self._run_dir(run_id), record

    def approve(self, run_id: str, reviewed_sha256: str, *, operator_id: str | None = None) -> tuple[ActionSpecV01, bytes, dict[str, Any]]:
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
        contract = self.contract_dir(plugin_id)
        if contract is None:
            raise CandidateError("contract-changed", "O contrato desse plugin não existe mais.")
        spec_bytes = (contract / "plugin-spec.json").read_bytes()
        parsed = parse_action_spec(spec_bytes)
        if parsed.status != "ok" or parsed.spec_sha256.value != record.get("spec_sha256"):
            raise CandidateError("contract-changed", "O contrato mudou depois que o código foi escrito.")

        approval = {"run_id": run_id, "backend_sha256": actual, "approved_at": _now(),
                    "author": record.get("author", "llm"),
                    "model": (record.get("attempts") or [{}])[-1].get("model"),
                    "by": operator_id or "human (Desktop)",
                    "operator_id": operator_id or "local-dev"}
        target = self.installed_dir / plugin_id
        staging = self.installed_dir / f".{plugin_id}.staging"
        shutil.rmtree(staging, ignore_errors=True)
        (staging / "plugin").mkdir(parents=True)
        (staging / "plugin-spec.json").write_bytes(spec_bytes)
        (staging / "plugin" / "backend.py").write_bytes(source)
        (staging / "approval.json").write_text(json.dumps(approval, indent=2) + "\n", encoding="utf-8")
        shutil.rmtree(target, ignore_errors=True)
        staging.rename(target)

        _, record = self._decide(run_id, "approved", operator_id=operator_id)
        (run_dir / "provenance.json").write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return parsed.spec, source, approval

    def reject(self, run_id: str, *, operator_id: str | None = None) -> dict[str, Any]:
        run_dir, record = self._decide(run_id, "rejected-by-human", operator_id=operator_id)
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

    # ── proposals: a person's request becomes a contract ─────────────────────

    def contract_folders(self) -> list[Path]:
        return contract_folders(self.root)

    def taken_contract_ids(self) -> set[str]:
        return {folder.name for folder in self.contract_folders()} | set(RESERVED_IDS)

    def new_proposal_dir(self) -> Path:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        (self.root / "proposals").mkdir(parents=True, exist_ok=True)
        return self.root / "proposals" / f"proposal-{stamp}-{secrets.token_hex(2)}"

    def _proposal_dir(self, proposal_id: str) -> Path:
        path = self.root / "proposals" / proposal_id
        if not PROPOSAL_ID.match(proposal_id) or not (path / "provenance.json").is_file():
            raise CandidateError("unknown-proposal", "Proposta não encontrada.")
        return path

    def proposal(self, proposal_id: str) -> dict[str, Any]:
        record = _read_json(self._proposal_dir(proposal_id) / "provenance.json")
        if record is None:
            raise CandidateError("unreadable-candidate", "O registro dessa proposta não pôde ser lido.")
        return record

    def proposal_summary(self, record: dict[str, Any]) -> dict[str, Any]:
        attempts = record.get("attempts") or []
        last = attempts[-1] if attempts else {}
        proposal = record.get("proposal") or {}
        identity = (proposal.get("plugin_spec") or {}).get("identity") or {}
        return {
            "proposal_id": record.get("proposal_id"),
            "request": record.get("request"),
            "status": record.get("status"),
            "created_at": record.get("created_at"),
            "provider": record.get("provider"),
            "model": last.get("model"),
            "attempts": len(attempts),
            "tokens_in": sum(a.get("tokens_in") or 0 for a in attempts),
            "tokens_out": sum(a.get("tokens_out") or 0 for a in attempts),
            "proposal_sha256": record.get("proposal_sha256"),
            "plugin_id": identity.get("plugin_id"),
            "title": identity.get("title"),
            "summary_pt": proposal.get("summary_pt"),
            "unsupported_reason": record.get("unsupported_reason"),
            "provider_error": last.get("provider_error") or record.get("error"),
            "review": record.get("review"),
        }

    def list_proposals(self) -> list[dict[str, Any]]:
        folder = self.root / "proposals"
        if not folder.is_dir():
            return []
        records = [
            record for path in folder.iterdir()
            if PROPOSAL_ID.match(path.name) and (record := _read_json(path / "provenance.json")) is not None
        ]
        records.sort(key=lambda item: item.get("created_at") or "", reverse=True)
        return [self.proposal_summary(record) for record in records]

    def proposal_detail(self, proposal_id: str) -> dict[str, Any]:
        record = self.proposal(proposal_id)
        attempts = [
            {key: attempt.get(key) for key in (
                "index", "kind", "model", "tokens_in", "tokens_out", "latency_ms", "provider_error", "issues",
            )}
            for attempt in record.get("attempts") or []
        ]
        return {**self.proposal_summary(record), "proposal": record.get("proposal"), "attempt_log": attempts}

    def approve_proposal(self, proposal_id: str, reviewed_sha256: str, *, operator_id: str | None = None) -> Path:
        """The reviewed proposal becomes a contract; code can be written for it from now on."""
        record = self.proposal(proposal_id)
        proposal = record.get("proposal")
        if record.get("status") != "awaiting-human-review" or not proposal:
            raise CandidateError("not-awaiting-review", "Essa proposta não está esperando aprovação.")
        if reviewed_sha256 != record.get("proposal_sha256") or proposal_sha256(proposal) != reviewed_sha256:
            raise CandidateError("hash-mismatch", "A proposta mudou depois da revisão. Revise de novo.")
        plugin_id = proposal["plugin_spec"]["identity"]["plugin_id"]
        if plugin_id in self.taken_contract_ids():
            raise CandidateError("contract-exists", "Já existe um plugin com esse nome. Peça de novo.")
        approval = {"proposal_id": proposal_id, "proposal_sha256": reviewed_sha256, "approved_at": _now(),
                    "request": record.get("request"), "by": operator_id or "human (Desktop)",
                    "operator_id": operator_id or "local-dev"}
        contracts = self.root / APPROVED_CONTRACTS_DIR
        staging = contracts / f".{plugin_id}.staging"
        shutil.rmtree(staging, ignore_errors=True)
        staging.mkdir(parents=True)
        for name, data in contract_files(proposal, approval).items():
            (staging / name).write_bytes(data)
        parsed = parse_action_spec((staging / "plugin-spec.json").read_bytes())
        if parsed.status != "ok" or parsed.spec_sha256.value != proposal["spec_sha256"]:
            shutil.rmtree(staging, ignore_errors=True)
            raise CandidateError("contract-changed", "A ficha do plugin não confere com a proposta.")
        # A folder without approval.json is not a contract (a crash mid-approval); replace it.
        shutil.rmtree(contracts / plugin_id, ignore_errors=True)
        staging.rename(contracts / plugin_id)
        record["status"] = "approved"
        record["review"] = {
            "decision": "approved",
            "decided_at": _now(),
            "by": operator_id or "human (Desktop)",
            "operator_id": operator_id or "local-dev",
        }
        write_record(self._proposal_dir(proposal_id), record)
        return contracts / plugin_id

    def reject_proposal(self, proposal_id: str, *, operator_id: str | None = None) -> dict[str, Any]:
        record = self.proposal(proposal_id)
        if record.get("status") != "awaiting-human-review":
            raise CandidateError("not-awaiting-review", "Essa proposta não está esperando aprovação.")
        record["status"] = "rejected-by-human"
        record["review"] = {
            "decision": "rejected-by-human",
            "decided_at": _now(),
            "by": operator_id or "human (Desktop)",
            "operator_id": operator_id or "local-dev",
        }
        write_record(self._proposal_dir(proposal_id), record)
        return self.proposal_summary(record)

    # ── the one LED ──────────────────────────────────────────────────────────

    def led_owner(self) -> str | None:
        record = _read_json(self.root / "led-owner.json")
        owner = record.get("plugin_id") if record else None
        return owner if isinstance(owner, str) and PLUGIN_ID.match(owner) else None

    def set_led_owner(self, plugin_id: str) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "led-owner.json").write_text(
            json.dumps({"plugin_id": plugin_id, "since": _now()}) + "\n", encoding="utf-8"
        )
