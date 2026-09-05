"""Verify evidence against trusted host artifacts and a separately stored digest."""

from pathlib import Path

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.derivation import materialize_derived_policy_bundle
from plugin_contracts.models import ContractIssue
from package_runtime import package_file_sha256

from .models import EvidenceManifestV01, EvidenceVerificationV01
from .oracles import compare_observation


def verify_evidence_manifest(
    manifest: EvidenceManifestV01, *, package_path: Path, plugin_spec, provider_binding,
    suite, expected_manifest_sha256: str,
) -> EvidenceVerificationV01:
    """The expected digest must come from the host, never from candidate output.

    B1 diagnostics cannot authorize installation. B3 lifecycle/signatures are not
    implemented here. A new canonical spec/suite value requires new evidence;
    whitespace is intentionally irrelevant for canonical JSON artifacts.
    """
    issues = []
    def check(valid, code, pointer):
        if not valid:
            issues.append(ContractIssue(code=code, message=code.replace("-", " "), json_pointer=pointer))

    check(canonical_sha256(manifest).value == expected_manifest_sha256, "manifest-integrity-mismatch", "")
    check(manifest.status == "passed", "evidence-not-passed", "/status")
    check(manifest.condition == "B2", "experimental-evidence-not-installable", "/condition")
    try:
        package_hash = package_file_sha256(package_path)
    except (OSError, ValueError):
        package_hash = None
    check(package_hash == manifest.package_sha256, "package-integrity-mismatch", "/package_sha256")
    for name, artifact, digest in (
        ("plugin_spec", plugin_spec, manifest.pluginspec_sha256),
        ("provider_binding", provider_binding, manifest.provider_binding_sha256),
        ("suite", suite, manifest.suite_sha256),
    ):
        check(canonical_sha256(artifact).value == digest, "artifact-integrity-mismatch", "/" + name)
        check(manifest.artifacts.get(name) == artifact.model_dump(mode="json"), "embedded-artifact-mismatch", "/artifacts/" + name)
    bundle, _ = materialize_derived_policy_bundle(plugin_spec)
    documents = bundle.model_dump(mode="json")
    check(manifest.policy_documents == documents, "policy-mismatch", "/policy_documents")
    check(manifest.policy_documents_sha256 == canonical_sha256(documents).value, "policy-mismatch", "/policy_documents_sha256")
    for stage in ("assurance", "runtime"):
        check(getattr(manifest, stage + "_policy_sha256") == canonical_sha256(documents[stage]).value,
              "policy-mismatch", "/" + stage + "_policy_sha256")
    expected_keys = {(stage, item.scenario_id) for stage in ("assurance", "runtime") for item in suite.scenarios}
    check({(item.stage, item.scenario_id) for item in manifest.scenarios} == expected_keys,
          "scenario-coverage-mismatch", "/scenarios")
    scenarios = {item.scenario_id: item for item in suite.scenarios}
    for result in manifest.scenarios:
        scenario = scenarios.get(result.scenario_id)
        if scenario is None:
            continue
        check(result.scenario_sha256 == canonical_sha256(scenario).value, "scenario-integrity-mismatch", "/scenarios")
        actual = dict(outcome_status=result.outcome_status, code=result.outcome_code,
                      safe_state=result.safe_state, request_count=result.request_count, dht_calls=result.dht_calls,
                      led_commands=list(result.led_commands), quarantined=result.quarantined)
        check(not compare_observation(scenario.expected, actual), "oracle-mismatch", "/scenarios/" + result.scenario_id)
    return EvidenceVerificationV01(valid=not issues, issues=tuple(issues))
