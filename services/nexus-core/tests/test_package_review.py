"""Strict online human review, with no approval or truncated material."""

import asyncio
import hashlib
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest

from package_lifecycle import control
from package_lifecycle.models import LifecycleError
from package_lifecycle.review import ReviewRequest, ReviewResponse
from scripts import manage_package_lifecycle as cli
from plugin_contracts.canonical import canonical_sha256
from .test_package_gate import harness, outcomes, source, IDENTITY
from .test_package_control_review import transport


@pytest.mark.parametrize("fields", [
    {"expected_package_revision": True}, {"expected_package_revision": 0},
    {"package_id": "../private"}, {"package_version": "latest"}, {"caller_uid": 0},
])
def test_review_rejects_ambiguous_or_untrusted_request_fields(fields):
    request = {"package_id": IDENTITY[0], "package_version": IDENTITY[1],
               "expected_package_revision": 3, **fields}
    with pytest.raises(LifecycleError):
        control.decode_request(json.dumps({"version": 1, "command": "review",
            "instance_id": str(uuid4()), "request": request}).encode())


def test_review_material_is_complete_and_tampering_is_rejected(harness, source, record_property):
    _, gate, _ = harness
    assert asyncio.run(gate.assess(*IDENTITY)).status == "ok"
    result = gate.review(*IDENTITY, expected_revision=3)
    request = ReviewRequest(package_id=IDENTITY[0], package_version=IDENTITY[1], expected_package_revision=3)
    response = ReviewResponse(instance_id=str(uuid4()), request=request, status="ok", code="review-ready",
        message="Ready", review=result.review, review_sha256=result.review_sha256,
        backend_source=(source / "backend.py").read_text()).model_dump(mode="json")
    raw = control.encode_response(response)
    record_property("review_frame_bytes", len(raw))
    assert control.decode_response(raw[:-1]) == response
    for change in ({"backend_source": "changed"}, {"review_sha256": "a" * 64},
                   {"review": None}, {"version": True}, {"status": "error"}):
        with pytest.raises(LifecycleError):
            control.decode_response(json.dumps({**response, **change}).encode())


def test_oversized_review_is_explicitly_refused(monkeypatch, harness):
    _, gate, _ = harness
    assert asyncio.run(gate.assess(*IDENTITY)).status == "ok"
    review = gate.review(*IDENTITY).review
    source = "#" * control.MAX_FRAME_BYTES
    review = review.model_copy(update={"backend_sha256": hashlib.sha256(source.encode()).hexdigest()})
    monkeypatch.setattr(control.os, "getuid", lambda: 7)
    class Host:
        async def review_package(self, request):
            return SimpleNamespace(status="ok", code="review-ready", message="Ready",
                review=review, review_sha256=canonical_sha256(review).value), source
    service = control.ResidentControl(Host())
    service._server = object()
    request = {"version": 1, "command": "review", "instance_id": service.instance_id,
               "request": {"package_id": IDENTITY[0], "package_version": IDENTITY[1],
                           "expected_package_revision": 3}}
    result = asyncio.run(service._dispatch(request, caller_uid=7))
    assert result["code"] == "review-response-too-large" and "review" not in result


@pytest.mark.parametrize("mismatch", ["instance", "revision", "command"])
def test_client_rejects_review_response_for_another_request(transport, mismatch):
    async def scenario():
        reader, writer = transport()
        value = ReviewRequest(package_id=IDENTITY[0], package_version=IDENTITY[1], expected_package_revision=3)
        request = {"version": 1, "command": "review", "instance_id": str(uuid4()),
                   "request": value.model_dump(mode="json")}
        response = ReviewResponse(instance_id=request["instance_id"], request=value,
            status="error", code="review-stale", message="Stale").model_dump(mode="json")
        if mismatch == "instance":
            response["instance_id"] = str(uuid4())
        elif mismatch == "revision":
            response["request"]["expected_package_revision"] = 4
        else:
            request = {"version": 1, "command": "status"}
        reader.feed_data(control.encode_response(response))
        reader.feed_eof()
        with pytest.raises(LifecycleError, match="does not match"):
            await control.request_control("unused", request)
        assert writer.closed
    asyncio.run(scenario())


def test_cli_review_validates_before_transport_or_repository(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        pytest.fail("Invalid online review touched storage or transport")
    monkeypatch.setattr(cli, "PackageRepository", forbidden)
    monkeypatch.setattr(cli, "request_control", forbidden)
    monkeypatch.setattr(cli.sys, "argv", ["cli", "review", "--online", "--package-id", IDENTITY[0],
                                         "--version", IDENTITY[1]])
    assert cli.main() == 1
    assert json.loads(capsys.readouterr().out)["code"] == "review-request-invalid"
