"""Code a person pastes goes through the same gate as the LLM's.

Same source policy, same conformance suite, same stop at ``awaiting-human-review``
and the same approval by hash. Only the author differs: the provenance says
``author: "human"``, and there are no repairs (the person fixes the code and
pastes it again).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from package_runtime.source_policy import validate_package_source

from .conformance import CONTRACTS_ROOT, load_suite, run_conformance
from .spec import parse_action_spec
from .synthesis import Progress, _now, _write_provenance, sha256


# Far above the 300 lines the source policy accepts; only stops a huge body.
MAX_PASTED_BYTES = 64_000


async def check_pasted(plugin_id: str, code: str, run_dir: Path,
                       progress: Progress | None = None, contract: Path | None = None) -> dict[str, Any]:
    """Check pasted code into ``run_dir``; return the provenance record."""
    contract = contract or CONTRACTS_ROOT / plugin_id
    parsed = parse_action_spec((contract / "plugin-spec.json").read_bytes())
    if parsed.status != "ok":
        raise ValueError(f"contract spec of {plugin_id} is invalid")
    suite = load_suite(plugin_id, contract)
    backend = run_dir / "attempt-0" / "plugin" / "backend.py"
    backend.parent.mkdir(parents=True)
    backend.write_bytes(code.encode("utf-8"))
    source = backend.read_bytes()
    record: dict[str, Any] = {
        "index": 0,
        "kind": "pasted",
        "created_at": _now(),
        "backend_sha256": sha256(source),
    }
    provenance: dict[str, Any] = {
        "run_id": run_dir.name,
        "plugin_id": plugin_id,
        "author": "human",
        "spec_sha256": parsed.spec_sha256.value,
        "suite_version": suite["suite_version"],
        "provider": None,
        "created_at": _now(),
        "attempts": [record],
        "status": "checking",
        "candidate": None,
        "review": None,
    }

    async def report(stage: str) -> None:
        provenance["status"] = stage
        _write_provenance(run_dir, provenance)
        if progress is not None:
            await progress(provenance)

    await report("checking")
    status = "rejected-checks-failed"
    validation = validate_package_source(source)
    record["source_policy"] = "passed" if validation.safe else "failed"
    if not validation.safe:
        record["diagnostic"] = {"source_policy_violations": list(validation.violations)}
    else:
        await report("testing")
        result = await run_conformance(parsed.spec, source, suite)
        record["conformance"] = result
        if result["status"] == "passed":
            status = "awaiting-human-review"
            provenance["candidate"] = {
                "attempt": 0,
                "backend": "attempt-0/plugin/backend.py",
                "backend_sha256": record["backend_sha256"],
            }
        else:
            record["diagnostic"] = {"conformance": {"summary": result["summary"], "failures": result["failures"]}}
    await report(status)
    return provenance
