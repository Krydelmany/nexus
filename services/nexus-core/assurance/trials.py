"""Trial instrumentation for the local CLI; never creates approval authority."""

import platform
import sys
import time
from uuid import uuid4

import pydantic

from assurance_trial_schema import (
    AssuranceTrialCompletedData, AssuranceTrialStartedData, TrialEnvironment,
    TrialProvenance, TrialStageSummary,
)


class TrialAbort(Exception):
    def __init__(self, outcome, code, issues=()):
        super().__init__(code)
        self.outcome = outcome
        self.code = code
        self.rejection_codes = sorted({getattr(item, "code", item) for item in issues})[:32]


class TrialRecorder:
    def __init__(self, args, package_id, emit):
        self.context = AssuranceTrialStartedData(
            trial_id=args.trial_id or str(uuid4()), pair_id=args.pair_id,
            condition=args.condition, operator_id=args.operator or "nominal",
            package_id=package_id, code_ref=args.code_ref,
            environment=TrialEnvironment(python=platform.python_version(), pydantic=pydantic.__version__,
                                         platform=sys.platform, machine=platform.machine()),
        )
        self.provenance = TrialProvenance()
        self.stage = "inputs"
        self.emit = emit
        self.started = time.perf_counter()
        self.finished = False
        self.emit("assurance_trial_started", correlation_id=self.context.trial_id,
                  **self.context.model_dump(mode="json"))

    def finish(self, outcome, code, *, evidence=None, rejection_codes=()):
        if self.finished:
            raise RuntimeError("trial already finalized")
        references = {}
        summaries = []
        if evidence is not None:
            manifest = evidence.manifest
            references = dict(manifest_id=manifest.manifest_id, manifest_sha256=evidence.manifest_sha256,
                              run_id=manifest.run_id)
            self.provenance.backend_sha256 = manifest.package_sha256
            self.provenance.policy_documents_sha256 = manifest.policy_documents_sha256
            for stage in ("assurance", "runtime"):
                rows = [item for item in manifest.scenarios if item.stage == stage]
                passed = sum(item.status == "passed" for item in rows)
                summaries.append(TrialStageSummary(stage=stage, total=len(rows), passed=passed, failed=len(rows)-passed))
        record = AssuranceTrialCompletedData(
            **self.context.model_dump(), outcome=outcome, final_stage=self.stage, reason_code=code,
            rejection_codes=list(rejection_codes), provenance=self.provenance,
            duration_ms=int((time.perf_counter()-self.started)*1000), stage_summaries=summaries, **references,
        )
        self.finished = True
        self.emit("assurance_trial_completed", correlation_id=self.context.trial_id,
                  **record.model_dump(mode="json"))
        return record
