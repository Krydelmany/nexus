"""A3 strict transport and CLI semantics; no external LLM or physical providers."""

import asyncio
from datetime import datetime, timezone
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from package_lifecycle import control
from package_lifecycle.commands import LifecycleCommandReceipt, LifecycleCommandRequest, command_response
from package_lifecycle.models import LifecycleError, LifecycleResult
from plugin_contracts.canonical import canonical_sha256
from scripts import manage_package_lifecycle as cli
from .test_package_control_review import transport


def command(**changes):
    return LifecycleCommandRequest(request_id=str(uuid4()), command="deactivate",
        package_id="thermal-guardian-human", expected_deployment_revision=0, **changes)


def envelope(value, *, instance_id=None):
    return {"version": 1, "command": "execute", "instance_id": instance_id or str(uuid4()),
            "request": value.model_dump(mode="json")}


def response(request, *, state="completed", result=None, caller_uid=0):
    now = datetime.now(timezone.utc).isoformat()
    value = LifecycleCommandRequest.model_validate(request["request"])
    receipt = LifecycleCommandReceipt(caller_uid=caller_uid, request=value,
        request_sha256=canonical_sha256(value).value, operation_id=str(uuid4()), state=state,
        result=(result or LifecycleResult(status="ok", code="deployment-disabled", message="Disabled"))
               if state in {"completed", "interrupted"} else None,
        created_at=now, updated_at=now)
    return {"version": 1, "command": request["command"], "instance_id": request["instance_id"],
            "request_id": value.request_id, **command_response(receipt).model_dump(mode="json")}


@pytest.mark.parametrize("change", [
    {"caller_uid": 0}, {"instance_id": []}, {"request": []}, {"request": {}},
    {"command": "approve"}, {"version": True},
])
def test_command_envelope_rejects_unsupported_authority_and_malformed_fields(change):
    with pytest.raises(LifecycleError):
        control.decode_request(json.dumps({**envelope(command()), **change}).encode())


def test_commands_and_query_are_strict_and_results_fit_the_bounded_frame():
    request = envelope(command())
    assert control.decode_request(json.dumps(request).encode()) == request
    query = {"version": 1, "command": "command-status", "instance_id": request["instance_id"],
             "request_id": request["request"]["request_id"]}
    assert control.decode_request(json.dumps(query).encode()) == query
    result = response(request, result=LifecycleResult(status="error", code="check-failed", message="Failed",
        verification_codes=tuple("test-code" for _ in range(500))))
    raw = control.encode_response(result)
    assert 4096 < len(raw) <= control.MAX_FRAME_BYTES
    assert control.decode_response(raw[:-1]) == result
    with pytest.raises(LifecycleError):
        control.decode_request(json.dumps({**query, "request_id": []}).encode())


@pytest.mark.parametrize("field,value", [
    ("status", "error"), ("receipt", None), ("request_id", str(uuid4())),
    ("command", []), ("instance_id", {}), ("code", "arbitrary-success"),
])
def test_command_response_rejects_inconsistent_receipts(field, value):
    payload = {**response(envelope(command())), field: value}
    with pytest.raises(LifecycleError):
        control.decode_response(json.dumps(payload).encode())


@pytest.mark.parametrize("mismatch", ["instance", "request", "uid", "payload", "status-only"])
def test_client_checks_receipt_identity_even_on_command_errors(transport, mismatch):
    async def scenario():
        request = envelope(command())
        reader, writer = transport()
        reply = response(request, result=LifecycleResult(status="error", code="check-failed", message="Failed"))
        if mismatch == "instance":
            reply["instance_id"] = str(uuid4())
        elif mismatch == "request":
            reply = response(envelope(command(), instance_id=request["instance_id"]))
        elif mismatch == "uid":
            reply = response(request, caller_uid=12)
        elif mismatch == "payload":
            different = {**request, "request": {**request["request"], "expected_deployment_revision": 2}}
            reply = response(different)
        else:
            reply = {"version": 1, "status": "ok", "code": "runtime-stopped", "message": "Stopped",
                     "instance_id": request["instance_id"], "state": "stopped"}
        reader.feed_data(control.encode_response(reply))
        reader.feed_eof()
        with pytest.raises(LifecycleError) as caught:
            await control.request_control("unused", request)
        assert caught.value.code == "control-response-invalid" and writer.closed
    asyncio.run(scenario())


def test_cli_routes_online_before_repository_creation_and_announces_id(monkeypatch, capsys):
    calls = []
    def forbidden(*args, **kwargs):
        pytest.fail("Online command attempted to open local storage")

    async def request(root, payload):
        calls.append(payload)
        if payload["command"] == "status":
            announcement = json.loads(capsys.readouterr().err)
            assert announcement["request_id"] == announcement["request"]["request_id"]
            return {"status": "ok", "instance_id": str(uuid4())}
        return response(payload)

    monkeypatch.setattr(cli, "PackageRepository", forbidden)
    monkeypatch.setattr(cli, "request_control", request)
    monkeypatch.setattr(cli.sys, "argv", ["cli", "deactivate", "--online", "--package-id", "thermal-guardian-human",
                                         "--expected-deployment-revision", "0"])
    assert cli.main() == 0
    result = json.loads(capsys.readouterr().out)
    assert result["outcome"] == "completed" and len(calls) == 2
    assert result["request_id"] == calls[1]["request"]["request_id"]


@pytest.mark.parametrize("failure", ["control-outcome-unknown", "control-response-invalid", "control-unavailable"])
def test_cli_transport_failure_never_retries_or_falls_back(monkeypatch, capsys, failure):
    calls = []
    async def request(root, payload):
        calls.append(payload)
        if payload["command"] == "status":
            return {"status": "ok", "instance_id": str(uuid4())}
        raise LifecycleError(failure, "Transport failure")

    monkeypatch.setattr(cli, "request_control", request)
    request_id = str(uuid4())
    args = SimpleNamespace(root="unused", command="deactivate", request_id=request_id,
                           package_id="thermal-guardian-human", expected_deployment_revision=0)
    assert asyncio.run(cli._online_command(args)) == (1 if failure == "control-unavailable" else 3)
    result = json.loads(capsys.readouterr().out)
    assert len(calls) == 2 and result["request_id"] == request_id
    assert result["outcome"] == ("rejected" if failure == "control-unavailable" else "uncertain")


@pytest.mark.parametrize("state,exit_code", [("accepted", 2), ("running", 2), ("completed", 0), ("interrupted", 3)])
def test_cli_distinguishes_pending_terminal_and_uncertain_results(state, exit_code):
    result = LifecycleResult(status="error", code="command-interrupted", message="Interrupted") if state == "interrupted" else None
    reply = response(envelope(command()), state=state, result=result)
    assert cli._command_outcome(reply)[1] == exit_code


def test_offline_mode_cannot_silently_ignore_request_identity(monkeypatch):
    monkeypatch.setattr(cli.sys, "argv", ["cli", "deactivate", "--package-id", "thermal-guardian-human",
                                         "--request-id", str(uuid4())])
    with pytest.raises(SystemExit) as caught:
        cli.main()
    assert caught.value.code == 2


def test_dispatch_uses_authenticated_uid_and_refuses_stale_instances(monkeypatch):
    monkeypatch.setattr(control.os, "getuid", lambda: 7, raising=False)
    class Host:
        calls = []
        async def execute_command(self, value, *, caller_uid):
            self.calls.append((value, caller_uid))
            from package_lifecycle.commands import LifecycleCommandResult
            return LifecycleCommandResult(status="error", code="command-capacity-exhausted", message="Full")

    async def scenario():
        host = Host()
        service = control.ResidentControl(host)
        service._server = object()
        value = command()
        stale = await service._dispatch(envelope(value), caller_uid=7)
        assert stale["code"] == "control-instance-stale" and not host.calls
        request = envelope(value, instance_id=service.instance_id)
        assert (await service._dispatch(request, caller_uid=8))["code"] == "control-peer-rejected"
        result = await service._dispatch(request, caller_uid=7)
        assert result["code"] == "command-capacity-exhausted" and host.calls == [(value, 7)]
        assert control.decode_response(control.encode_response(result)[:-1]) == result
    asyncio.run(scenario())


def test_invalid_online_preconditions_never_reach_transport(monkeypatch, capsys):
    async def forbidden(*args, **kwargs):
        pytest.fail("Invalid command reached the transport")
    monkeypatch.setattr(cli, "request_control", forbidden)
    args = SimpleNamespace(root="unused", command="activate", request_id=None, package_id="thermal-guardian-human",
                           version="0.1.0", expected_deployment_revision=0, approval_id=None, artifact_sha256=None)
    assert asyncio.run(cli._online_command(args)) == 1
    captured = capsys.readouterr()
    assert not captured.err and json.loads(captured.out)["code"] == "command-request-invalid"


def test_storage_errors_keep_a_small_structured_command_response(monkeypatch):
    monkeypatch.setattr(control.os, "getuid", lambda: 0, raising=False)
    class Host:
        async def execute_command(self, value, *, caller_uid):
            return LifecycleResult(status="error", code="storage-error", message="Unavailable")
    async def scenario():
        service = control.ResidentControl(Host())
        service._server = object()
        reply = await service._dispatch(envelope(command(), instance_id=service.instance_id), caller_uid=0)
        assert reply["receipt"] is None and reply["code"] == "storage-error"
        assert control.decode_response(control.encode_response(reply)[:-1]) == reply
    asyncio.run(scenario())


@pytest.mark.parametrize("action", ["deactivate", "command-status"])
def test_empty_request_id_is_rejected_not_replaced_by_a_new_identity(monkeypatch, capsys, action):
    async def forbidden(*args, **kwargs):
        pytest.fail("An empty request identity must never reach the transport")
    monkeypatch.setattr(cli, "request_control", forbidden)
    args = SimpleNamespace(root="unused", command=action, request_id="", package_id="thermal-guardian-human",
                           expected_deployment_revision=0)
    assert asyncio.run(cli._online_command(args)) == 1
    result = json.loads(capsys.readouterr().out)
    assert result["request_id"] == "" and result["code"] == "command-request-invalid"


@pytest.mark.parametrize("code", ["storage-error", "repository-unavailable", "database-error"])
@pytest.mark.parametrize("enveloped", [False, True])
def test_missing_receipt_after_storage_failure_is_not_a_claim_of_no_effects(code, enveloped):
    reply = {"status": "error", "code": code}
    if enveloped:
        reply.update(command="execute", receipt=None)
    assert cli._command_outcome(reply, submitted=True) == ("uncertain", 3)
