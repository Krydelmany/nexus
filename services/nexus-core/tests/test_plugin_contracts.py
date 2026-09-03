import ast
import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

import plugin_contracts.b1 as b1_loader
import plugin_contracts.derivation as derivation
import plugin_contracts.telemetry as contract_telemetry
from plugin_contracts.b1 import load_b1_bundle
from plugin_contracts.canonical import (
    MAX_SAFE_INTEGER,
    CanonicalizationError,
    canonical_bytes,
    canonical_sha256,
)
from plugin_contracts.derivation import materialize_derived_policy_bundle
from plugin_contracts.drift import (
    OPERATORS,
    DriftPreconditionError,
    apply_b1_operator,
    b2_binding_views,
    materialize_b2_operator,
)
from plugin_contracts.experimental import (
    EvaluablePolicyBundleV01,
    compile_complete_policy_bundle,
    compile_policy_documents,
)
from plugin_contracts.models import (
    ArtifactIntegrityBindingV01,
    CanonicalArtifactDigestV01,
    InstallPolicyV01,
    PolicyProvenance,
    ProviderBindingV01,
    RawArtifactDigestV01,
    RuntimePolicyV01,
    TemperatureValue,
)
from plugin_contracts.schema_export import SCHEMA_ROOT, check_schemas, exported_schemas, rendered_schemas
from plugin_contracts.validation import (
    MAX_CONTRACT_DOCUMENT_BYTES,
    PluginSpecValidationFailure,
    PluginSpecValidationSuccess,
    ProviderBindingValidationFailure,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
    validate_provider_binding,
    verify_artifact_integrity,
)


CONTRACT_ROOT = Path(__file__).resolve().parents[1] / "contracts" / "thermal_guardian" / "0.1.0"


def _raw_spec() -> bytes:
    return (CONTRACT_ROOT / "plugin-spec.json").read_bytes()


def _raw_binding(name: str = "fake") -> bytes:
    return (CONTRACT_ROOT / "bindings" / f"{name}.json").read_bytes()


def _spec_result() -> PluginSpecValidationSuccess:
    result = parse_plugin_spec(_raw_spec())
    assert isinstance(result, PluginSpecValidationSuccess), getattr(result, "issues", None)
    return result


def _binding_result(name: str = "fake") -> ProviderBindingValidationSuccess:
    result = parse_provider_binding(_raw_binding(name), _spec_result().spec)
    assert isinstance(result, ProviderBindingValidationSuccess), getattr(result, "issues", None)
    return result


def _binding(name: str = "fake") -> ProviderBindingV01:
    return _binding_result(name).binding


def _b1_bundle():
    root = CONTRACT_ROOT / "b1"
    return load_b1_bundle(
        root / "assurance-policy.json",
        root / "install-policy.json",
        root / "runtime-policy.json",
    )


def test_baseline_spec_validates_and_exports_host_owned_schemas():
    result = _spec_result()
    assert result.spec.identity.plugin_id == "thermal-guardian"
    assert result.spec.physical_policy.decision.temperature_threshold == 30
    assert result.canonical == canonical_bytes(result.spec)
    assert result.pluginspec_sha256.value == "2e265e544e1176c02d1c3add8cacaa9679e4aa426f23162c0fd7b733093bcbc5"
    assert check_schemas() == []
    for filename, content in rendered_schemas().items():
        assert (SCHEMA_ROOT / filename).read_text(encoding="utf-8") == content


def test_schema_references_are_exact_versioned_and_match_the_host_registry():
    result = _spec_result()
    registry = {schema["$id"]: schema for schema in exported_schemas().values()}
    references = [result.spec.configuration_schema, result.spec.state_schema]
    for requirement in result.spec.capability_requirements.values():
        references.extend((requirement.input_schema, requirement.output_schema))
    for reference in references:
        assert reference.schema_id.endswith(f":{reference.version}")
        assert reference.sha256 == canonical_sha256(registry[reference.schema_id]).value

    plugin_schema = exported_schemas()["plugin-spec.schema.json"]
    requirements_ref = plugin_schema["properties"]["capability_requirements"]["$ref"]
    requirements_schema = plugin_schema["$defs"][requirements_ref.rsplit("/", 1)[-1]]
    assert set(requirements_schema["properties"]) == {"temperature_sensor", "status_led"}
    assert requirements_schema["additionalProperties"] is False
    assert requirements_schema["required"] == ["temperature_sensor", "status_led"]
    for field in ("widget_types", "state_fields"):
        schema = plugin_schema["$defs"]["UiDeclaration"]["properties"][field]
        assert schema["uniqueItems"] is True
        assert schema["minItems"] == schema["maxItems"]

    provider_schema = exported_schemas()["provider-binding.schema.json"]
    providers_ref = provider_schema["properties"]["providers"]["$ref"]
    providers_schema = provider_schema["$defs"][providers_ref.rsplit("/", 1)[-1]]
    assert set(providers_schema["properties"]) == {"temperature_sensor", "status_led"}
    assert providers_schema["additionalProperties"] is False

    confused = json.loads(_raw_spec())
    confused["capability_requirements"]["temperature_sensor"]["output_schema"] = dict(
        confused["capability_requirements"]["status_led"]["output_schema"]
    )
    rejected = parse_plugin_spec(json.dumps(confused).encode())
    assert isinstance(rejected, PluginSpecValidationFailure)
    assert any(
        issue.json_pointer.endswith("/temperature_sensor/output_schema/schema_id")
        for issue in rejected.issues
    )

    document = json.loads(_raw_spec())
    document["state_schema"]["sha256"] = "0" * 64
    rejected = parse_plugin_spec(json.dumps(document).encode())
    assert isinstance(rejected, PluginSpecValidationFailure)
    assert rejected.issues[0].code == "schema-mismatch"
    assert rejected.issues[0].json_pointer == "/state_schema/sha256"


@pytest.mark.parametrize(
    ("filename", "code"),
    [
        ("unknown-version.json", "unsupported-schema-version"),
        ("duplicate-key.json", "duplicate-key"),
        ("non-finite.json", "non-finite-number"),
        ("secret-field.json", "validation-error"),
    ],
)
def test_invalid_fixtures_fail_closed_with_structured_errors(filename, code):
    result = parse_plugin_spec((CONTRACT_ROOT / "invalid" / filename).read_bytes())
    assert isinstance(result, PluginSpecValidationFailure)
    assert result.issues
    assert result.issues[0].code == code


def test_strict_validation_rejects_coercion_extra_fields_and_unsafe_sampling():
    document = json.loads(_raw_spec())
    document["physical_policy"]["decision"]["temperature_threshold"] = "30"
    document["gpio"] = 17
    result = parse_plugin_spec(json.dumps(document).encode())
    assert isinstance(result, PluginSpecValidationFailure)
    paths = {issue.json_pointer for issue in result.issues}
    assert "/physical_policy/decision/temperature_threshold" in paths
    assert "/*" in paths
    assert "gpio" not in json.dumps([issue.model_dump() for issue in result.issues]).lower()

    document = json.loads(_raw_spec())
    document["physical_policy"]["sampling"]["min_interval_ms"] = 1_999
    result = parse_plugin_spec(json.dumps(document).encode())
    assert isinstance(result, PluginSpecValidationFailure)
    assert any(issue.json_pointer.endswith("/min_interval_ms") for issue in result.issues)


def test_parsers_bound_input_errors_and_do_not_raise_on_adversarial_json():
    huge_integer = b'{"schema_version":"0.2.0","value":' + (b"9" * 5_000) + b"}"
    result = parse_plugin_spec(huge_integer)
    assert isinstance(result, PluginSpecValidationFailure)
    assert result.issues[0].code == "invalid-json"

    result = parse_plugin_spec(b"{" + b" " * MAX_CONTRACT_DOCUMENT_BYTES + b"}")
    assert isinstance(result, PluginSpecValidationFailure)
    assert result.issues[0].code == "document-too-large"

    document = json.loads(_raw_spec())
    document.update({f"attacker-key-{index}": index for index in range(60)})
    result = parse_plugin_spec(json.dumps(document).encode())
    assert isinstance(result, PluginSpecValidationFailure)
    assert len(result.issues) == 50
    assert result.issues[-1].code == "too-many-errors"
    assert {issue.json_pointer for issue in result.issues[:-1]} == {"/*"}


def test_canonical_profile_has_golden_bytes_and_rejects_ambiguous_values():
    value = {"b": 2, "a": 1, "label": "Café"}
    assert canonical_bytes(value) == b'{"a":1,"b":2,"label":"Caf\xc3\xa9"}'
    assert canonical_sha256(value).value == "60f38a74fd9cdafe2af71c5f1ba4a9384bf231156e368b88d6eedbf8a1443511"
    assert canonical_sha256({"label": "Cafe\u0301"}) == canonical_sha256({"label": "Café"})
    with pytest.raises(CanonicalizationError, match="floating point"):
        canonical_bytes({"threshold": 1.0})
    with pytest.raises(CanonicalizationError, match="not ASCII"):
        canonical_bytes({"não": 1})
    with pytest.raises(CanonicalizationError, match="safe range"):
        canonical_bytes({"value": MAX_SAFE_INTEGER + 1})
    with pytest.raises(CanonicalizationError, match="surrogate"):
        canonical_bytes({"value": "\ud800"})


def test_canonical_spec_ignores_json_order_whitespace_and_set_like_array_order():
    baseline = _spec_result()
    document = json.loads(_raw_spec())
    document["ui"]["widget_types"].reverse()
    document["ui"]["state_fields"].reverse()
    document["assurance"]["required_scenario_families"].reverse()
    raw = json.dumps(document, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    reordered = parse_plugin_spec(raw)
    assert isinstance(reordered, PluginSpecValidationSuccess)
    assert reordered.pluginspec_sha256 == baseline.pluginspec_sha256
    assert reordered.input_sha256 != baseline.input_sha256


def test_runtime_dto_rejects_non_finite_sensor_values():
    with pytest.raises(ValidationError):
        TemperatureValue(value=float("nan"), unit="Cel")
    with pytest.raises(ValidationError):
        TemperatureValue(value=float("inf"), unit="Cel")


def test_fake_and_physical_bindings_resolve_the_same_abstract_requirements():
    spec = _spec_result().spec
    fake = _binding("fake")
    physical = _binding("physical")
    assert validate_provider_binding(spec, fake) == ()
    assert validate_provider_binding(spec, physical) == ()
    assert set(fake.providers) == set(physical.providers) == set(spec.capability_requirements)
    serialized = json.dumps(physical.model_dump(mode="json")).lower()
    for forbidden in ("gpio", "pin", "token", "secret", "password", "address", "class"):
        assert forbidden not in serialized

    duplicate = parse_provider_binding(
        b'{"schema_version":"0.1.0","schema_version":"0.1.0"}', spec
    )
    assert isinstance(duplicate, ProviderBindingValidationFailure)
    assert duplicate.issues[0].code == "duplicate-key"
    document = json.loads(_raw_binding("physical"))
    document["providers"].pop("status_led")
    missing = parse_provider_binding(json.dumps(document).encode(), spec)
    assert isinstance(missing, ProviderBindingValidationFailure)
    assert missing.issues[0].code == "validation-error"


def test_validated_contracts_and_drift_outputs_are_deeply_immutable():
    spec = _spec_result().spec
    with pytest.raises(ValidationError):
        spec.capability_requirements.temperature_sensor.operation = "sample"
    with pytest.raises(AttributeError):
        spec.capability_requirements.clear()
    with pytest.raises(ValidationError):
        _binding().providers.temperature_sensor.provider_binding_id = "changed"

    mutation = apply_b1_operator(_b1_bundle()[0], _binding(), "threshold-off-by-one@1")
    with pytest.raises(TypeError, match="immutable"):
        mutation.policy_documents["runtime"]["physical_policy"]["temperature_threshold"] = 32


def test_b1_is_manual_independent_and_nominally_equal_to_b2(monkeypatch):
    b1, provenance = _b1_bundle()
    b2, b2_provenance = materialize_derived_policy_bundle(_spec_result().spec)
    assert b1 == b2
    assert provenance.origin == "independent"
    assert provenance.pluginspec_sha256 is None
    assert len(set(provenance.source_sha256.values())) == 3
    assert provenance.semantics_sha256 == b2_provenance.semantics_sha256

    source = Path(b1_loader.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    assert not any(
        isinstance(node, ast.ImportFrom) and node.module and "derivation" in node.module
        for node in ast.walk(tree)
    )
    monkeypatch.setattr(derivation, "derive_assurance_policy", lambda _: pytest.fail("B1 used B2"))
    reloaded, _ = _b1_bundle()
    assert reloaded == b1


def test_all_b1_drift_operators_are_deterministic_isolated_and_evaluable():
    bundle, _ = _b1_bundle()
    binding = _binding()
    baseline_bundle = bundle.model_dump(mode="json")
    b2_bundle, _ = materialize_derived_policy_bundle(_spec_result().spec)
    nominal_ir = compile_complete_policy_bundle(b2_bundle)
    assert isinstance(nominal_ir, EvaluablePolicyBundleV01)
    assert "condition" not in nominal_ir.model_dump(mode="json")
    assert len(OPERATORS) == 9
    for operator_key in OPERATORS:
        first = apply_b1_operator(bundle, binding, operator_key)
        second = apply_b1_operator(bundle, binding, operator_key)
        assert first.after_sha256 == second.after_sha256
        assert first.before_sha256 != first.after_sha256
        assert first.policy_documents == second.policy_documents
        assert first.binding_documents == second.binding_documents
        assert bundle.model_dump(mode="json") == baseline_bundle
        assert isinstance(compile_policy_documents(first.policy_documents), EvaluablePolicyBundleV01)
        changed_policy_stages = {
            stage for stage in first.policy_documents
            if first.policy_documents[stage] != baseline_bundle[stage]
        }
        baseline_bindings = {
            stage: binding.model_dump(mode="json")
            for stage in ("assurance", "install", "runtime")
        }
        changed_binding_stages = {
            stage for stage in first.binding_documents
            if first.binding_documents[stage] != baseline_bindings[stage]
        }
        if first.operator.b1_stage == "install_binding":
            assert changed_policy_stages == set()
            assert changed_binding_stages == {"install"}
        else:
            assert changed_policy_stages == {first.operator.b1_stage}
            assert changed_binding_stages == set()
        assert first.operator.preconditions
        assert first.operator.transformation


def test_experimental_omissions_do_not_cross_the_normal_policy_boundary():
    bundle, _ = _b1_bundle()
    for operator_key, stage, model in (
        ("ttl-omitted@1", "runtime", RuntimePolicyV01),
        ("invalid-handling-omitted@1", "runtime", RuntimePolicyV01),
        ("operation-renamed@1", "install", InstallPolicyV01),
    ):
        mutation = apply_b1_operator(bundle, _binding(), operator_key)
        with pytest.raises(ValidationError):
            model.model_validate(mutation.policy_documents[stage], strict=True)
        compiled = compile_policy_documents(mutation.policy_documents)
        assert isinstance(compiled, EvaluablePolicyBundleV01)


def test_projection_coverage_accounts_for_every_pluginspec_section():
    spec = _spec_result().spec
    assert set(derivation.PROJECTION_COVERAGE) == {f"/{field}" for field in type(spec).model_fields}
    assert derivation.PROJECTION_COVERAGE["/physical_policy"] == ("assurance", "runtime")
    assert derivation.PROJECTION_COVERAGE["/capability_requirements"] == (
        "assurance", "install", "runtime",
    )
    assert derivation.PROJECTION_COVERAGE["/backend"] == ("install",)


@pytest.mark.parametrize("operator_key", sorted(OPERATORS))
def test_b2_operators_validate_rederive_and_report_exact_projections(operator_key):
    result = materialize_b2_operator(_raw_spec(), _binding(), operator_key)
    assert result.before_sha256 != result.after_sha256
    if result.operator.b2_disposition == "fail_closed":
        assert isinstance(result.validation, PluginSpecValidationFailure)
        assert result.policy_bundle is None
        assert result.provenance is None
        assert result.changed_projections == ()
    else:
        assert isinstance(result.validation, PluginSpecValidationSuccess)
        assert result.policy_bundle is not None
        assert result.provenance is not None
        assert result.changed_projections == result.operator.expected_b2_projections
    if result.operator.b2_disposition == "shared_binding":
        views = b2_binding_views(result.provider_binding)
        assert len({id(view) for view in views.values()}) == 1
        assert result.provider_binding != _binding()
        assert validate_provider_binding(_spec_result().spec, result.provider_binding) == ()


def test_drift_operator_preconditions_reject_reapplication():
    document = json.loads(_raw_spec())
    document["physical_policy"]["decision"]["temperature_threshold"] = 31
    with pytest.raises(DriftPreconditionError, match="expected threshold 30"):
        materialize_b2_operator(canonical_bytes(document), _binding(), "threshold-off-by-one@1")


def test_policy_provenance_condition_origin_matrix_is_closed():
    _, b1 = _b1_bundle()
    _, b2 = materialize_derived_policy_bundle(_spec_result().spec)
    b3 = PolicyProvenance.model_validate(
        {**b2.model_dump(mode="json"), "condition": "B3"}, strict=True
    )
    assert b3.origin == "derived"
    with pytest.raises(ValidationError, match="B1 requires"):
        PolicyProvenance.model_validate(
            {**b1.model_dump(mode="json"), "origin": "derived"}, strict=True
        )
    with pytest.raises(ValidationError, match="B2/B3 require"):
        PolicyProvenance.model_validate(
            {**b2.model_dump(mode="json"), "origin": "independent"}, strict=True
        )


def _canonical_digest(raw: bytes) -> CanonicalArtifactDigestV01:
    return CanonicalArtifactDigestV01(
        canonicalization="nexus-canonical-json-v1",
        value=canonical_sha256(json.loads(raw)).value,
    )


def _integrity_binding(package, spec, suite, evidence, binding):
    spec_result = parse_plugin_spec(spec)
    binding_result = parse_provider_binding(binding, _spec_result().spec)
    assert isinstance(spec_result, PluginSpecValidationSuccess)
    assert isinstance(binding_result, ProviderBindingValidationSuccess)
    return ArtifactIntegrityBindingV01(
        schema_version="0.1.0",
        binding_id="thermal-guardian-candidate-1",
        trust_anchor_id="nexus-host-registry",
        contract_id="thermal-guardian",
        contract_version="0.1.0",
        package_id="thermal-guardian-human",
        package_version="0.1.0",
        package=RawArtifactDigestV01(
            canonicalization="raw-bytes", value=hashlib.sha256(package).hexdigest()
        ),
        plugin_spec=CanonicalArtifactDigestV01(
            canonicalization="nexus-canonical-json-v1", value=spec_result.pluginspec_sha256.value
        ),
        assurance_suite=_canonical_digest(suite),
        evidence=_canonical_digest(evidence),
        provider_binding=CanonicalArtifactDigestV01(
            canonicalization="nexus-canonical-json-v1", value=binding_result.binding_sha256.value
        ),
    )


def test_b3_integrity_is_isolated_and_rejects_each_tampered_artifact():
    package = b"frozen thermal guardian package"
    spec = _raw_spec()
    suite = b'{"suite_id":"thermal-guardian-assurance","version":"0.1.0"}'
    evidence = b'{"manifest_id":"candidate-1","version":"0.1.0"}'
    binding = _raw_binding()
    expected = _integrity_binding(package, spec, suite, evidence, binding)
    arguments = {
        "package_id": "thermal-guardian-human",
        "package_version": "0.1.0",
        "package": package,
        "plugin_spec": spec,
        "assurance_suite": suite,
        "evidence": evidence,
        "provider_binding": binding,
    }
    assert verify_artifact_integrity(expected, **arguments) == ()

    spec_document = json.loads(spec)
    spec_document["physical_policy"]["decision"]["temperature_threshold"] = 31
    binding_document = json.loads(binding)
    binding_document["providers"]["temperature_sensor"]["provider_binding_id"] = (
        "nexus.fake.dht22.alternate.v1"
    )
    tampered_values = {
        "package": package + b"!",
        "plugin_spec": canonical_bytes(spec_document),
        "assurance_suite": b'{"suite_id":"changed","version":"0.1.0"}',
        "evidence": b'{"manifest_id":"changed","version":"0.1.0"}',
        "provider_binding": canonical_bytes(binding_document),
    }
    for artifact, tampered_value in tampered_values.items():
        tampered = {**arguments, artifact: tampered_value}
        issues = verify_artifact_integrity(expected, **tampered)
        assert len(issues) == 1
        assert issues[0].code == "integrity-mismatch"
        assert issues[0].json_pointer == f"/{artifact}/value"


@pytest.mark.parametrize(
    ("artifact", "value"),
    [
        ("plugin_spec", b'{"schema_version":"0.2.0","schema_version":"0.2.0"}'),
        ("assurance_suite", b'{"version":"0.1.0","version":"0.1.0"}'),
        ("evidence", b'{"score":0.5}'),
        ("provider_binding", b'{"schema_version":"0.1.0","schema_version":"0.1.0"}'),
    ],
)
def test_b3_invalid_json_artifacts_return_structured_failures(artifact, value):
    package = b"frozen thermal guardian package"
    spec = _raw_spec()
    suite = b'{"suite_id":"thermal-guardian-assurance","version":"0.1.0"}'
    evidence = b'{"manifest_id":"candidate-1","version":"0.1.0"}'
    binding = _raw_binding()
    expected = _integrity_binding(package, spec, suite, evidence, binding)
    arguments = {
        "package_id": "thermal-guardian-human",
        "package_version": "0.1.0",
        "package": package,
        "plugin_spec": spec,
        "assurance_suite": suite,
        "evidence": evidence,
        "provider_binding": binding,
    }
    issues = verify_artifact_integrity(expected, **{**arguments, artifact: value})
    assert issues
    assert issues[0].code == "integrity-invalid-artifact"
    assert issues[0].json_pointer == f"/{artifact}"


def test_b3_rejects_untrusted_package_identity():
    package = b"frozen thermal guardian package"
    spec = _raw_spec()
    suite = b'{"suite_id":"thermal-guardian-assurance","version":"0.1.0"}'
    evidence = b'{"manifest_id":"candidate-1","version":"0.1.0"}'
    binding = _raw_binding()
    expected = _integrity_binding(package, spec, suite, evidence, binding)
    issues = verify_artifact_integrity(
        expected,
        package_id="another-package",
        package_version="0.1.0",
        package=package,
        plugin_spec=spec,
        assurance_suite=suite,
        evidence=evidence,
        provider_binding=binding,
    )
    assert issues[0].code == "integrity-identity-mismatch"
    assert issues[0].json_pointer == "/package"


def test_audited_facade_emits_no_raw_spec_or_provider_details(monkeypatch):
    events = []
    monkeypatch.setattr(contract_telemetry, "log_event", lambda event_type, **data: events.append((event_type, data)))
    accepted = contract_telemetry.validate_plugin_spec_with_telemetry(
        _raw_spec(), package_id="thermal-guardian-human", package_version="0.1.0"
    )
    assert isinstance(accepted, PluginSpecValidationSuccess)
    assert events[0][0] == "pluginspec_validated"
    assert events[0][1]["pluginspec_sha256"] == accepted.pluginspec_sha256.value
    serialized = json.dumps(events[0][1]).lower()
    assert "entrypoint" not in serialized
    assert "provider_binding_id" not in serialized

    events.clear()
    rejected = json.loads(_raw_spec())
    rejected["private-secret-name"] = "do-not-log"
    contract_telemetry.validate_plugin_spec_with_telemetry(json.dumps(rejected).encode())
    assert events[0][0] == "pluginspec_rejected"
    assert events[0][1]["policy_origin"] == "derived"
    assert events[0][1]["errors"][0]["json_pointer"] == "/*"
    assert "private-secret-name" not in json.dumps(events[0][1])
    assert "do-not-log" not in json.dumps(events[0][1])

    with pytest.raises(ValueError, match="verified ArtifactIntegrityBinding"):
        contract_telemetry.validate_plugin_spec_with_telemetry(_raw_spec(), condition="B3")
