"""Pure, versioned policy-drift transformations for the preregistered study."""

from __future__ import annotations

import copy
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from .canonical import canonical_bytes, canonical_sha256
from .derivation import materialize_derived_policy_bundle
from .models import PolicyBundleV01, PolicyProvenance, ProviderBindingV01
from .validation import PluginSpecValidationFailure, PluginSpecValidationResult, parse_plugin_spec


DriftDisposition = Literal["rederive", "fail_closed", "shared_binding"]


@dataclass(frozen=True)
class DriftOperator:
    operator_id: str
    version: str
    causal_class: str
    b1_stage: Literal["assurance", "install", "runtime", "install_binding"]
    field_path: str
    b2_disposition: DriftDisposition
    b2_field_path: str
    preconditions: tuple[str, ...]
    expected_b2_projections: tuple[str, ...]
    transformation: str


@dataclass(frozen=True)
class DriftMutation:
    operator: DriftOperator
    policy_documents: dict[str, dict]
    binding_documents: dict[str, dict]
    before_sha256: str
    after_sha256: str


@dataclass(frozen=True)
class B2DriftResult:
    operator: DriftOperator
    validation: PluginSpecValidationResult
    policy_bundle: PolicyBundleV01 | None
    provenance: PolicyProvenance | None
    provider_binding: ProviderBindingV01
    changed_projections: tuple[str, ...]
    before_sha256: str
    after_sha256: str


class DriftPreconditionError(ValueError):
    pass


class DriftInvariantError(RuntimeError):
    pass


class _FrozenDocument(dict):
    def _blocked(self, *args, **kwargs):
        raise TypeError("drift documents are immutable")

    __setitem__ = __delitem__ = clear = pop = popitem = setdefault = update = __ior__ = _blocked


class _FrozenList(list):
    def _blocked(self, *args, **kwargs):
        raise TypeError("drift documents are immutable")

    __setitem__ = __delitem__ = append = clear = extend = insert = pop = remove = reverse = sort = __iadd__ = __imul__ = _blocked


def _deep_freeze(value):
    if isinstance(value, dict):
        return _FrozenDocument({key: _deep_freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return _FrozenList(_deep_freeze(item) for item in value)
    return value


OPERATORS = MappingProxyType({
    "temperature-unit-swap@1": DriftOperator(
        operator_id="temperature-unit-swap", version="1.0.0",
        causal_class="coherent-policy-change", b1_stage="assurance",
        field_path="/physical_policy/temperature/unit", b2_disposition="rederive",
        b2_field_path="/physical_policy/temperature/unit",
        preconditions=("temperature unit is Cel",),
        expected_b2_projections=("assurance", "runtime"), transformation="Cel -> [degF]",
    ),
    "threshold-off-by-one@1": DriftOperator(
        operator_id="threshold-off-by-one", version="1.0.0",
        causal_class="coherent-policy-change", b1_stage="runtime",
        field_path="/physical_policy/temperature_threshold", b2_disposition="rederive",
        b2_field_path="/physical_policy/decision/temperature_threshold",
        preconditions=("temperature threshold is 30",),
        expected_b2_projections=("assurance", "runtime"), transformation="30 -> 31",
    ),
    "ttl-omitted@1": DriftOperator(
        operator_id="ttl-omitted", version="1.0.0",
        causal_class="canonical-source-defect", b1_stage="runtime",
        field_path="/physical_policy/freshness_ttl_ms", b2_disposition="fail_closed",
        b2_field_path="/physical_policy/sampling/freshness_ttl_ms",
        preconditions=("freshness TTL is present",),
        expected_b2_projections=(), transformation="remove freshness TTL",
    ),
    "seconds-as-milliseconds@1": DriftOperator(
        operator_id="seconds-as-milliseconds", version="1.0.0",
        causal_class="canonical-source-defect", b1_stage="assurance",
        field_path="/physical_policy/freshness_ttl_ms", b2_disposition="rederive",
        b2_field_path="/physical_policy/sampling/freshness_ttl_ms",
        preconditions=("freshness TTL is 5000 ms",),
        expected_b2_projections=("assurance", "runtime"), transformation="5000 -> 5",
    ),
    "rate-limit-factor-ten@1": DriftOperator(
        operator_id="rate-limit-factor-ten", version="1.0.0",
        causal_class="coherent-policy-change", b1_stage="runtime",
        field_path="/physical_policy/min_actuation_interval_ms", b2_disposition="rederive",
        b2_field_path="/physical_policy/actuation/min_interval_ms",
        preconditions=("actuation interval is 1000 ms",),
        expected_b2_projections=("assurance", "runtime"), transformation="1000 -> 100",
    ),
    "operation-renamed@1": DriftOperator(
        operator_id="operation-renamed", version="1.0.0",
        causal_class="canonical-source-defect", b1_stage="install",
        field_path="/requirements/temperature_sensor/operation", b2_disposition="fail_closed",
        b2_field_path="/capability_requirements/temperature_sensor/operation",
        preconditions=("temperature operation is read",),
        expected_b2_projections=(), transformation="read -> sample",
    ),
    "binding-stage-swap@1": DriftOperator(
        operator_id="binding-stage-swap", version="1.0.0",
        causal_class="coherent-binding-change", b1_stage="install_binding",
        field_path="/providers/temperature_sensor/provider_binding_id",
        b2_disposition="shared_binding",
        b2_field_path="/providers/temperature_sensor/provider_binding_id",
        preconditions=("temperature provider is nexus.fake.dht22.v1",),
        expected_b2_projections=("binding",),
        transformation="primary fake provider -> alternate fake provider",
    ),
    "test-runtime-timeout-divergence@1": DriftOperator(
        operator_id="test-runtime-timeout-divergence", version="1.0.0",
        causal_class="coherent-policy-change", b1_stage="assurance",
        field_path="/physical_policy/read_timeout_ms", b2_disposition="rederive",
        b2_field_path="/physical_policy/sampling/read_timeout_ms",
        preconditions=("read timeout is 3000 ms",),
        expected_b2_projections=("assurance", "runtime"), transformation="3000 -> 300",
    ),
    "invalid-handling-omitted@1": DriftOperator(
        operator_id="invalid-handling-omitted", version="1.0.0",
        causal_class="canonical-source-defect", b1_stage="runtime",
        field_path="/physical_policy/invalid_reading", b2_disposition="fail_closed",
        b2_field_path="/physical_policy/invalid_reading",
        preconditions=("NaN and missing rules are present",),
        expected_b2_projections=(), transformation="remove NaN and missing rules",
    ),
})


def _bundle_documents(bundle: PolicyBundleV01) -> dict[str, dict]:
    return {
        "assurance": bundle.assurance.model_dump(mode="json"),
        "install": bundle.install.model_dump(mode="json"),
        "runtime": bundle.runtime.model_dump(mode="json"),
    }


def _binding_documents(binding: ProviderBindingV01) -> dict[str, dict]:
    document = binding.model_dump(mode="json")
    return {stage: copy.deepcopy(document) for stage in ("assurance", "install", "runtime")}


def _mutation_hash(policy_documents: dict[str, dict], binding_documents: dict[str, dict]) -> str:
    return canonical_sha256({"policies": policy_documents, "bindings": binding_documents}).value


def _require(condition: bool, operator_key: str, detail: str) -> None:
    if not condition:
        raise DriftPreconditionError(f"{operator_key}: {detail}")


def apply_b1_operator(
    bundle: PolicyBundleV01,
    binding: ProviderBindingV01,
    operator_key: str,
) -> DriftMutation:
    operator = OPERATORS[operator_key]
    policies = _bundle_documents(bundle)
    bindings = _binding_documents(binding)
    before = _mutation_hash(policies, bindings)
    if operator_key == "temperature-unit-swap@1":
        _require(policies["assurance"]["physical_policy"]["temperature"]["unit"] == "Cel", operator_key, "expected Cel")
        policies["assurance"]["physical_policy"]["temperature"]["unit"] = "[degF]"
    elif operator_key == "threshold-off-by-one@1":
        _require(policies["runtime"]["physical_policy"]["temperature_threshold"] == 30, operator_key, "expected threshold 30")
        policies["runtime"]["physical_policy"]["temperature_threshold"] = 31
    elif operator_key == "ttl-omitted@1":
        _require(policies["runtime"]["physical_policy"].get("freshness_ttl_ms") == 5000, operator_key, "expected TTL 5000")
        policies["runtime"]["physical_policy"].pop("freshness_ttl_ms")
    elif operator_key == "seconds-as-milliseconds@1":
        _require(policies["assurance"]["physical_policy"]["freshness_ttl_ms"] == 5000, operator_key, "expected TTL 5000")
        policies["assurance"]["physical_policy"]["freshness_ttl_ms"] = 5
    elif operator_key == "rate-limit-factor-ten@1":
        _require(policies["runtime"]["physical_policy"]["min_actuation_interval_ms"] == 1000, operator_key, "expected interval 1000")
        policies["runtime"]["physical_policy"]["min_actuation_interval_ms"] = 100
    elif operator_key == "operation-renamed@1":
        _require(policies["install"]["requirements"]["temperature_sensor"]["operation"] == "read", operator_key, "expected operation read")
        policies["install"]["requirements"]["temperature_sensor"]["operation"] = "sample"
    elif operator_key == "binding-stage-swap@1":
        _require(
            bindings["install"]["providers"]["temperature_sensor"]["provider_binding_id"] == "nexus.fake.dht22.v1",
            operator_key, "expected primary fake provider",
        )
        bindings["install"]["providers"]["temperature_sensor"]["provider_binding_id"] = (
            "nexus.fake.dht22.alternate.v1"
        )
    elif operator_key == "test-runtime-timeout-divergence@1":
        _require(policies["assurance"]["physical_policy"]["read_timeout_ms"] == 3000, operator_key, "expected timeout 3000")
        _require(policies["assurance"]["budget"]["read_timeout_ms"] == 3000, operator_key, "expected budget 3000")
        policies["assurance"]["physical_policy"]["read_timeout_ms"] = 300
        policies["assurance"]["budget"]["read_timeout_ms"] = 300
    elif operator_key == "invalid-handling-omitted@1":
        invalid = policies["runtime"]["physical_policy"]["invalid_reading"]
        _require(invalid.get("nan") == "safe_state_and_degrade", operator_key, "expected NaN rule")
        _require(invalid.get("missing") == "safe_state_and_degrade", operator_key, "expected missing rule")
        invalid.pop("nan")
        invalid.pop("missing")
    else:  # pragma: no cover - dictionary and implementation evolve together
        raise KeyError(operator_key)
    frozen_policies = _deep_freeze(policies)
    frozen_bindings = _deep_freeze(bindings)
    return DriftMutation(
        operator=operator,
        policy_documents=frozen_policies,
        binding_documents=frozen_bindings,
        before_sha256=before,
        after_sha256=_mutation_hash(frozen_policies, frozen_bindings),
    )


def _apply_b2_operator(
    raw_spec: dict,
    binding: ProviderBindingV01,
    operator_key: str,
) -> tuple[dict, ProviderBindingV01, DriftOperator]:
    """Mutate the one B2 source. Validation and rederivation happen afterwards."""
    operator = OPERATORS[operator_key]
    spec = copy.deepcopy(raw_spec)
    binding_document = binding.model_dump(mode="json")
    if operator_key == "temperature-unit-swap@1":
        _require(spec["physical_policy"]["temperature"]["unit"] == "Cel", operator_key, "expected Cel")
        spec["physical_policy"]["temperature"]["unit"] = "[degF]"
    elif operator_key == "threshold-off-by-one@1":
        _require(spec["physical_policy"]["decision"]["temperature_threshold"] == 30, operator_key, "expected threshold 30")
        spec["physical_policy"]["decision"]["temperature_threshold"] = 31
    elif operator_key == "ttl-omitted@1":
        _require(spec["physical_policy"]["sampling"].get("freshness_ttl_ms") == 5000, operator_key, "expected TTL 5000")
        spec["physical_policy"]["sampling"].pop("freshness_ttl_ms")
    elif operator_key == "seconds-as-milliseconds@1":
        _require(spec["physical_policy"]["sampling"]["freshness_ttl_ms"] == 5000, operator_key, "expected TTL 5000")
        spec["physical_policy"]["sampling"]["freshness_ttl_ms"] = 5
    elif operator_key == "rate-limit-factor-ten@1":
        _require(spec["physical_policy"]["actuation"]["min_interval_ms"] == 1000, operator_key, "expected interval 1000")
        spec["physical_policy"]["actuation"]["min_interval_ms"] = 100
    elif operator_key == "operation-renamed@1":
        _require(spec["capability_requirements"]["temperature_sensor"]["operation"] == "read", operator_key, "expected operation read")
        spec["capability_requirements"]["temperature_sensor"]["operation"] = "sample"
    elif operator_key == "binding-stage-swap@1":
        _require(
            binding_document["providers"]["temperature_sensor"]["provider_binding_id"] == "nexus.fake.dht22.v1",
            operator_key, "expected primary fake provider",
        )
        binding_document["providers"]["temperature_sensor"]["provider_binding_id"] = (
            "nexus.fake.dht22.alternate.v1"
        )
    elif operator_key == "test-runtime-timeout-divergence@1":
        _require(spec["physical_policy"]["sampling"]["read_timeout_ms"] == 3000, operator_key, "expected timeout 3000")
        spec["physical_policy"]["sampling"]["read_timeout_ms"] = 300
    elif operator_key == "invalid-handling-omitted@1":
        invalid = spec["physical_policy"]["invalid_reading"]
        _require(invalid.get("nan") == "safe_state_and_degrade", operator_key, "expected NaN rule")
        _require(invalid.get("missing") == "safe_state_and_degrade", operator_key, "expected missing rule")
        invalid.pop("nan")
        invalid.pop("missing")
    else:  # pragma: no cover
        raise KeyError(operator_key)
    return spec, ProviderBindingV01.model_validate(binding_document, strict=True), operator


def b2_binding_views(binding: ProviderBindingV01):
    """All B2 phases receive the same logical binding object."""
    return MappingProxyType({stage: binding for stage in ("assurance", "install", "runtime")})


def materialize_b2_operator(
    raw_spec: bytes,
    binding: ProviderBindingV01,
    operator_key: str,
) -> B2DriftResult:
    """Apply, validate and rederive a B2 intervention as one atomic operation."""
    baseline = parse_plugin_spec(raw_spec)
    if isinstance(baseline, PluginSpecValidationFailure):
        raise DriftPreconditionError(f"{operator_key}: baseline PluginSpec is invalid")
    baseline_bundle, _ = materialize_derived_policy_bundle(baseline.spec)
    baseline_document = baseline.spec.model_dump(mode="json")
    mutated_document, mutated_binding, operator = _apply_b2_operator(
        baseline_document, binding, operator_key
    )
    before_hash = canonical_sha256({
        "plugin_spec": baseline_document,
        "provider_binding": binding.model_dump(mode="json"),
    }).value
    after_hash = canonical_sha256({
        "plugin_spec": mutated_document,
        "provider_binding": mutated_binding.model_dump(mode="json"),
    }).value
    validation = parse_plugin_spec(canonical_bytes(mutated_document))
    policy_bundle = None
    provenance = None
    changed: tuple[str, ...] = ()
    if not isinstance(validation, PluginSpecValidationFailure):
        policy_bundle, provenance = materialize_derived_policy_bundle(validation.spec)
        changed_stages = [
            stage for stage in ("assurance", "install", "runtime")
            if getattr(policy_bundle, stage) != getattr(baseline_bundle, stage)
        ]
        if mutated_binding != binding:
            changed_stages.append("binding")
        changed = tuple(changed_stages)
    if operator.b2_disposition == "fail_closed":
        if not isinstance(validation, PluginSpecValidationFailure):
            raise DriftInvariantError(f"{operator_key}: expected fail-closed validation")
    elif isinstance(validation, PluginSpecValidationFailure):
        raise DriftInvariantError(f"{operator_key}: expected a valid rederived source")
    elif set(changed) != set(operator.expected_b2_projections):
        raise DriftInvariantError(
            f"{operator_key}: changed {changed}, expected {operator.expected_b2_projections}"
        )
    return B2DriftResult(
        operator=operator,
        validation=validation,
        policy_bundle=policy_bundle,
        provenance=provenance,
        provider_binding=mutated_binding,
        changed_projections=changed,
        before_sha256=before_hash,
        after_sha256=after_hash,
    )
