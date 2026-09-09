"""Local C4 host: verified snapshots, durable intents and conditional rollback.

The cooperative file lease spans async effects, never a SQLite transaction.
The broker callback only queues a signal; recovery runs after its session ends.
"""

import asyncio
import time
from uuid import uuid4

from capability_broker import CapabilityBroker
from capability_broker.adapters import AdapterResolutionError
from capability_broker.models import BrokerLimitsV01
from metrics import log_event
from package_runtime import SubprocessPackageRunner

from .authorization import now
from .deployments import (deployment_history, find_deployment, save_deployment,
                          save_violations, violation_count)
from .execution_models import DeploymentRecord, ExecutionTarget
from .gate import PackageLifecycleGate
from .lease import execution_lease
from .models import LifecycleError
from .repository import _ok, _error


async def _settle(awaitable):
    # Keep the lease until safety/recovery finishes, including repeated cancellation.
    task = asyncio.create_task(awaitable)
    while True:
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if task.done():
                return task.result()


class PackageExecutionHost:
    """Trusted local host API, not a plugin tool or network endpoint.

    Call open() before effects. Every cycle revalidates the stored approval and
    executes only its captured backend bytes in the existing subprocess runner.
    """

    def __init__(self, repository, registry, *, clock=time.monotonic,
                 process_limits=None, telemetry_emitter=log_event):
        self.repository = repository
        self.registry = registry
        self._clock = clock
        self._process_limits = process_limits
        self._telemetry_emitter = telemetry_emitter
        self._gate = PackageLifecycleGate(repository)
        self._ready = False
        self._brokers = {}
        self._session = None

    def _tx(self, lease, action, *, transaction=None, operation_id=None):
        result = self.repository._run(action, _lease=lease, transaction=transaction,
                                      _operation_id=operation_id)
        if not self.repository._ready:
            raise LifecycleError(result.code, result.message, unavailable=True)
        return result

    def _deployment(self, lease, package_id):
        return self._tx(lease, lambda conn: _ok("deployment-found", "Deployment selection",
            deployment=find_deployment(conn, package_id))).deployment

    def _all(self, lease):
        return self._tx(lease, lambda conn: _ok("deployments-listed", "Host deployment selections",
            deployments=tuple(find_deployment(conn, row[0]) for row in
                              conn.execute("SELECT package_id FROM deployments ORDER BY package_id"))))

    def _eligible(self, lease, package_id, version, *, expected=None, operation_id=None):
        captured = {}

        def action(conn):
            record = self.repository._find(conn, package_id, version)
            verified, snapshot = self._gate._snapshot(conn, record)
            if verified.status != "ok":
                return verified
            if record.state != "approved":
                return _error("package-not-approved", "Execution requires a current approval", record=record)
            target = ExecutionTarget(package_version=version, artifact_sha256=record.manifest.artifact_sha256,
                                     approval_id=record.approval_id)
            if expected is not None and target != expected:
                return _error("activation-stale", "Selected approval or artifact changed", record=record)
            approval = self.repository._host_record(conn, "approvals", record.approval_id)
            try:
                for key, requirement in approval.grant.plugin_spec.capability_requirements.items():
                    self.registry.resolve(approval.grant.provider_binding.providers[key],
                        capability=requirement.capability, operation=requirement.operation)
            except AdapterResolutionError as exc:
                if exc.code == "binding-unavailable":
                    return _error("provider-unavailable", "Required host provider is unavailable", record=record)
                record = self.repository._transition(conn, record, "quarantined", exc.code)
                return _error(exc.code, "Provider is incompatible with the approved binding", record=record)
            count = violation_count(conn, target.approval_id)
            if count >= BrokerLimitsV01().quarantine_after_violations:
                record = self.repository._transition(conn, record, "quarantined", "runtime-violation-limit")
                return _error("runtime-violation-limit", "Persisted violation limit reached", record=record)
            captured.update(snapshot=snapshot, target=target)
            return _ok("execution-eligible", "Exact bytes, approval and host adapters verified",
                       record=record, approval=approval)

        return self._tx(lease, action, operation_id=operation_id), captured

    def _broker(self, lease, target):
        captured = {}

        def action(conn):
            approval = self.repository._host_record(conn, "approvals", target.approval_id)
            captured["count"] = violation_count(conn, target.approval_id)
            return _ok("grant-found", "Host grant loaded", approval=approval)

        approval = self._tx(lease, action).approval
        cached = self._brokers.get(target.approval_id)
        if cached is None or cached.grant != approval.grant or cached.violation_count != captured["count"]:
            cached = CapabilityBroker(approval.grant, self.registry, clock=self._clock,
                telemetry_emitter=self._telemetry_emitter, quarantine_sink=self._queue_signal,
                initial_violation_count=captured["count"])
            self._brokers[target.approval_id] = cached
        return cached

    def _queue_signal(self, signal):
        session = self._session
        if session is None:
            return
        broker = session["broker"]
        grant = broker.grant
        if (signal.grant_id, signal.package_id, signal.package_version, signal.package_sha256) == (
                grant.grant_id, grant.package_id, grant.package_version, grant.package_sha256):
            session["signals"].setdefault(signal.signal_id, signal)

    async def _safe(self, lease, target):
        if target is None:
            return "not-needed"
        return await self._broker(lease, target).ensure_safe_state()

    def _begin(self, lease, package_id, action, *, event_target=None):
        operation_id = str(uuid4())

        def write(conn):
            current = find_deployment(conn, package_id)
            target = event_target or (
                current.previous if current and action == "rollback" else
                current.active if current else None
            )
            record = DeploymentRecord(package_id=package_id, revision=1 if current is None else current.revision + 1,
                state="recovering", active=current.active if current else None,
                previous=current.previous if current else None, pending_session=operation_id,
                pending_action=action, last_reason=f"{action}-started", updated_at=now())
            save_deployment(conn, record, operation_id=operation_id, event_target=target)
            return _ok("operation-started", "Durable intent stored before effects", deployment=record)
        return self._tx(lease, write, transaction=f"{action}-start",
                        operation_id=operation_id).deployment

    def _finish(self, lease, pending, *, active, previous, state, reason, safe_state,
                signal_ids=(), cycle=None, event_target=None):
        def write(conn):
            current = find_deployment(conn, pending.package_id)
            if current != pending:
                raise LifecycleError("deployment-stale", "Deployment changed during operation", unavailable=True)
            record = DeploymentRecord(package_id=current.package_id, revision=current.revision + 1,
                state=state, active=active, previous=previous, safe_state=safe_state,
                last_reason=reason, updated_at=now())
            save_deployment(conn, record, signal_ids=signal_ids, cycle_code=cycle.code if cycle else None,
                cycle_status=cycle.status if cycle else None,
                cycle_approval_id=pending.active.approval_id if cycle else None,
                violation_count=violation_count(conn, pending.active.approval_id) if cycle else None,
                operation_id=pending.pending_session,
                event_target=event_target or active or pending.active or pending.previous)
            result = _error if cycle and (cycle.status != "ok" or reason != "cycle-completed") else _ok
            return result(reason, "Deployment decision persisted; inspect the cycle result separately",
                          deployment=record, cycle=cycle, safe_state=safe_state)
        return self._tx(lease, write, transaction=pending.pending_action,
                        operation_id=pending.pending_session)

    def _unsafe(self, lease, pending, *, signal_ids=(), cycle=None):
        def write(conn):
            if find_deployment(conn, pending.package_id) != pending:
                raise LifecycleError("deployment-stale", "Deployment changed during safety attempt", unavailable=True)
            record = DeploymentRecord(**{**pending.model_dump(), "revision": pending.revision + 1,
                "safe_state": "failed", "last_reason": "safe-state-unconfirmed", "updated_at": now()})
            save_deployment(conn, record, signal_ids=signal_ids, cycle_code=cycle.code if cycle else None,
                cycle_status=cycle.status if cycle else None,
                cycle_approval_id=pending.active.approval_id if cycle else None,
                violation_count=violation_count(conn, pending.active.approval_id) if cycle else None,
                operation_id=pending.pending_session, event_target=pending.active or pending.previous)
            return _error("safe-state-unconfirmed", "Execution and rollback blocked until safe state is confirmed",
                          deployment=record, safe_state="failed", cycle=cycle)
        return self._tx(lease, write, transaction="safety",
                        operation_id=pending.pending_session)

    def _quarantine(self, lease, package_id, target, reason, *, operation_id=None):
        def write(conn):
            record = self.repository._find(conn, package_id, target.package_version)
            record = self.repository._transition(conn, record, "quarantined", reason)
            return _ok("package-quarantined", "Version blocked; approval history preserved", record=record)
        return self._tx(lease, write, transaction="quarantine", operation_id=operation_id)

    async def _recover_one(self, lease, current, *, interrupted=True, safe_state=None, signal_ids=(), cycle=None):
        was_interrupted_cycle = current.pending_action == "cycle" and interrupted
        pending = current if current.pending_session else self._begin(lease, current.package_id, "recovery")
        if was_interrupted_cycle and current.active is not None:
            self._quarantine(lease, current.package_id, current.active, "session-interrupted",
                             operation_id=pending.pending_session)
        safe_state = safe_state if safe_state == "confirmed" else await self._safe(lease, current.active)
        if safe_state == "failed":
            return self._unsafe(lease, pending, signal_ids=signal_ids, cycle=cycle)
        selected = None
        state, reason = "disabled", "deployment-disabled"
        previous = None
        if current.active is not None and current.pending_action not in {"deactivation", "rollback"}:
            eligible, _ = self._eligible(lease, current.package_id, current.active.package_version, expected=current.active)
            if eligible.status == "ok" or eligible.code == "provider-unavailable":
                selected, previous = current.active, current.previous
                state = "active" if eligible.status == "ok" else "degraded"
                reason = "deployment-recovered" if state == "active" else "provider-unavailable"
        if selected is None and current.previous is not None and current.pending_action != "deactivation":
            eligible, _ = self._eligible(lease, current.package_id, current.previous.package_version, expected=current.previous)
            if eligible.status == "ok":
                selected, state, reason = current.previous, "active", "deployment-rolled-back"
        return self._finish(lease, pending, active=selected, previous=previous, state=state,
                            reason=reason, safe_state=safe_state, signal_ids=signal_ids, cycle=cycle,
                            event_target=selected or current.active or current.previous)

    async def _reconcile(self, lease, *, boot=False):
        reconciled = self._tx(lease, self.repository._reconcile)
        if reconciled.status != "ok":
            self._ready = False
            return reconciled
        for deployment in self._all(lease).deployments:
            needs_recovery = bool(deployment.pending_session) or (boot and deployment.active is not None)
            if deployment.active is not None and not needs_recovery:
                eligible, _ = self._eligible(lease, deployment.package_id, deployment.active.package_version,
                                              expected=deployment.active)
                needs_recovery = eligible.status != "ok" or deployment.state == "degraded"
            if needs_recovery:
                recovered = await self._recover_one(lease, deployment)
                if recovered.status != "ok":
                    return recovered
        return self._all(lease)

    async def _operate(self, action, *, opening=False):
        if ((not opening and not self._ready)
                or (not self.repository._ready and not self._brokers)):
            return _error("execution-host-unavailable", "Open and reconcile the execution host before use")
        try:
            with execution_lease(self.repository.root, exclusive=True) as lease:
                try:
                    if not self.repository._ready:
                        self._ready = False
                        for broker in self._brokers.values():
                            await _settle(broker.ensure_safe_state())
                        return _error("execution-host-unavailable", "Repository unavailable; reopen before execution")
                    reconciled = await self._reconcile(lease, boot=opening)
                    if reconciled.status != "ok":
                        return reconciled
                    self._ready = True
                    return await action(lease)
                except asyncio.CancelledError:
                    self._session = None
                    recovered = await _settle(self._reconcile(lease))
                    if recovered.status != "ok":
                        self._ready = False
                    raise
                except Exception as exc:
                    if not isinstance(exc, LifecycleError) or exc.unavailable:
                        self._ready = False
                        for broker in self._brokers.values():
                            await _settle(broker.ensure_safe_state())
                    raise
                finally:
                    self._session = None
        except LifecycleError as exc:
            if exc.unavailable:
                self._ready = False
            return _error(exc.code, exc.message)
        except Exception:
            self._ready = False
            return _error("execution-host-error", "Host operation failed; reopen to reconcile")

    async def open(self):
        async def action(lease):
            return self._all(lease)
        return await self._operate(action, opening=True)

    async def status(self):
        async def action(lease):
            return self._all(lease)
        return await self._operate(action)

    def catalog(self):
        """Observe persisted selections without the effects of status()."""
        from .catalog import read_catalog
        return read_catalog(self.repository, host_available=self._ready and self.repository._ready)

    async def history(self, package_id):
        async def action(lease):
            return self._tx(lease, lambda conn: _ok("deployment-history", "Deployment decisions",
                deployment_events=deployment_history(conn, package_id)))
        return await self._operate(action)

    async def activate(self, package_id, version):
        async def action(lease):
            eligible, captured = self._eligible(lease, package_id, version)
            if eligible.status != "ok":
                return eligible
            target = captured["target"]
            current = self._deployment(lease, package_id)
            if current and current.active == target:
                return _ok("already-active", "Exact version is already selected", deployment=current)
            bindings = {ref.provider_binding_id for _, ref in eligible.approval.grant.provider_binding.providers.items()}
            for other in self._all(lease).deployments:
                if other.package_id != package_id and other.active is not None:
                    grant = self._broker(lease, other.active).grant
                    if bindings.intersection(ref.provider_binding_id for _, ref in grant.provider_binding.providers.items()):
                        return _error("provider-in-use", "Another deployment owns the selected providers")
            pending = self._begin(lease, package_id, "activation", event_target=target)
            safe = await self._safe(lease, pending.active or target)
            if safe == "failed":
                return self._unsafe(lease, pending)
            # Recheck after awaiting an adapter; a previous path check is not authority.
            eligible, _ = self._eligible(lease, package_id, version, expected=target)
            if eligible.status != "ok":
                await self._recover_one(lease, pending, safe_state=safe)
                return eligible
            return self._finish(lease, pending, active=target, previous=pending.active,
                state="active", reason="deployment-activated", safe_state=safe)
        return await self._operate(action)

    async def deactivate(self, package_id):
        async def action(lease):
            current = self._deployment(lease, package_id)
            if current is None or current.active is None:
                return _ok("already-disabled", "No version selected", deployment=current)
            pending = self._begin(lease, package_id, "deactivation")
            safe = await self._safe(lease, pending.active)
            if safe == "failed":
                return self._unsafe(lease, pending)
            return self._finish(lease, pending, active=None, previous=None, state="disabled",
                                reason="deployment-disabled", safe_state=safe,
                                event_target=pending.active)
        return await self._operate(action)

    async def rollback(self, package_id):
        async def action(lease):
            current = self._deployment(lease, package_id)
            if current is None or current.previous is None:
                return _ok("rollback-unavailable", "No unconsumed previous version; selection unchanged", deployment=current)
            pending = self._begin(lease, package_id, "rollback")
            safe = await self._safe(lease, pending.active)
            if safe == "failed":
                return self._unsafe(lease, pending)
            eligible, _ = self._eligible(lease, package_id, pending.previous.package_version, expected=pending.previous)
            target = pending.previous if eligible.status == "ok" else None
            return self._finish(lease, pending, active=target, previous=None,
                state="active" if target else "disabled",
                reason="deployment-rolled-back" if target else "rollback-disabled", safe_state=safe)
        return await self._operate(action)

    async def run_cycle(self, package_id):
        async def action(lease):
            current = self._deployment(lease, package_id)
            if current is None or current.active is None:
                return _error("deployment-not-active", "No approved version is selected", deployment=current)
            eligible, captured = self._eligible(lease, package_id, current.active.package_version, expected=current.active)
            if eligible.status != "ok":
                return eligible
            broker = self._broker(lease, current.active)
            pending = self._begin(lease, package_id, "cycle")
            session = {"broker": broker, "signals": {}, "operation_id": pending.pending_session}
            self._session = session
            self.repository._checkpoint("snapshot-captured")
            runner = SubprocessPackageRunner(broker, package_bytes=captured["snapshot"]["backend.py"],
                                             limits=self._process_limits)
            cycle = await runner.run_cycle(cycle_id=pending.pending_session)
            self._session = None
            self.repository._checkpoint("cycle-returned")

            def observe(conn):
                save_violations(conn, current.active.approval_id, broker.violation_count)
                return _ok("cycle-observed", "Runtime violation count persisted")
            self._tx(lease, observe, transaction="observation",
                     operation_id=pending.pending_session)
            signals = session["signals"]
            if signals or broker.quarantined:
                reason = next(iter(signals.values())).reason_code if signals else "runtime-violation-limit"
                self._quarantine(lease, package_id, current.active, reason,
                                 operation_id=pending.pending_session)
                return await self._recover_one(lease, pending, interrupted=False,
                    safe_state=cycle.safe_state, signal_ids=tuple(signals), cycle=cycle)
            eligible, _ = self._eligible(lease, package_id, current.active.package_version,
                                         expected=current.active, operation_id=pending.pending_session)
            if eligible.status != "ok" and eligible.code != "provider-unavailable":
                return await self._recover_one(lease, pending, interrupted=False, cycle=cycle)
            if cycle.safe_state == "failed":
                return self._unsafe(lease, pending, cycle=cycle)
            return self._finish(lease, pending, active=current.active, previous=current.previous,
                state="active" if cycle.status == "ok" else "degraded", reason="cycle-completed",
                safe_state=cycle.safe_state, cycle=cycle)
        return await self._operate(action)
