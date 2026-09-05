"""Curated Tier 2 adapter registry and deterministic local fakes."""

from __future__ import annotations

import asyncio
import time
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from plugin_contracts.models import IDENTIFIER_PATTERN, ProviderReference
from pydantic import Field

from .models import StrictFrozenModel


class AdapterDescriptorV01(StrictFrozenModel):
    provider_binding_id: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    provider_api_version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    capability: str = Field(pattern=IDENTIFIER_PATTERN, max_length=128)
    operations: tuple[str, ...] = Field(min_length=1)


class CuratedAdapter(ABC):
    @property
    @abstractmethod
    def descriptor(self) -> AdapterDescriptorV01:
        raise NotImplementedError

    @abstractmethod
    async def invoke(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError


class AdapterResolutionError(LookupError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


class ProviderRegistry:
    """Host-only registry. Adapter instances never leave this object."""

    def __init__(self):
        self._adapters: dict[str, CuratedAdapter] = {}

    def register(self, adapter: CuratedAdapter) -> None:
        descriptor = adapter.descriptor
        if descriptor.provider_binding_id in self._adapters:
            raise ValueError("provider_binding_id is already registered")
        if len(set(descriptor.operations)) != len(descriptor.operations):
            raise ValueError("adapter operations must be unique")
        self._adapters[descriptor.provider_binding_id] = adapter

    def resolve(
        self,
        reference: ProviderReference,
        *,
        capability: str,
        operation: str,
    ) -> CuratedAdapter:
        adapter = self._adapters.get(reference.provider_binding_id)
        if adapter is None:
            raise AdapterResolutionError("binding-unavailable")
        descriptor = adapter.descriptor
        if descriptor.provider_api_version != reference.provider_api_version:
            raise AdapterResolutionError("binding-version-mismatch")
        if descriptor.capability != capability:
            raise AdapterResolutionError("binding-capability-mismatch")
        if operation not in descriptor.operations:
            raise AdapterResolutionError("binding-operation-mismatch")
        return adapter

    def descriptors(self):
        return MappingProxyType({
            key: adapter.descriptor for key, adapter in self._adapters.items()
        })


@dataclass(frozen=True)
class FakeAdapterFault:
    kind: str


class FakeDht22Adapter(CuratedAdapter):
    def __init__(
        self,
        readings: Iterable[dict[str, Any] | FakeAdapterFault] = (),
        *,
        provider_binding_id: str = "nexus.fake.dht22.v1",
        clock: Callable[[], float] = time.monotonic,
        delay_seconds: float = 0.0,
    ):
        self._descriptor = AdapterDescriptorV01(
            provider_binding_id=provider_binding_id,
            provider_api_version="1.0.0",
            capability="sensor:dht22",
            operations=("read",),
        )
        self._readings = deque(readings)
        self._clock = clock
        self._delay_seconds = delay_seconds
        self.calls = 0

    @property
    def descriptor(self) -> AdapterDescriptorV01:
        return self._descriptor

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        if self._delay_seconds:
            await asyncio.sleep(self._delay_seconds)
        if operation != "read" or arguments:
            raise RuntimeError("invalid fake DHT22 invocation")
        item = self._readings.popleft() if self._readings else {
            "temperature": {"value": 25.0, "unit": "Cel"},
            "humidity": {"value": 50.0, "unit": "%RH"},
            "observed_at_monotonic_ms": int(self._clock() * 1_000),
            "sequence": self.calls,
        }
        if isinstance(item, FakeAdapterFault):
            if item.kind == "unavailable":
                raise ConnectionError("fake provider unavailable")
            if item.kind == "timeout":
                raise asyncio.TimeoutError
            if item.kind == "exception":
                raise RuntimeError("fake provider failure")
            if item.kind == "malformed":
                return {"malformed": True}
            if item.kind == "missing":
                return {
                    "temperature": {"value": 25.0, "unit": "Cel"},
                    "observed_at_monotonic_ms": int(self._clock() * 1_000),
                    "sequence": self.calls,
                }
            if item.kind == "non-finite":
                return {
                    "temperature": {"value": float("nan"), "unit": "Cel"},
                    "humidity": {"value": 50.0, "unit": "%RH"},
                    "observed_at_monotonic_ms": int(self._clock() * 1_000),
                    "sequence": self.calls,
                }
            raise RuntimeError("fake provider failure")
        return dict(item)


class FakeLedAdapter(CuratedAdapter):
    def __init__(
        self,
        confirmations: Iterable[bool] = (),
        *,
        provider_binding_id: str = "nexus.fake.led.v1",
        delay_seconds: float = 0.0,
        failure: Exception | None = None,
    ):
        self._descriptor = AdapterDescriptorV01(
            provider_binding_id=provider_binding_id,
            provider_api_version="1.0.0",
            capability="actuator:led",
            operations=("set",),
        )
        self._confirmations = deque(confirmations)
        self._delay_seconds = delay_seconds
        self._failure = failure
        self.commands: list[bool] = []

    @property
    def descriptor(self) -> AdapterDescriptorV01:
        return self._descriptor

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._delay_seconds:
            await asyncio.sleep(self._delay_seconds)
        if self._failure is not None:
            raise self._failure
        if operation != "set" or set(arguments) != {"on"} or not isinstance(arguments["on"], bool):
            raise RuntimeError("invalid fake LED invocation")
        requested = arguments["on"]
        self.commands.append(requested)
        confirmed = self._confirmations.popleft() if self._confirmations else True
        return {"on": requested, "confirmed": confirmed}
