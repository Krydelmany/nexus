"""Physical Tier 2 adapters (DHT22 + LED) behind the curated boundary.

These wrap real hardware I/O through an **injected backend callable**, so the plugin
contract is byte-for-byte the same as the deterministic fakes in ``adapters.py``:
the plugin only ever sees the JSON envelope, never GPIO, file handles, pins or
credentials. The backend (and its hardware library/pins) is wired by the host — see
``docs/experiments/thermal-guardian-pi-runbook.md``.

Blocking hardware reads are dispatched with ``asyncio.to_thread`` because a DHT22
read can take up to a couple of seconds; blocking the event loop would stall the
whole backend and distort the broker overhead measurement.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

from .adapters import AdapterDescriptorV01, CuratedAdapter

# Backends are host-owned callables: ``read()`` returns ``(temperature_c, humidity_pct)``
# and ``write(on)`` returns the adapter's *confirmation* (not a physical observation).
Dht22ReadBackend = Callable[[], tuple[float, float]]
LedWriteBackend = Callable[[bool], bool]


def _default_clock_ms() -> int:
    return int(time.monotonic() * 1_000)


class PhysicalDht22Adapter(CuratedAdapter):
    """Real DHT22 sensor adapter (capability ``sensor:dht22``, operation ``read``)."""

    def __init__(
        self,
        read: Dht22ReadBackend,
        *,
        provider_binding_id: str = "nexus.pi.dht22.v1",
        clock_ms: Callable[[], int] = _default_clock_ms,
    ):
        self._descriptor = AdapterDescriptorV01(
            provider_binding_id=provider_binding_id,
            provider_api_version="1.0.0",
            capability="sensor:dht22",
            operations=("read",),
        )
        self._read = read
        self._clock_ms = clock_ms
        self._sequence = 0

    @property
    def descriptor(self) -> AdapterDescriptorV01:
        return self._descriptor

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if operation != "read" or arguments:
            raise RuntimeError("invalid DHT22 invocation")
        temperature, humidity = await asyncio.to_thread(self._read)
        self._sequence += 1
        return {
            "temperature": {"value": temperature, "unit": "Cel"},
            "humidity": {"value": humidity, "unit": "%RH"},
            "observed_at_monotonic_ms": self._clock_ms(),
            "sequence": self._sequence,
        }


class PhysicalLedAdapter(CuratedAdapter):
    """Real LED adapter (capability ``actuator:led``, operation ``set``).

    ``confirmed`` is the adapter's acknowledgement that the write was issued — it is
    not an independent physical observation of the LED. Keep the three facts separate:
    ``led_commanded`` (request), ``confirmed`` (adapter ack) and any external
    observation.
    """

    def __init__(
        self,
        write: LedWriteBackend,
        *,
        provider_binding_id: str = "nexus.pi.led.v1",
    ):
        self._descriptor = AdapterDescriptorV01(
            provider_binding_id=provider_binding_id,
            provider_api_version="1.0.0",
            capability="actuator:led",
            operations=("set",),
        )
        self._write = write
        self.commands: list[bool] = []

    @property
    def descriptor(self) -> AdapterDescriptorV01:
        return self._descriptor

    async def invoke(self, operation: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if operation != "set" or set(arguments) != {"on"} or not isinstance(arguments["on"], bool):
            raise RuntimeError("invalid LED invocation")
        requested = arguments["on"]
        self.commands.append(requested)
        confirmed = bool(await asyncio.to_thread(self._write, requested))
        return {"on": requested, "confirmed": confirmed}
