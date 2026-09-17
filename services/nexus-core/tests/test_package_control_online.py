"""Linux A3 end-to-end tests with real CLI processes and approved fake packages."""

import asyncio
import json
import os
import shutil
import subprocess
import sys
from uuid import uuid4

import pytest

from package_lifecycle import PackageRepository
from package_lifecycle.authorization import DEFAULT_HOST_PROFILE
from package_lifecycle.control import ResidentControl
from .test_package_execution import PACKAGE, V1, V2, approved_store, runtime
from .test_package_command_execution import command
from .test_package_control import CLI, CORE, _read_ready, _stop_process


pytestmark = pytest.mark.skipif(not sys.platform.startswith("linux"),
                                reason="Online lifecycle control requires Linux peer credentials")


@pytest.fixture
def online_store(tmp_path_factory, approved_store):
    # Keep the absolute endpoint below the Unix socket path limit.
    root = tmp_path_factory.mktemp("online") / "store"
    shutil.copytree(approved_store, root)
    repository = PackageRepository(root)
    assert repository.open(migrate=True).status == "ok"
    return repository


def arguments(value):
    args = [value.command, "--online", "--package-id", value.package_id,
            "--expected-deployment-revision", str(value.expected_deployment_revision),
            "--request-id", value.request_id]
    if value.command != "deactivate":
        args += ["--version", value.target_version, "--approval-id", value.target_approval_id,
                 "--artifact-sha256", value.target_artifact_sha256]
    return args


def run_cli(root, *args):
    result = subprocess.run([sys.executable, str(CLI), "--root", str(root), *args], cwd=CORE,
                            capture_output=True, text=True, timeout=15)
    return result.returncode, json.loads(result.stdout), result.stderr


async def run_cli_async(root, *args, short_timeout=False):
    executable = [sys.executable, str(CLI)]
    if short_timeout:
        executable = [sys.executable, "-c",
            "from package_lifecycle import control; control.REQUEST_TIMEOUT_SECONDS = 0.2; "
            "from scripts.manage_package_lifecycle import main; raise SystemExit(main())"]
    process = await asyncio.create_subprocess_exec(*executable, "--root", str(root), *args, cwd=CORE,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    try:
        stdout, stderr = await asyncio.wait_for(process.communicate(), 15)
        return process.returncode, json.loads(stdout), stderr.decode()
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()


def serve(root):
    process = subprocess.Popen([sys.executable, str(CLI), "--root", str(root), "serve", "--fake-providers"],
        cwd=CORE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert _read_ready(process)["state"] == "ready"
    except Exception as exc:
        _stop_process(process)
        _, stderr = process.communicate(timeout=5)
        raise AssertionError(f"Resident did not become ready: {stderr[:4096]}") from exc
    return process


def test_cli_version_commands_survive_retry_conflict_and_resident_restart(online_store):
    repository = online_store
    values = [command(repository, "activate", 0, version=V1),
              command(repository, "activate", 2, version=V2),
              command(repository, "rollback", 4, version=V1),
              command(repository, "deactivate", 6)]
    process = serve(repository.root)
    try:
        receipts = []
        for value in values:
            code, result, stderr = run_cli(repository.root, *arguments(value))
            assert code == 0, (result, stderr)
            assert json.loads(stderr)["request_id"] == value.request_id
            assert result["outcome"] == "completed" and result["receipt"]["caller_uid"] == os.getuid()
            receipts.append(result["receipt"])
            code, repeated, _ = run_cli(repository.root, *arguments(value))
            assert code == 0 and repeated["receipt"] == result["receipt"]
        assert receipts[2]["result"]["deployment"]["active"]["package_version"] == V1
        assert receipts[-1]["result"]["deployment"]["state"] == "disabled"
        conflict = values[0].model_copy(update={"expected_deployment_revision": 10})
        code, rejected, _ = run_cli(repository.root, *arguments(conflict))
        assert code == 1 and rejected["code"] == "command-request-conflict" and rejected["outcome"] == "rejected"
        code, catalog, _ = run_cli(repository.root, "catalog")
        assert code == 0 and catalog["status"] == "ok"
        code, blocked, _ = run_cli(repository.root, "activate", "--package-id", PACKAGE, "--version", V1)
        assert code == 1 and blocked["code"] == "lifecycle-busy"
        assert run_cli(repository.root, "shutdown")[0] == 0
        assert process.wait(timeout=15) == 0
    finally:
        _stop_process(process)
    successor = serve(repository.root)
    try:
        for value, receipt in zip(values, receipts):
            code, queried, _ = run_cli(repository.root, "command-status", "--request-id", value.request_id)
            assert code == 0 and queried["receipt"] == receipt
            code, repeated, _ = run_cli(repository.root, *arguments(value))
            assert code == 0 and repeated["receipt"] == receipt
        missing = run_cli(repository.root, "command-status", "--request-id", str(uuid4()))
        assert missing[0] == 1 and missing[1]["code"] == "command-not-found"
        assert run_cli(repository.root, "shutdown")[0] == 0
        assert successor.wait(timeout=15) == 0
    finally:
        _stop_process(successor)


def test_cli_timeout_leaves_running_command_queryable_without_reexecution(online_store):
    repository = online_store
    value = command(repository, "activate", 0, version=V1)
    host, _, led, _ = runtime(repository)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        service = ResidentControl(host)
        await service.start()
        entered, release = asyncio.Event(), asyncio.Event()
        original = host._safe
        async def blocked(lease, target):
            entered.set()
            await release.wait()
            return await original(lease, target)
        host._safe = blocked
        try:
            sending = asyncio.create_task(run_cli_async(repository.root, *arguments(value), short_timeout=True))
            await asyncio.wait_for(entered.wait(), 10)
            code, uncertain, stderr = await sending
            assert code == 3 and uncertain["code"] == "control-outcome-unknown"
            assert uncertain["request_id"] == value.request_id and json.loads(stderr)["request_id"] == value.request_id
            code, pending, _ = await run_cli_async(repository.root, "command-status", "--request-id", value.request_id)
            assert code == 2 and pending["outcome"] == "pending" and pending["receipt"]["state"] == "running"
            assert len(host._command_tasks) == 1 and led.commands == []
            release.set()
            await asyncio.gather(*host._command_tasks.values())
            code, terminal, _ = await run_cli_async(repository.root, "command-status", "--request-id", value.request_id)
            assert code == 0 and terminal["outcome"] == "completed"
            effects = list(led.commands)
            code, duplicate, _ = await run_cli_async(repository.root, *arguments(value))
            assert code == 0 and duplicate["receipt"] == terminal["receipt"] and led.commands == effects
        finally:
            release.set()
            await service.shutdown()
            await service.close_endpoint()
    asyncio.run(asyncio.wait_for(scenario(), 30))


def test_cli_recovers_interrupted_receipt_after_owner_process_crashes(online_store):
    repository = online_store
    value = command(repository, "activate", 0, version=V1)
    # Crash after the durable activation intent, before a provider effect. This is
    # test-only fault injection in the real serve path, not a runtime CLI option.
    program = """
import os
from package_lifecycle import PackageExecutionHost
from scripts.manage_package_lifecycle import main
async def crash(*args):
    os._exit(91)
PackageExecutionHost._safe = crash
raise SystemExit(main())
"""
    process = subprocess.Popen([sys.executable, "-c", program, "--root", str(repository.root),
        "serve", "--fake-providers"], cwd=CORE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        assert _read_ready(process)["state"] == "ready"
        code, result, _ = run_cli(repository.root, *arguments(value))
        assert code == 3 and result["outcome"] == "uncertain" and result["request_id"] == value.request_id
        assert process.wait(timeout=15) == 91
    finally:
        _stop_process(process)
    successor = serve(repository.root)
    try:
        code, recovered, _ = run_cli(repository.root, "command-status", "--request-id", value.request_id)
        assert code == 3 and recovered["code"] == "command-interrupted"
        assert recovered["receipt"]["state"] == "interrupted"
        code, repeated, _ = run_cli(repository.root, *arguments(value))
        assert code == 3 and repeated["receipt"] == recovered["receipt"]
        assert run_cli(repository.root, "shutdown")[0] == 0
        assert successor.wait(timeout=15) == 0
    finally:
        _stop_process(successor)


def test_cli_shutdown_drains_accepted_work_and_rejects_new_commands(online_store):
    repository = online_store
    value = command(repository, "activate", 0, version=V1)
    host, _, _, _ = runtime(repository)

    async def scenario():
        assert (await host.acquire()).status == "ok"
        service = ResidentControl(host)
        await service.start()
        entered, release = asyncio.Event(), asyncio.Event()
        original = host._safe
        async def blocked(lease, target):
            entered.set()
            await release.wait()
            return await original(lease, target)
        host._safe = blocked
        try:
            sending = asyncio.create_task(run_cli_async(repository.root, *arguments(value)))
            await asyncio.wait_for(entered.wait(), 10)
            code, timeout, _ = await run_cli_async(repository.root, "shutdown", short_timeout=True)
            assert code == 1 and timeout["code"] == "control-outcome-unknown" and service.state == "stopping"
            fresh = value.model_copy(update={"request_id": str(uuid4())})
            code, refused, _ = await run_cli_async(repository.root, *arguments(fresh))
            assert code == 1 and refused["code"] == "execution-host-unavailable"
            assert host.query_command(fresh.request_id, caller_uid=os.getuid()).code == "command-not-found"
            release.set()
            code, completed, _ = await sending
            assert code == 0 and completed["receipt"]["state"] == "completed"
            await service.wait_closed()
        finally:
            release.set()
            await service.shutdown()
            await service.close_endpoint()
    asyncio.run(asyncio.wait_for(scenario(), 30))


def test_missing_owner_does_not_create_storage_or_run_maintenance(tmp_path):
    root = tmp_path / "absent"
    value = command(None, "deactivate", 0)
    code, result, _ = run_cli(root, *arguments(value))
    assert code == 1 and result["outcome"] == "rejected" and not root.exists()


def test_cli_stages_and_assesses_through_resident_owner(online_store, tmp_path):
    source = tmp_path / "candidate"
    source.mkdir()
    (source / "backend.py").write_bytes(
        (CORE / "reference_packages/thermal_guardian_human/thermal_guardian/backend.py").read_bytes())
    (source / "plugin-spec.json").write_bytes((DEFAULT_HOST_PROFILE / "plugin-spec.json").read_bytes())
    version = "0.1.2"
    process = serve(online_store.root)
    try:
        code, staged, stderr = run_cli(online_store.root, "stage", "--online", "--package-id", PACKAGE,
                                      "--version", version, "--source", str(source))
        assert code == 0 and staged["code"] == "package-staged", (staged, stderr)
        assert staged["receipt"]["request"]["source_artifact_sha256"] == json.loads(stderr)["request"]["source_artifact_sha256"]
        code, assessed, stderr = run_cli(online_store.root, "assess", "--online", "--package-id", PACKAGE,
                                        "--version", version, "--expected-package-revision", "1")
        assert code == 0 and assessed["code"] == "package-tested", (assessed, stderr)
        code, reviewed, stderr = run_cli(online_store.root, "review", "--online", "--package-id", PACKAGE,
                                        "--version", version, "--expected-package-revision", "3")
        assert code == 0 and reviewed["code"] == "review-ready", (reviewed, stderr)
        assert reviewed["backend_source"] == (source / "backend.py").read_text()
        from package_lifecycle.control import encode_response
        from package_lifecycle.review import ReviewResponse
        assert ReviewResponse.model_validate_json(json.dumps(reviewed)).review.package_revision == 3
        assert len(encode_response(reviewed)) <= 32768
        code, stale, _ = run_cli(online_store.root, "review", "--online", "--package-id", PACKAGE,
                                "--version", version, "--expected-package-revision", "1")
        assert code == 1 and stale["code"] == "review-stale" and stale["review"] is None
        code, catalog, _ = run_cli(online_store.root, "catalog")
        assert code == 0 and any(item["version"] == version and item["state"] == "tested"
                                 for package in catalog["packages"] for item in package["versions"])
        backend = online_store.root / "artifacts" / reviewed["review"]["artifact_sha256"] / "backend.py"
        backend.chmod(0o600)
        backend.write_bytes(b"tampered after review")
        code, invalid, _ = run_cli(online_store.root, "review", "--online", "--package-id", PACKAGE,
                                  "--version", version, "--expected-package-revision", "3")
        assert code == 1 and invalid.get("review") is None and invalid.get("backend_source") is None
        code, catalog, _ = run_cli(online_store.root, "catalog")
        assert code == 0 and any(item["version"] == version and item["state"] == "quarantined"
                                 for package in catalog["packages"] for item in package["versions"])
        assert run_cli(online_store.root, "shutdown")[0] == 0
        assert process.wait(timeout=15) == 0
    finally:
        _stop_process(process)
