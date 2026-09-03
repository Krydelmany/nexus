"""Construction of host-owned grants bound to the active package artifacts."""

from __future__ import annotations

from uuid import uuid4

from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.derivation import derive_runtime_policy
from plugin_contracts.models import PluginSpecV02, ProviderBindingV01

from .models import ActiveGrantV01


def create_active_grant(
    *,
    package_id: str,
    package_version: str,
    package_sha256: str,
    plugin_spec: PluginSpecV02,
    provider_binding: ProviderBindingV01,
    grant_id: str | None = None,
) -> ActiveGrantV01:
    """Create a grant only from already validated, host-selected artifacts."""
    return ActiveGrantV01(
        grant_id=grant_id or str(uuid4()),
        package_id=package_id,
        package_version=package_version,
        package_sha256=package_sha256,
        pluginspec_sha256=canonical_sha256(plugin_spec).value,
        provider_binding_sha256=canonical_sha256(provider_binding).value,
        plugin_spec=plugin_spec,
        provider_binding=provider_binding,
        runtime_policy=derive_runtime_policy(plugin_spec),
    )
