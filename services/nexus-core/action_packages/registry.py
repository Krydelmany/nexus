"""Loaded action packages, their clock and the push to the screens.

The registry owns the only loop that wakes plugins and checks the LED
watchdog, and it calls ``broadcast(snapshot)`` after every change so the
Device can mirror the LED as it happens (a blink lasts 500 ms; polling would
miss it).

The same loop reads the host signals (``sources``, e.g. the media status) and
hands each change to the plugins whose spec listens to it. A plugin that starts
(boot, new version, reset) first receives the current status.

There is one LED, so one plugin drives it at a time (``owner``). The others keep
their card and their approved code but run nothing until a person activates
them; the plugin that had the LED goes to its safe state first. The choice
survives a restart when there is a store.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from functools import cache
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
# Source name -> current status, read on every loop turn (cheap, no I/O).
Sources = dict[str, Callable[[], str]]

logger = logging.getLogger(__name__)


class ActionRegistry:
    def __init__(self, hosts: dict[str, ActionHost], broadcast: Broadcast,
                 led: LedPort | None = None, sources: Sources | None = None,
                 owner: str | None = None, store: ActionCandidateStore | None = None):
        self._hosts = hosts
        self._broadcast = broadcast
        # One port for the one pin, kept across code swaps: the pin belongs to the host.
        self._led = led
        self._sources = sources or {}
        self._statuses: dict[str, str] = {}
        self._store = store
        self.owner = owner if owner in hosts else next(iter(hosts), None)
        for plugin_id, host in hosts.items():
            host.owns_led = plugin_id == self.owner

    @classmethod
    def from_packages(cls, broadcast: Broadcast, store: ActionCandidateStore | None = None,
                      sources: Sources | None = None) -> "ActionRegistry":
        """Human reference packages, replaced by the version a person approved, if any."""
        hosts: dict[str, ActionHost] = {}
        led = make_led()
        for package_dir in REFERENCE_PACKAGES:
            spec, source, sha256 = load_action_package(package_dir)
            hosts[spec.identity.plugin_id] = ActionHost(spec, source, sha256, led)
        for spec, source, approval in (store.installed() if store else []):
            hosts[spec.identity.plugin_id] = ActionHost(
                spec, source, approval["backend_sha256"], led, origin=approval_origin(approval)
            )
        owner = store.led_owner() if store else None
        return cls(hosts, broadcast, led, sources, owner, store)

    @classmethod
    def from_reference_packages(cls, broadcast: Broadcast) -> "ActionRegistry":
        return cls.from_packages(broadcast)

    async def install(self, spec: ActionSpecV01, source: bytes, sha256: str,
                      origin: dict[str, Any] | None = None) -> dict[str, Any]:
        """Swap the running code: the old host goes to its safe state first.

        The LED stays where it was; a plugin installed for the first time gets
        it only when nobody has it (``activate`` hands it over).
        """
        plugin_id = spec.identity.plugin_id
        old = self._hosts.get(plugin_id)
        if old is not None:
            await old.reset()
        host = ActionHost(spec, source, sha256, self._port(), origin=origin)
        if self.owner is None:
            self.owner = plugin_id
        host.owns_led = plugin_id == self.owner
        self._hosts[plugin_id] = host
        if host.owns_led:
            await self._deliver_current(host)
        snapshot = host.snapshot()
        await self._broadcast(snapshot)
        return snapshot

    async def activate(self, plugin_id: str) -> dict[str, Any] | None:
        """Hand the LED to this plugin; the one that had it goes to its safe state first."""
        host = self._hosts.get(plugin_id)
        if host is None:
            return None
        previous = self._hosts.get(self.owner) if self.owner != plugin_id else None
        if previous is not None:
            await previous.release_led()
            await self._broadcast(previous.snapshot())
        self.owner = plugin_id
        if self._store is not None:
            self._store.set_led_owner(plugin_id)
        if not host.owns_led:
            host.owns_led = True
            await self._deliver_current(host)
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

    @staticmethod
    def has_reference(plugin_id: str) -> bool:
        return plugin_id in reference_plugin_ids()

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
        await host.reset()
        if host.owns_led:
            await self._deliver_current(host)
        result = host.snapshot()
        await self._broadcast(result)
        return result

    async def shutdown(self) -> None:
        """Safe state when the Core stops: a real pin keeps its last level otherwise."""
        for host in self._hosts.values():
            await host.reset()

    async def poll_sources(self) -> None:
        for name, read in self._sources.items():
            try:
                status = read()
            except Exception:  # noqa: BLE001 — a bad reader must not stop the LED watchdog
                logger.exception("could not read the %s status", name)
                continue
            if status == self._statuses.get(name):
                continue
            self._statuses[name] = status
            for host in self._hosts.values():
                # A stopped plugin keeps the trace of its fault; reset delivers the status.
                if host.owns_led and name in host.event_sources and host.fault is None:
                    await host.dispatch_event(name, status)
                    await self._broadcast(host.snapshot())

    async def _deliver_current(self, host: ActionHost) -> None:
        for name in host.event_sources:
            if name in self._statuses:
                await host.dispatch_event(name, self._statuses[name])

    async def run(self) -> None:
        while True:
            await self.poll_sources()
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

    def _port(self) -> LedPort:
        if self._led is None:
            self._led = make_led()
        return self._led


@cache
def reference_plugin_ids() -> frozenset[str]:
    return frozenset(load_action_package(path)[0].identity.plugin_id for path in REFERENCE_PACKAGES)


def approval_origin(approval: dict[str, Any]) -> dict[str, Any]:
    return {key: approval.get(key) for key in ("author", "model", "run_id", "approved_at")}
