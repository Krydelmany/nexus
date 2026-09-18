"""Local install-contract emulation used only by the assurance harness.

This module uses fresh fakes only and creates no grants, leases, or authority.
It is not the product installation gate.
"""

from capability_broker import FakeDht22Adapter, FakeLedAdapter, ProviderRegistry
from capability_broker.adapters import AdapterResolutionError
from plugin_contracts.experimental import EvaluableInstallPolicyV01
from plugin_contracts.models import ProviderBindingV01


def default_fake_registry() -> ProviderRegistry:
    """Build the deterministic registry used by local install emulation."""
    registry = ProviderRegistry()
    registry.register(FakeDht22Adapter())
    registry.register(FakeLedAdapter())
    return registry


def evaluate_install_stage(
    install_policy: EvaluableInstallPolicyV01,
    binding: ProviderBindingV01,
    registry: ProviderRegistry,
) -> str | None:
    """Return an install rejection code, or ``None`` for a valid local contract."""
    references = dict(binding.providers.items())
    for requirement_id, requirement in install_policy.requirements.items():
        reference = references.get(requirement_id)
        if reference is None:
            return "install-binding-missing"
        try:
            registry.resolve(
                reference,
                capability=requirement.capability,
                operation=requirement.operation,
            )
        except AdapterResolutionError as exc:
            return f"install-{exc.code}"
    return None
