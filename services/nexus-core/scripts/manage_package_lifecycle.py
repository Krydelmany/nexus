#!/usr/bin/env python3
"""Local package storage, host assurance and explicit review; activation is separate."""

import argparse
import asyncio
from pathlib import Path
import sys

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from package_lifecycle import PackageRepository, PackageLifecycleGate
from metrics import start_writer, stop_writer, telemetry_health
from package_lifecycle.repository import DEFAULT_ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("reconcile")
    commands.add_parser("migrate")
    for name in ("stage", "get", "verify", "retire", "history", "assess", "review", "approve", "authorization"):
        command = commands.add_parser(name)
        command.add_argument("--package-id", required=True)
        command.add_argument("--version", required=True)
        if name == "stage":
            command.add_argument("--source", type=Path, required=True)
        if name == "approve":
            command.add_argument("--reviewer", required=True)
            command.add_argument("--review-sha256", required=True)
    args = parser.parse_args()
    repository = PackageRepository(args.root)
    result = repository.open(migrate=args.command == "migrate")
    gate = PackageLifecycleGate(repository)
    if result.status == "ok":
        if args.command == "stage":
            result = repository.stage(args.source, package_id=args.package_id, package_version=args.version)
        elif args.command == "list":
            result = repository.list()
        elif args.command == "assess":
            result = asyncio.run(_assess(gate, args.package_id, args.version))
        elif args.command == "approve":
            result = gate.approve(args.package_id, args.version, reviewer=args.reviewer, review_sha256=args.review_sha256)
        elif args.command in {"review", "authorization"}:
            result = getattr(gate, args.command)(args.package_id, args.version)
        elif args.command not in {"reconcile", "migrate"}:
            result = getattr(repository, args.command)(args.package_id, args.version)
    print(result.model_dump_json(indent=2))
    return 0 if result.status == "ok" else 1


async def _assess(gate, package_id, version):
    before = telemetry_health()
    writer = start_writer()
    try:
        result = await gate.assess(package_id, version)
    finally:
        await asyncio.sleep(0)
        failed = writer.done() and (writer.cancelled() or writer.exception() is not None)
        flushed = False if failed else await stop_writer(writer)
        if failed:
            await asyncio.gather(writer, return_exceptions=True)
    after = telemetry_health()
    if not flushed or any(after[key] > before[key] for key in
            ("write_failures", "rejected_validation", "dropped_queue_full", "shutdown_timeouts")):
        from package_lifecycle.models import LifecycleResult
        return LifecycleResult(status="error", code="assessment-telemetry-incomplete",
                               message="Host evidence may be stored; telemetry was not fully persisted")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
