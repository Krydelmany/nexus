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

from .host import ActionHost, FakeLed, load_action_package


REFERENCE_PACKAGES = (
    Path(__file__).resolve().parents[1] / "reference_packages" / "focus_light_human",
)
IDLE_POLL_S = 0.25

Broadcast = Callable[[dict[str, Any]], Awaitable[None]]


class ActionRegistry:
    def __init__(self, hosts: dict[str, ActionHost], broadcast: Broadcast):
        self._hosts = hosts
        self._broadcast = broadcast

    @classmethod
    def from_reference_packages(cls, broadcast: Broadcast) -> "ActionRegistry":
        # Demo track: the human reference package runs against a simulated LED.
        # Installing through the human approval gate is a later step.
        hosts = {}
        for package_dir in REFERENCE_PACKAGES:
            spec, source, sha256 = load_action_package(package_dir)
            hosts[spec.identity.plugin_id] = ActionHost(spec, source, sha256, FakeLed())
        return cls(hosts, broadcast)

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
