"""Fail-closed local capability broker for governed plugin subprocesses."""

from .adapters import (
    AdapterDescriptorV01,
    CuratedAdapter,
    FakeAdapterFault,
    FakeDht22Adapter,
    FakeLedAdapter,
    ProviderRegistry,
)
from .broker import CapabilityBroker
from .grants import create_active_grant
from .physical_adapters import PhysicalDht22Adapter, PhysicalLedAdapter
from .models import (
    ActiveGrantV01,
    BrokerLimitsV01,
    CapabilityRequestV01,
    CapabilityResponseV01,
    QuarantineSignalV01,
)
from .protocol import parse_capability_request, serialize_capability_response

__all__ = [
    "ActiveGrantV01",
    "AdapterDescriptorV01",
    "BrokerLimitsV01",
    "CapabilityRequestV01",
    "CapabilityResponseV01",
    "CapabilityBroker",
    "CuratedAdapter",
    "FakeAdapterFault",
    "FakeDht22Adapter",
    "FakeLedAdapter",
    "PhysicalDht22Adapter",
    "PhysicalLedAdapter",
    "ProviderRegistry",
    "QuarantineSignalV01",
    "create_active_grant",
    "parse_capability_request",
    "serialize_capability_response",
]
