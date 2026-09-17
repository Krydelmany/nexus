"""C3 local host workflow: assess captured bytes, review, then grant explicitly.

There is no evidence-upload API and no candidate-selected condition or suite.
Long subprocess work happens outside SQLite transactions; completion uses revision CAS.
"""

import asyncio
from pathlib import Path
import re
import tempfile
from uuid import uuid4

from assurance import AssuranceRunner
from assurance.models import AssuranceRunOutcomeV01
from capability_broker.grants import create_active_grant
from plugin_contracts.canonical import canonical_sha256

from .artifacts import inspect_artifact_files
from .authorization import HostAssessment, HostApproval, evidence_codes, load_profile, make_review, now, parse_snapshot_spec
from .filesystem import capture
from .models import LifecycleError
from .repository import _ok, _error


class PackageLifecycleGate:
    def __init__(self, repository):
        self.repository = repository

    def _snapshot(self, connection, record):
        repository = self.repository
        verified = repository._verify(connection, record)
        if verified.status != "ok":
            return verified, None
        try:
            snapshot = capture(repository.root / "artifacts" / record.manifest.artifact_sha256)
            inspected = inspect_artifact_files(package_id=record.manifest.package_id,
                package_version=record.manifest.package_version, files=snapshot)
            valid = inspected.status == "ok" and inspected.manifest == record.manifest
        except LifecycleError:
            valid = False
        if not valid:
            record = repository._transition(connection, record, "quarantined", "artifact-integrity-failed")
            return _error("artifact-integrity-failed", "Artifact changed during verification", record=record), None
        return verified, snapshot

    def _profile(self, snapshot):
        try:
            spec = parse_snapshot_spec(snapshot)
            return spec, load_profile(self.repository.host_profile_root, spec)
        except ValueError as exc:
            raise LifecycleError("host-profile-invalid", "Host suite or binding is invalid", unavailable=True) from exc

    async def assess(self, package_id, package_version, *, expected_revision=None,
                     _operation_id=None, _lease=None, _transact=None, _observe_runner=None):
        repository = self.repository
        prepared = {}
        operation_id = _operation_id or str(uuid4())

        def prepare(connection):
            record = repository._find(connection, package_id, package_version)
            if expected_revision is not None and record.revision != expected_revision:
                return _error("assessment-stale", "Package revision changed before assessment", record=record)
            verified, snapshot = self._snapshot(connection, record)
            if verified.status != "ok":
                return verified
            if record.state not in {"draft", "tested"}:
                return _error("assessment-state-invalid", "Only draft or tested versions can be assessed", record=record)
            spec, profile = self._profile(snapshot)
            # Starting a new test immediately invalidates any outstanding review.
            # A crash now leaves an audited draft, never reusable old evidence.
            record = repository._revise(connection, record, "draft", "assurance-started")
            prepared.update(record=record, snapshot=snapshot, spec=spec, profile=profile)
            return _ok("assessment-prepared", "Verified snapshot prepared; no authority granted", record=record)

        async def transact(action, phase):
            if _transact is not None:
                return await _transact(action, phase)
            return repository._run(action, transaction="assessment" if phase == "complete" else None,
                                   _operation_id=operation_id, _lease=_lease)

        result = await transact(prepare, "prepare")
        if result.status != "ok":
            return result
        original = prepared["record"]
        outcome = None
        failure = "assurance-harness-error"
        try:
            with tempfile.TemporaryDirectory(prefix="nexus-assessment-") as directory:
                backend = Path(directory) / "backend.py"
                backend.write_bytes(prepared["snapshot"]["backend.py"])
                runner = AssuranceRunner(prepared["spec"], prepared["profile"].binding, backend,
                    prepared["profile"].suite, condition="B2", package_id=package_id, package_version=package_version)
                if _observe_runner is not None:
                    _observe_runner(runner)
                produced = await runner.run()
                if not getattr(runner, "child_stopped", True):
                    raise RuntimeError("Assessment child termination is unconfirmed")
                # Revalidate even an in-memory outcome before persisting host authority.
                outcome = AssuranceRunOutcomeV01.model_validate_json(produced.model_dump_json())
        except asyncio.CancelledError:
            failure = "assurance-cancelled"
        except Exception:
            # The host journal receives a bounded reason, never a candidate exception/path.
            pass

        def complete(connection):
            record = repository._find(connection, package_id, package_version)
            if record.revision != original.revision or record.manifest != original.manifest:
                return _error("assessment-stale", "Package changed while assessment was running", record=record)
            verified, snapshot = self._snapshot(connection, record)
            if verified.status != "ok":
                return verified
            _, profile = self._profile(snapshot)
            if profile != prepared["profile"]:
                record = repository._revise(connection, record, "draft", "host-profile-changed",
                                            assessment_id=record.assessment_id)
                return _error("assessment-stale", "Host profile changed while assessment was running", record=record)
            if outcome is None:
                record = repository._revise(connection, record, "draft", failure, assessment_id=record.assessment_id)
                return _error(failure, "Host assessment did not complete; no authority granted", record=record)
            assessment = HostAssessment(assessment_id=str(uuid4()), package_id=package_id,
                package_version=package_version, artifact_sha256=record.manifest.artifact_sha256,
                created_at=now(), profile=profile, manifest=outcome.manifest,
                manifest_sha256=outcome.manifest_sha256, verification_codes=())
            codes = evidence_codes(assessment, record.manifest, snapshot)
            assessment = assessment.model_copy(update={"verification_codes": codes})
            repository._save_host(connection, "assessments", assessment)
            record = repository._revise(connection, record, "draft" if codes else "tested",
                "assurance-failed" if codes else "assurance-passed", assessment_id=assessment.assessment_id)
            if codes:
                return _error("assurance-failed", "Host evidence is not approval eligible", record=record,
                              verification_codes=codes)
            return _ok("package-tested", "Evidence stored; explicit review is required", record=record)

        return await transact(complete, "complete")

    def review(self, package_id, package_version, *, expected_revision=None, _lease=None):
        repository = self.repository

        def action(connection):
            record = repository._find(connection, package_id, package_version)
            if expected_revision is not None and record.revision != expected_revision:
                return _error("review-stale", "Package revision changed before review")
            verified, snapshot = self._snapshot(connection, record)
            if verified.status != "ok":
                return verified
            if record.state != "tested":
                return _error("review-state-invalid", "Review requires a tested package", record=record)
            assessment = repository._host_record(connection, "assessments", record.assessment_id)
            review = make_review(record, assessment, snapshot)
            return _ok("review-ready", "Review exact code, capabilities, binding and evidence before approval",
                       record=record, review=review, review_sha256=canonical_sha256(review).value)

        return repository._run(action, _lease=_lease)

    def approve(self, package_id, package_version, *, reviewer, review_sha256):
        if (not isinstance(reviewer, str) or not re.fullmatch(r"[a-z0-9][a-z0-9._-]{0,127}", reviewer)
                or not isinstance(review_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", review_sha256)):
            return _error("review-input-invalid", "Reviewer identifier and exact review digest are required")
        return self.repository._run(lambda connection: self._approve(connection,
            package_id, package_version, reviewer=reviewer, review_sha256=review_sha256),
            transaction="approval")

    def _approve(self, connection, package_id, package_version, *, reviewer, review_sha256,
                 expected_revision=None):
        """Approve inside a caller-owned transaction; inputs are validated by the entrypoint."""
        repository = self.repository
        record = repository._find(connection, package_id, package_version)
        if expected_revision is not None and record.revision != expected_revision:
            return _error("package-precondition-failed", "Package revision changed before approval", record=record)
        verified, snapshot = self._snapshot(connection, record)
        if verified.status != "ok":
            return verified
        if record.state == "approved":
            existing = repository._host_record(connection, "approvals", record.approval_id)
            if (existing.review_sha256, existing.reviewer) != (review_sha256, reviewer):
                return _error("review-stale", "Approval already refers to a different review or reviewer", record=record)
            return _ok("already-approved", "Exact review already approved; activation is separate",
                       record=record, approval=existing)
        if record.state != "tested":
            return _error("approval-state-invalid", "Only tested packages can be approved", record=record)
        assessment = repository._host_record(connection, "assessments", record.assessment_id)
        review = make_review(record, assessment, snapshot)
        if canonical_sha256(review).value != review_sha256:
            return _error("review-stale", "Review changed; inspect the current review before approving", record=record)
        grant = create_active_grant(package_id=package_id, package_version=package_version,
            package_sha256=record.manifest.backend_sha256, plugin_spec=review.plugin_spec,
            provider_binding=review.profile.binding)
        approval = HostApproval(approval_id=str(uuid4()), reviewer=reviewer, approved_at=now(),
                                review_sha256=review_sha256, review=review, grant=grant)
        repository._save_host(connection, "approvals", approval)
        record = repository._revise(connection, record, "approved", "host-approved",
            assessment_id=record.assessment_id, approval_id=approval.approval_id)
        return _ok("package-approved", "Review and grant persisted; package is not active",
                   record=record, approval=approval)

    def authorization(self, package_id, package_version):
        """Revalidate before exposing a stored grant. C4 must still govern activation."""
        repository = self.repository

        def action(connection):
            record = repository._find(connection, package_id, package_version)
            verified, _ = self._snapshot(connection, record)
            if verified.status != "ok":
                return verified
            if record.state != "approved":
                return _error("package-not-approved", "Package has no current approval", record=record)
            approval = repository._host_record(connection, "approvals", record.approval_id)
            return _ok("authorization-verified", "Stored grant verified; activation is separate",
                       record=record, approval=approval)

        return repository._run(action)
