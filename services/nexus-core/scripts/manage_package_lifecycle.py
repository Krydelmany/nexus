#!/usr/bin/env python3
"""Local storage, explicit approval and C4 execution with host-owned fakes only."""

import argparse
import asyncio
import json
from pathlib import Path
import signal
import sys
import time
from uuid import UUID, uuid4

from pydantic import ValidationError

CORE_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE_ROOT))

from package_lifecycle import (LifecycleAdminRequest, PackageRepository, PackageLifecycleGate,
                               PackageExecutionHost, inspect_artifact_files)
from package_lifecycle import export_lifecycle_journal
from package_lifecycle.control import ResidentControl, request_control, control_socket_path, _require_peer_credentials
from package_lifecycle.execution import _settle
from package_lifecycle.models import LifecycleError
from capability_broker import FakeDht22Adapter, FakeLedAdapter, ProviderRegistry
from metrics import start_writer, stop_writer, telemetry_health
from package_lifecycle.repository import DEFAULT_ROOT
from package_lifecycle.catalog import read_catalog
from package_lifecycle.commands import LifecycleCommandRequest
from package_lifecycle.review import ReviewRequest
from package_lifecycle.filesystem import capture


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list")
    commands.add_parser("catalog")
    serve_command = commands.add_parser("serve")
    serve_command.add_argument("--fake-providers", action="store_true",
                               help="Run only with explicit host-owned fake providers")
    commands.add_parser("runtime-status")
    commands.add_parser("shutdown")
    query = commands.add_parser("command-status")
    query.add_argument("--request-id", required=True)
    commands.add_parser("reconcile")
    commands.add_parser("migrate")
    export_command = commands.add_parser("export")
    export_command.add_argument("--destination", type=Path, required=True)
    export_command.add_argument("--batch-size", type=int, default=100)
    for name in ("activate", "deactivate", "rollback", "run-fake"):
        command = commands.add_parser(name)
        command.add_argument("--package-id", required=True)
        if name == "activate":
            command.add_argument("--version", required=True)
        if name == "run-fake":
            command.add_argument("--temperature", type=float, default=25.0)
        else:
            command.add_argument("--online", action="store_true",
                                 help="Submit to the resident owner; never fall back to maintenance mode")
            command.add_argument("--request-id", help="Reuse only with the exact same command and preconditions")
            command.add_argument("--expected-deployment-revision", type=int)
            if name == "rollback":
                command.add_argument("--version", help="Exact previous version reviewed by the operator")
            if name in {"activate", "rollback"}:
                command.add_argument("--approval-id")
                command.add_argument("--artifact-sha256")
    for name in ("stage", "get", "verify", "retire", "history", "assess", "review", "approve", "authorization"):
        command = commands.add_parser(name)
        command.add_argument("--package-id", required=True)
        command.add_argument("--version", required=True)
        if name == "stage":
            command.add_argument("--source", type=Path, required=True)
        if name in {"stage", "assess", "approve", "retire"}:
            command.add_argument("--online", action="store_true")
            command.add_argument("--request-id")
        if name in {"assess", "approve", "retire"}:
            command.add_argument("--expected-package-revision", type=int)
        if name == "review":
            command.add_argument("--online", action="store_true")
            command.add_argument("--expected-package-revision", type=int)
        if name == "stage":
            command.add_argument("--expected-artifact-sha256")
        if name == "approve":
            command.add_argument("--reviewer", required=True)
            command.add_argument("--review-sha256", required=True)
    args = parser.parse_args()
    if args.command == "review":
        if args.online:
            return asyncio.run(_online_review(args))
        if args.expected_package_revision is not None:
            parser.error("Review preconditions require --online")
    if args.command in {"activate", "deactivate", "rollback"}:
        online_fields = (args.request_id, args.expected_deployment_revision,
                         getattr(args, "approval_id", None), getattr(args, "artifact_sha256", None))
        if not args.online and (any(value is not None for value in online_fields)
                                or (args.command == "rollback" and args.version is not None)):
            parser.error("Request IDs and preconditions require --online; maintenance mode cannot honor them")
        if args.online:
            return asyncio.run(_online_command(args))
    if args.command == "command-status":
        return asyncio.run(_online_command(args))
    if args.command in {"stage", "assess", "approve", "retire"}:
        online_fields = (args.request_id, getattr(args, "expected_package_revision", None),
                         getattr(args, "expected_artifact_sha256", None))
        if not args.online and any(value is not None for value in online_fields):
            parser.error("Request IDs and preconditions require --online")
        if args.online:
            return asyncio.run(_online_command(args))
    repository = PackageRepository(args.root)
    if args.command == "serve":
        return asyncio.run(_serve(repository, args))
    if args.command in {"runtime-status", "shutdown"}:
        return asyncio.run(_control(args))
    if args.command == "catalog":
        result = read_catalog(repository)
        print(result.model_dump_json(indent=2))
        return 0 if result.status == "ok" else 1
    result = repository.open(migrate=args.command == "migrate")
    gate = PackageLifecycleGate(repository)
    if result.status == "ok":
        if args.command == "stage":
            result = repository.stage(args.source, package_id=args.package_id, package_version=args.version)
        elif args.command == "list":
            result = repository.list()
        elif args.command == "assess":
            result = asyncio.run(_assess(gate, args.package_id, args.version))
        elif args.command in {"activate", "deactivate", "rollback", "run-fake"}:
            result = asyncio.run(_execute(repository, args))
        elif args.command == "approve":
            result = gate.approve(args.package_id, args.version, reviewer=args.reviewer, review_sha256=args.review_sha256)
        elif args.command == "export":
            result = export_lifecycle_journal(repository, args.destination, batch_size=args.batch_size)
        elif args.command in {"review", "authorization"}:
            result = getattr(gate, args.command)(args.package_id, args.version)
        elif args.command not in {"reconcile", "migrate"}:
            result = getattr(repository, args.command)(args.package_id, args.version)
    print(result.model_dump_json(indent=2))
    return 0 if result.status == "ok" else 1


async def _serve(repository, args):
    if not args.fake_providers:
        result = {"status": "error", "code": "fake-providers-required",
                  "message": "Resident control currently requires explicit fake providers"}
        print(json.dumps(result, sort_keys=True))
        return 1
    try:
        _require_peer_credentials()
        control_socket_path(repository.root)
    except LifecycleError as exc:
        print(json.dumps({"status": "error", "code": exc.code, "message": exc.message}))
        return 1
    registry = ProviderRegistry()
    registry.register(FakeDht22Adapter(()))
    registry.register(FakeLedAdapter())
    host = PackageExecutionHost(repository, registry)
    return await _serve_host(host)


async def _serve_host(host):
    """Install stop handling before recovery; unwind every post-acquire exit."""
    control = ResidentControl(host)
    loop = asyncio.get_running_loop()
    stop_requested = asyncio.Event()
    installed = []
    signal_task = None
    acquired = False
    writer = None
    before = telemetry_health()

    def report_error(result):
        try:
            print(json.dumps({"status": "error", "code": result.code, "message": result.message}),
                  file=sys.stderr, flush=True)
        except OSError:
            # Lost diagnostic output must not interrupt ownership cleanup.
            pass

    async def handle_signals():
        while True:
            await stop_requested.wait()
            stop_requested.clear()
            closed = await control.shutdown()
            if closed.status != "ok":
                report_error(closed)

    async def acquire_until_stopped():
        nonlocal acquired
        acquisition = asyncio.create_task(host.acquire())
        stop_waiter = asyncio.create_task(stop_requested.wait())

        async def cancel_acquisition():
            acquisition.cancel()
            try:
                return await acquisition
            except asyncio.CancelledError:
                return None

        try:
            done, _ = await asyncio.wait((acquisition, stop_waiter),
                                         return_when=asyncio.FIRST_COMPLETED)
            if stop_waiter in done and not acquisition.done():
                return await _settle(cancel_acquisition())
            return await acquisition
        except asyncio.CancelledError:
            result = await _settle(cancel_acquisition())
            acquired = result is not None and result.status == "ok"
            raise
        finally:
            stop_waiter.cancel()
            await asyncio.gather(stop_waiter, return_exceptions=True)

    try:
        for signum in (signal.SIGINT, signal.SIGTERM):
            loop.add_signal_handler(signum, stop_requested.set)
            installed.append(signum)
        writer = start_writer()
        result = await acquire_until_stopped()
        if result is None:
            return 0
        if result.status != "ok":
            print(result.model_dump_json(), flush=True)
            return 1
        acquired = True
        if stop_requested.is_set():
            return 0
        await control.start()
        print(json.dumps(control.status(), sort_keys=True), flush=True)
        signal_task = asyncio.create_task(handle_signals())
        await control.wait_closed()
        return 0
    except LifecycleError as exc:
        report_error(exc)
        return 1
    except Exception:
        report_error(LifecycleError("control-start-failed", "Resident control process could not start or serve"))
        return 1
    finally:
        async def cleanup():
            try:
                if signal_task is not None:
                    signal_task.cancel()
                    await asyncio.gather(signal_task, return_exceptions=True)
                if acquired:
                    # Cancellation and a broken stdout use the same safe close as IPC.
                    while True:
                        closed = await control.shutdown()
                        if closed.status == "ok":
                            break
                        report_error(closed)
                        await stop_requested.wait()
                        stop_requested.clear()
                    await control.close_endpoint()
                if writer is not None:
                    failed = writer.done() and (writer.cancelled() or writer.exception() is not None)
                    flushed = await stop_writer(writer)
                    after = telemetry_health()
                    if failed or not flushed or any(after[key] > before[key] for key in
                            ("write_failures", "rejected_validation", "dropped_queue_full", "shutdown_timeouts")):
                        report_error(LifecycleError("execution-telemetry-incomplete",
                            "Runtime cleanup finished; telemetry persistence is incomplete"))
            finally:
                for signum in installed:
                    loop.remove_signal_handler(signum)
        await _settle(cleanup())


async def _online_review(args):
    try:
        value = ReviewRequest(package_id=args.package_id, package_version=args.version,
                              expected_package_revision=args.expected_package_revision)
        status = await request_control(args.root, {"version": 1, "command": "status"})
        result = status if status["status"] != "ok" else await request_control(args.root, {
            "version": 1, "command": "review", "instance_id": status["instance_id"],
            "request": value.model_dump(mode="json")})
    except ValidationError:
        result = {"status": "error", "code": "review-request-invalid",
                  "message": "Review requires an exact package, version and positive revision"}
    except LifecycleError as exc:
        result = {"status": "error", "code": exc.code, "message": exc.message}
    print(json.dumps(result, sort_keys=True))
    return 0 if result["status"] == "ok" else 1


async def _control(args):
    try:
        status = await request_control(args.root, {"version": 1, "command": "status"})
        result = status if args.command == "runtime-status" or status["status"] != "ok" else await request_control(args.root, {
            "version": 1, "command": "shutdown", "instance_id": status.get("instance_id"),
        })
    except LifecycleError as exc:
        result = {"status": "error", "code": exc.code, "message": exc.message}
    print(json.dumps(result, sort_keys=True))
    return 0 if result.get("status") == "ok" else 1


def _command_outcome(result, *, submitted=False):
    receipt = result.get("receipt")
    if result.get("code") == "command-request-conflict":
        return "rejected", 1
    if receipt is not None:
        if receipt["state"] == "interrupted":
            return "uncertain", 3
        if receipt["state"] in {"accepted", "running"}:
            return "pending", 2
        return "completed", 0 if result["status"] == "ok" else 1
    if (submitted or result.get("command") in {"execute", "command-status"}) and result.get("code") not in {
            "command-request-invalid", "command-query-invalid", "command-not-found",
            "command-capacity-exhausted", "command-request-too-large", "execution-host-unavailable",
            "control-instance-stale", "control-peer-rejected", "control-request-invalid",
            "control-version-unsupported", "control-frame-too-large"}:
        # A storage/read failure is not evidence that an accepted action had no
        # effects. Only explicit pre-admission failures are safe rejections.
        return "uncertain", 3
    return "rejected", 1


async def _online_command(args):
    """Send exact human-reviewed preconditions without ever opening storage."""
    request_id = str(uuid4()) if args.request_id is None else args.request_id
    command = None
    try:
        if str(UUID(request_id)) != request_id:
            raise ValueError("Request identity must be canonical")
        if args.command == "stage":
            source = args.source.resolve(strict=True)
            inspected = inspect_artifact_files(package_id=args.package_id, package_version=args.version,
                files=capture(source))
            if inspected.status != "ok":
                raise LifecycleError(inspected.issues[0].code, inspected.message)
            digest = args.expected_artifact_sha256 or inspected.manifest.artifact_sha256
            command = LifecycleAdminRequest(request_id=request_id, command="stage",
                package_id=args.package_id, target_version=args.version, expected_package_revision=0,
                source_path=str(source), source_artifact_sha256=digest)
        elif args.command in {"assess", "approve", "retire"}:
            approval = {"reviewer": args.reviewer, "review_sha256": args.review_sha256} if args.command == "approve" else {}
            command = LifecycleAdminRequest(request_id=request_id, command=args.command,
                package_id=args.package_id, target_version=args.version,
                expected_package_revision=args.expected_package_revision, **approval)
        elif args.command != "command-status":
            target = {} if args.command == "deactivate" else {
                "target_version": args.version, "target_approval_id": args.approval_id,
                "target_artifact_sha256": args.artifact_sha256,
            }
            command = LifecycleCommandRequest(request_id=request_id, command=args.command,
                package_id=args.package_id, expected_deployment_revision=args.expected_deployment_revision,
                **target)
    except (OSError, ValueError, ValidationError, LifecycleError) as exc:
        print(json.dumps({"status": "error", "code": "command-request-invalid", "outcome": "rejected",
            "request_id": request_id,
            "message": "Online request is incomplete or its source package is unavailable",
            "detail_code": exc.code if isinstance(exc, LifecycleError) else "invalid-input"}))
        return 1

    # Flush the identity (and exact reusable payload) before any network exchange.
    print(json.dumps({"request_id": request_id,
        **({"request": command.model_dump(mode="json")} if command is not None else {})}, sort_keys=True),
        file=sys.stderr, flush=True)
    sent = False
    try:
        status = await request_control(args.root, {"version": 1, "command": "status"})
        if status["status"] != "ok":
            result = status
        else:
            request = {"version": 1, "command": "execute" if command is not None else "command-status",
                       "instance_id": status["instance_id"]}
            request.update({"request": command.model_dump(mode="json")} if command is not None
                           else {"request_id": request_id})
            sent = True
            result = await request_control(args.root, request)
        outcome, exit_code = _command_outcome(result, submitted=sent)
    except LifecycleError as exc:
        uncertain = sent and exc.code in {"control-outcome-unknown", "control-response-invalid"}
        outcome, exit_code = ("uncertain", 3) if uncertain else ("rejected", 1)
        result = {"status": "error", "code": exc.code, "message": exc.message}
    result = {**result, "request_id": request_id, "outcome": outcome}
    if outcome in {"pending", "uncertain"}:
        result["next_step"] = f"Query command-status --request-id {request_id} on the same root; do not create a new request ID"
    print(json.dumps(result, sort_keys=True))
    return exit_code


async def _assess(gate, package_id, version):
    return await _with_metrics(gate.assess(package_id, version), "assessment")


async def _execute(repository, args):
    registry = ProviderRegistry()
    readings = [{"temperature": {"value": args.temperature, "unit": "Cel"},
        "humidity": {"value": 50.0, "unit": "%RH"},
        "observed_at_monotonic_ms": int(time.monotonic() * 1_000), "sequence": 1}] if args.command == "run-fake" else ()
    registry.register(FakeDht22Adapter(readings))
    registry.register(FakeLedAdapter())
    host = PackageExecutionHost(repository, registry)

    async def operate():
        opened = await host.open()
        if opened.status != "ok":
            return opened
        if args.command == "activate":
            return await host.activate(args.package_id, args.version)
        if args.command == "run-fake":
            return await host.run_cycle(args.package_id)
        return await getattr(host, args.command)(args.package_id)

    return await _with_metrics(operate(), "execution")


async def _with_metrics(operation, phase):
    before = telemetry_health()
    writer = start_writer()
    try:
        result = await operation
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
        return LifecycleResult(status="error", code=f"{phase}-telemetry-incomplete",
                               message="Host decisions may be stored; telemetry was not fully persisted")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
