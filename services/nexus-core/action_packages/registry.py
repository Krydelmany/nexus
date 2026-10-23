"""Loaded action packages, their clock and the push to the screens.

The registry owns the only loop that wakes plugins and checks the LED
watchdog, and it calls ``broadcast(snapshot)`` after every change so the
Device can mirror the LED as it happens (a blink lasts 500 ms; polling would
miss it).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .candidates import ActionCandidateStore
from .gpio_led import make_led
from .host import ActionHost, LedPort, load_action_package
from .spec import ActionSpecV01


REFERENCE_PACKAGES = (
    Path(__file__).resolve().parents[1] / "reference_packages" / "focus_light_human",
)
IDLE_POLL_S = 0.25

Broadcast = Callable[[dict[str, Any]], Awaitable[None]]


class ActionRegistry:
    def __init__(self, hosts: dict[str, ActionHost], broadcast: Broadcast,
                 leds: dict[str, LedPort] | None = None):
        self._hosts = hosts
        self._broadcast = broadcast
        # One LED per plugin, kept across code swaps: the pin belongs to the host.
        self._leds = leds if leds is not None else {}

    @classmethod
    def from_packages(cls, broadcast: Broadcast, store: ActionCandidateStore | None = None) -> "ActionRegistry":
        """Human reference packages, replaced by the version a person approved, if any."""
        hosts: dict[str, ActionHost] = {}
        leds: dict[str, LedPort] = {}
        for package_dir in REFERENCE_PACKAGES:
            spec, source, sha256 = load_action_package(package_dir)
            led = _led_for(leds, spec.identity.plugin_id)
            hosts[spec.identity.plugin_id] = ActionHost(spec, source, sha256, led)
        for spec, source, approval in (store.installed() if store else []):
            led = _led_for(leds, spec.identity.plugin_id)
            hosts[spec.identity.plugin_id] = ActionHost(
                spec, source, approval["backend_sha256"], led, origin=approval_origin(approval)
            )
        return cls(hosts, broadcast, leds)

    @classmethod
    def from_reference_packages(cls, broadcast: Broadcast) -> "ActionRegistry":
        return cls.from_packages(broadcast)

    async def install(self, spec: ActionSpecV01, source: bytes, sha256: str,
                      origin: dict[str, Any] | None = None) -> dict[str, Any]:
        """Swap the running code: the old host goes to its safe state first."""
        plugin_id = spec.identity.plugin_id
        old = self._hosts.get(plugin_id)
        if old is not None:
            await old.reset()
        led = _led_for(self._leds, plugin_id)
        host = ActionHost(spec, source, sha256, led, origin=origin)
        self._hosts[plugin_id] = host
        snapshot = host.snapshot()
        await self._broadcast(snapshot)
        return snapshot

    async def install_reference(self, plugin_id: str) -> dict[str, Any] | None:
        for package_dir in REFERENCE_PACKAGES:
            spec, source, sha256 = load_action_package(package_dir)
            if spec.identity.plugin_id == plugin_id:
                return await self.install(spec, source, sha256)
        return None

    def get(self, plugin_id: str) -> ActionHost | None:
        return self._hosts.get(plugin_id)

    def snapshots(self) -> list[dict[str, Any]]:
        return [host.snapshot() for host in self._hosts.values()]

    async def dispatch(self, plugin_id: str, action_id: str, params: dict[str, Any]) -> dict[str, Any] | None:
        host = self._hosts.get(plugin_id)
        if host is None:
            return None
        result = await host.dispatch_action(action_id, params)
        await self._broadcast(host.snapshot())
        return result

    async def reset(self, plugin_id: str) -> dict[str, Any] | None:
        host = self._hosts.get(plugin_id)
        if host is None:
            return None
        result = await host.reset()
        await self._broadcast(result)
        return result

    async def shutdown(self) -> None:
        """Safe state when the Core stops: a real pin keeps its last level otherwise."""
        for host in self._hosts.values():
            await host.reset()

    async def run(self) -> None:
        while True:
            delay = IDLE_POLL_S
            for host in self._hosts.values():
                changed = await host.wake_if_due()
                changed = await host.check_watchdog() or changed
                if changed:
                    await self._broadcast(host.snapshot())
                until_wake = host.seconds_until_wake()
                if until_wake is not None:
                    delay = min(delay, until_wake)
            await asyncio.sleep(delay)


def _led_for(leds: dict[str, LedPort], plugin_id: str) -> LedPort:
    if plugin_id not in leds:
        leds[plugin_id] = make_led()
    return leds[plugin_id]


def approval_origin(approval: dict[str, Any]) -> dict[str, Any]:
    return {key: approval.get(key) for key in ("author", "model", "run_id", "approved_at")}
