"""Versioned contracts for governed Nexus plugin packages.

The package is deliberately independent from the current ``BasePlugin`` runtime.
Issue #23 establishes the contract and experimental policy projections; later
issues will connect them to installation and the capability broker.
"""

from .canonical import CANONICALIZATION_PROFILE, CanonicalizationError, canonical_bytes, canonical_sha256
from .derivation import (
    derive_assurance_policy,
    derive_install_policy,
    derive_runtime_policy,
    materialize_derived_policy_bundle,
)
from .models import (
    ArtifactIntegrityBindingV01,
    AssurancePolicyV01,
    CanonicalHash,
    ContractIssue,
    InstallPolicyV01,
    PluginSpecV02,
    PolicyBundleV01,
    PolicyProvenance,
    ProviderBindingV01,
    RuntimePolicyV01,
)
from .validation import (
    PluginSpecValidationFailure,
    PluginSpecValidationSuccess,
    ProviderBindingValidationFailure,
    ProviderBindingValidationSuccess,
    parse_plugin_spec,
    parse_provider_binding,
    validate_schema_references,
    validate_provider_binding,
    verify_artifact_integrity,
)

__all__ = [
    "ArtifactIntegrityBindingV01",
    "AssurancePolicyV01",
    "CANONICALIZATION_PROFILE",
    "CanonicalHash",
    "CanonicalizationError",
    "ContractIssue",
    "InstallPolicyV01",
    "PluginSpecV02",
    "PluginSpecValidationFailure",
    "PluginSpecValidationSuccess",
    "ProviderBindingValidationFailure",
    "ProviderBindingValidationSuccess",
    "PolicyBundleV01",
    "PolicyProvenance",
    "ProviderBindingV01",
    "RuntimePolicyV01",
    "canonical_bytes",
    "canonical_sha256",
    "derive_assurance_policy",
    "derive_install_policy",
    "derive_runtime_policy",
    "materialize_derived_policy_bundle",
    "parse_plugin_spec",
    "parse_provider_binding",
    "validate_provider_binding",
    "validate_schema_references",
    "verify_artifact_integrity",
]
