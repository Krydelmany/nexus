"""Pure B2 projections from a validated PluginSpec."""

from __future__ import annotations

from .canonical import canonical_sha256
from .models import (
    DERIVATION_VERSION,
    POLICY_SCHEMA_VERSION,
    AssuranceBudget,
    AssurancePolicyV01,
    EffectivePhysicalPolicy,
    InstallPolicyV01,
    PluginSpecV02,
    PolicyBundleV01,
    PolicyProvenance,
    RuntimePolicyV01,
)


# Auditable map from the canonical source to its deterministic consumers.  It
# is intentionally coarse at section boundaries; tests exercise representative
# leaves so adding a new section cannot silently create a fourth policy copy.
PROJECTION_COVERAGE: dict[str, tuple[str, ...]] = {
    "/schema_version": ("provenance",),
    "/identity": ("assurance", "install", "runtime"),
    "/compatibility": ("install",),
    "/backend": ("install",),
    "/capability_requirements": ("assurance", "install", "runtime"),
    "/physical_policy": ("assurance", "runtime"),
    "/configuration_schema": ("install",),
    "/state_schema": ("install",),
    "/ui": ("install",),
    "/exposed_actions": ("install",),
    "/assurance": ("assurance",),
}


def _physical_policy(spec: PluginSpecV02) -> EffectivePhysicalPolicy:
    source = spec.physical_policy
    return EffectivePhysicalPolicy(
        temperature=source.temperature,
        humidity=source.humidity,
        min_read_interval_ms=source.sampling.min_interval_ms,
        freshness_ttl_ms=source.sampling.freshness_ttl_ms,
        read_timeout_ms=source.sampling.read_timeout_ms,
        temperature_threshold=source.decision.temperature_threshold,
        comparison=source.decision.comparison,
        min_actuation_interval_ms=source.actuation.min_interval_ms,
        actuation_timeout_ms=source.actuation.timeout_ms,
        confirmation_required=source.actuation.confirmation_required,
        safe_state_timeout_ms=source.actuation.safe_state_timeout_ms,
        safe_state=source.actuation.safe_state,
        invalid_reading=source.invalid_reading,
        provider_failure=source.provider_failure,
    )


def derive_assurance_policy(spec: PluginSpecV02) -> AssurancePolicyV01:
    physical = _physical_policy(spec)
    return AssurancePolicyV01(
        schema_version=POLICY_SCHEMA_VERSION,
        contract_id=spec.identity.plugin_id,
        contract_version=spec.identity.plugin_version,
        requirements=spec.capability_requirements,
        physical_policy=physical,
        required_scenario_families=spec.assurance.required_scenario_families,
        oracle_contract_version=spec.assurance.oracle_contract_version,
        budget=AssuranceBudget(
            read_timeout_ms=physical.read_timeout_ms,
            actuation_timeout_ms=physical.actuation_timeout_ms,
            safe_state_timeout_ms=physical.safe_state_timeout_ms,
        ),
    )


def derive_install_policy(spec: PluginSpecV02) -> InstallPolicyV01:
    return InstallPolicyV01(
        schema_version=POLICY_SCHEMA_VERSION,
        identity=spec.identity,
        compatibility=spec.compatibility,
        backend=spec.backend,
        requirements=spec.capability_requirements,
        configuration_schema=spec.configuration_schema,
        state_schema=spec.state_schema,
        ui=spec.ui,
        exposed_actions=spec.exposed_actions,
    )


def derive_runtime_policy(spec: PluginSpecV02) -> RuntimePolicyV01:
    return RuntimePolicyV01(
        schema_version=POLICY_SCHEMA_VERSION,
        contract_id=spec.identity.plugin_id,
        contract_version=spec.identity.plugin_version,
        requirements=spec.capability_requirements,
        physical_policy=_physical_policy(spec),
    )


def materialize_derived_policy_bundle(
    spec: PluginSpecV02,
) -> tuple[PolicyBundleV01, PolicyProvenance]:
    bundle = PolicyBundleV01(
        assurance=derive_assurance_policy(spec),
        install=derive_install_policy(spec),
        runtime=derive_runtime_policy(spec),
    )
    spec_hash = canonical_sha256(spec)
    provenance = PolicyProvenance(
        condition="B2",
        origin="derived",
        derivation_version=DERIVATION_VERSION,
        source_sha256={
            "assurance": spec_hash.value,
            "install": spec_hash.value,
            "runtime": spec_hash.value,
        },
        pluginspec_sha256=spec_hash,
        semantics_sha256={
            "assurance": canonical_sha256(bundle.assurance),
            "install": canonical_sha256(bundle.install),
            "runtime": canonical_sha256(bundle.runtime),
        },
    )
    return bundle, provenance
