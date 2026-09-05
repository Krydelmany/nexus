"""Deterministic assurance runner and evidence contracts for issue #30."""

from .evidence import verify_evidence_manifest
from .models import (
    ASSURANCE_RUNNER_VERSION,
    ASSURANCE_SUITE_VERSION,
    EVIDENCE_MANIFEST_VERSION,
    AssuranceRunOutcomeV01,
    AssuranceScenarioV01,
    AssuranceSuiteV01,
    EvidenceManifestV01,
    EvidenceVerificationV01,
    ScenarioEvidenceV01,
)
from .runner import AssuranceRunner
from .validation import (
    AssuranceSuiteValidationFailure,
    AssuranceSuiteValidationSuccess,
    parse_assurance_suite,
)

__all__ = [
    "ASSURANCE_RUNNER_VERSION",
    "ASSURANCE_SUITE_VERSION",
    "EVIDENCE_MANIFEST_VERSION",
    "AssuranceRunOutcomeV01",
    "AssuranceRunner",
    "AssuranceScenarioV01",
    "AssuranceSuiteV01",
    "AssuranceSuiteValidationFailure",
    "AssuranceSuiteValidationSuccess",
    "EvidenceManifestV01",
    "EvidenceVerificationV01",
    "ScenarioEvidenceV01",
    "parse_assurance_suite",
    "verify_evidence_manifest",
]
