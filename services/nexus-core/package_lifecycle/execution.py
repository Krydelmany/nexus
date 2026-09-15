"""Local C4 host: verified snapshots, durable intents and conditional rollback.

The cooperative file lease spans async effects, never a SQLite transaction.
The broker callback only queues a signal; recovery runs after its session ends.
"""

import asyncio
import time
from contextlib import ExitStack
from pathlib import Path
from uuid import uuid4

from capability_broker import CapabilityBroker
from capability_broker.adapters import AdapterResolutionError
from capability_broker.models import BrokerLimitsV01
from metrics import log_event
from package_runtime import SubprocessPackageRunner

from .authorization import now
from .commands import (LifecycleAdminRequest, LifecycleCommandRequest, LifecycleCommandResult, LifecycleCommandStore,
                       _error as _command_error, command_response, find_command_by_operation,
                       interrupt_commands, transition_command)
from .deployments import (deployment_history, find_deployment, save_deployment,
                          save_violations, violation_count)
from .execution_models import DeploymentRecord, ExecutionTarget
from .gate import PackageLifecycleGate
from .lease import execution_lease, runtime_owner, validate_lease
from .models import LifecycleError, LifecycleResult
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
        # Resident mode is explicit. Legacy one-shot hosts still reject overlaps.
        self._owner_stack = None
        self._owner_lease = None
        self._resident = False
        self._op_lock = asyncio.Lock()
        self._closed = False
        self._closing = False
        self._close_task = None
        self._current_task = None
        self._runners = set()
        self._commands = LifecycleCommandStore(repository)
        self._command_tasks = {}
        self._assessment_task = None
        self._assessment_runners = set()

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

    def _interrupt_incomplete_commands(self, lease, *, state):
        def write(conn):
            interrupt_commands(conn, state=state)
            return _ok("commands-interrupted", "Incomplete commands will not execute automatically")
        return self._tx(lease, write, transaction="command-recovery")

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

    def _begin(self, lease, package_id, action, *, event_target=None, reason=None,
               operation_id=None):
        operation_id = operation_id or str(uuid4())

        def write(conn):
            command = find_command_by_operation(conn, operation_id)
            if command is not None:
                transition_command(conn, command, "running")
            current = find_deployment(conn, package_id)
            target = event_target or (
                current.previous if current and action == "rollback" else
                current.active if current else None
            )
            record = DeploymentRecord(package_id=package_id, revision=1 if current is None else current.revision + 1,
                state="recovering", active=current.active if current else None,
                previous=current.previous if current else None, pending_session=operation_id,
                pending_action=action, last_reason=reason or f"{action}-started", updated_at=now())
            save_deployment(conn, record, operation_id=operation_id, event_target=target)
            return _ok("operation-started", "Durable intent stored before effects", deployment=record)
        return self._tx(lease, write, transaction=f"{action}-start",
                        operation_id=operation_id).deployment

    def _finish(self, lease, pending, *, active, previous, state, reason, safe_state,
                signal_ids=(), cycle=None, event_target=None, command_state="completed"):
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
            result_factory = _error if cycle and (cycle.status != "ok" or reason != "cycle-completed") else _ok
            result = result_factory(reason, "Deployment decision persisted; inspect the cycle result separately",
                                    deployment=record, cycle=cycle, safe_state=safe_state)
            command = find_command_by_operation(conn, pending.pending_session)
            if command is not None:
                terminal = result if command_state == "completed" else _error(
                    "command-interrupted", "Command did not reach its requested terminal result",
                    deployment=record, safe_state=safe_state)
                transition_command(conn, command, command_state, result=terminal)
            return result
        return self._tx(lease, write, transaction=pending.pending_action,
                        operation_id=pending.pending_session)

    def _unsafe(self, lease, pending, *, signal_ids=(), cycle=None, command_state="completed"):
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
            result = _error("safe-state-unconfirmed", "Execution and rollback blocked until safe state is confirmed",
                            deployment=record, safe_state="failed", cycle=cycle)
            command = find_command_by_operation(conn, pending.pending_session)
            if command is not None:
                terminal = result if command_state == "completed" else _error(
                    "command-interrupted", "Command recovery could not confirm safe state",
                    deployment=record, safe_state="failed")
                transition_command(conn, command, command_state, result=terminal)
            return result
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
            return self._unsafe(lease, pending, signal_ids=signal_ids, cycle=cycle,
                                command_state="interrupted")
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
                            event_target=selected or current.active or current.previous,
                            command_state="interrupted")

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
        if boot:
            interrupted = self._interrupt_incomplete_commands(lease, state="running")
            if interrupted.status != "ok":
                return interrupted
            interrupted = self._interrupt_incomplete_commands(lease, state="accepted")
            if interrupted.status != "ok":
                return interrupted
        return self._all(lease)

    async def _operate(self, action, *, opening=False):
        if self._closing or self._closed:
            return _error("runtime-owner-closed", "Runtime owner is stopping or closed")
        if not self._resident and self._op_lock.locked():
            return _error("lifecycle-busy", "Another lifecycle operation owns this host")
        try:
            async with self._op_lock:
                # A queued operation must recheck after close/startup wins the lock.
                if self._closing or self._closed:
                    return _error("runtime-owner-closed", "Runtime owner is stopping or closed")
                if ((not opening and not self._ready)
                        or (not self.repository._ready and not self._brokers)):
                    return _error("execution-host-unavailable", "Open and reconcile the execution host before use")
                if any(not runner.child_stopped for runner in self._runners):
                    self._ready = False
                    return _error("runtime-child-unconfirmed", "Prior candidate termination is not confirmed")
                self._current_task = asyncio.current_task()
                try:
                    if self._resident:
                        if self._owner_lease is None:
                            return _error("execution-host-unavailable", "Acquire runtime ownership before use")
                        validate_lease(self._owner_lease, self.repository.root)
                        return await self._operate_with(self._owner_lease, action, opening=opening)
                    with execution_lease(self.repository.root, exclusive=True) as lease:
                        return await self._operate_with(lease, action, opening=opening)
                finally:
                    self._current_task = None
        except LifecycleError as exc:
            if exc.unavailable:
                self._ready = False
            return _error(exc.code, exc.message)
        except (OSError, ValueError):
            self._ready = False
            return _error("execution-host-error", "Host operation failed; reopen to reconcile")

    async def _operate_with(self, lease, action, *, opening=False):
        if ((not opening and not self._ready)
                or (not self.repository._ready and not self._brokers)):
            return _error("execution-host-unavailable", "Open and reconcile the execution host before use")
        try:
            try:
                if not self.repository._ready:
                    self._ready = False
                    for broker in self._brokers.values():
                        await _settle(broker.ensure_safe_state())
                    return _error("execution-host-unavailable", "Repository unavailable; reopen before execution")
                reconciled = await self._reconcile(lease, boot=opening)
                if reconciled.status != "ok":
                    return reconciled
                self._ready = not self._closing
                return await action(lease)
            except asyncio.CancelledError:
                self._session = None
                if any(not runner.child_stopped for runner in self._runners):
                    self._ready = False
                    for broker in self._brokers.values():
                        await _settle(broker.ensure_safe_state())
                else:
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

    async def acquire(self):
        """Become the resident runtime owner for the repository root.

        Holds the exclusive execution lock for this host's whole life, including
        between cycles, then initializes and recovers under that lease. Repeated
        acquire is observational; a successfully closed host is terminal.
        """
        if self._closing or self._closed:
            return _error("runtime-owner-closed", "Runtime owner is stopping or closed")
        self._resident = True
        async with self._op_lock:
            if self._closing or self._closed:
                return _error("runtime-owner-closed", "Runtime owner is stopping or closed")
            stack = ExitStack()
            keep = False
            try:
                if self._owner_lease is not None:
                    validate_lease(self._owner_lease, self.repository.root)
                    if not self._ready:
                        return _error("execution-host-unavailable", "Owned host requires safe close before replacement")
                    return _ok("runtime-owner-active", "This host already governs the repository",
                               deployments=self._all(self._owner_lease).deployments)
                lease = stack.enter_context(runtime_owner(self.repository.root))
                self._owner_stack, self._owner_lease = stack, lease
                opened = self.repository._run(self.repository._reconcile, opening=True, _lease=lease)
                if opened.status != "ok":
                    return opened

                async def observe(held):
                    return self._all(held)

                result = await self._operate_with(lease, observe, opening=True)
                if result.status != "ok":
                    return result
                keep = True
                if self._closing:
                    self._ready = False
                    return _error("runtime-owner-closed", "Runtime owner is stopping")
                return _ok("runtime-owner-acquired", "This host governs the repository until close",
                           deployments=result.deployments)
            except LifecycleError as exc:
                return _error(exc.code, exc.message)
            except (OSError, ValueError):
                return _error("storage-error", "Runtime ownership storage is unavailable")
            finally:
                if not keep:
                    stack.close()
                    if self._owner_stack is stack:
                        self._owner_stack = self._owner_lease = None
                        self._ready = False

    async def close(self):
        """Release runtime ownership without changing any selection or approval.

        Drain the current operation instead of marking graceful shutdown as a
        cancelled/abusive cycle. Shield one shared cleanup task from callers'
        cancellation. Failure retains ownership; explicit close retries cleanup.
        """
        if not self._resident:
            return _ok("runtime-owner-absent", "This host holds no runtime ownership")
        if self._current_task is asyncio.current_task():
            return _error("runtime-owner-reentrant-close", "Close cannot await its own active operation")
        self._closing = True
        self._ready = False
        if self._close_task is None or (self._close_task.done() and not self._closed):
            self._close_task = asyncio.create_task(self._close_owner())
        task = self._close_task

        async def wait():
            return await asyncio.shield(task)

        return await _settle(wait())

    async def _close_owner(self):
        # The harness runs without the operation lock; stop it before acquiring
        # that lock so its completion callback cannot deadlock shutdown.
        task = self._assessment_task
        if task is not None and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        async with self._op_lock:
            lease = self._owner_lease
            if lease is None:
                self._closed = True
                return _ok("runtime-owner-absent", "No runtime ownership remains")
            try:
                validate_lease(lease, self.repository.root)
                for runner in tuple(self._assessment_runners):
                    if not await runner.stop() or not runner.child_stopped:
                        await self._safe_cached_brokers(lease)
                        return _error("runtime-child-unconfirmed", "Assessment termination is unconfirmed; ownership retained")
                    self._assessment_runners.discard(runner)
                for runner in tuple(self._runners):
                    if not await runner.stop() or not runner.child_stopped:
                        for broker in self._brokers.values():
                            await _settle(broker.ensure_safe_state())
                        return _error("runtime-child-unconfirmed", "Candidate termination is unconfirmed; ownership retained")
                    self._runners.discard(runner)
                if not self.repository._ready:
                    reopened = self.repository._run(self.repository._reconcile, opening=True, _lease=lease)
                    if reopened.status != "ok":
                        fallback = await self._safe_cached_brokers(lease)
                        return _error(reopened.code, reopened.message + ("" if fallback else "; cached safety unconfirmed"),
                                      safe_state="failed")
                interrupted = self._interrupt_incomplete_commands(lease, state="accepted")
                if interrupted.status != "ok":
                    return interrupted
                for current in self._all(lease).deployments:
                    if current.pending_session:
                        recovered = await self._recover_one(lease, current)
                        if recovered.status != "ok":
                            return recovered
                        current = recovered.deployment
                    if current.active is None:
                        continue
                    pending = self._begin(lease, current.package_id, "recovery", reason="runtime-stop-started")
                    safe = await self._safe(lease, current.active)
                    if safe == "failed":
                        return self._unsafe(lease, pending)
                    finished = self._finish(lease, pending, active=current.active, previous=current.previous,
                        state=current.state, reason="runtime-stopped", safe_state=safe)
                    if finished.status != "ok":
                        return finished
                interrupted = self._interrupt_incomplete_commands(lease, state="running")
                if interrupted.status != "ok":
                    return interrupted
                self._owner_stack.close()
                self._owner_stack = self._owner_lease = None
                self._closed = True
                return _ok("runtime-owner-released", "Ownership released after safe state; selections preserved")
            except LifecycleError as exc:
                fallback = await self._safe_cached_brokers(lease)
                return _error(exc.code, exc.message + ("" if fallback else "; cached safety unconfirmed"), safe_state="failed")
            except Exception:
                fallback = await self._safe_cached_brokers(lease)
                return _error("runtime-owner-close-failed", "Safe close failed; ownership retained for retry"
                              + ("" if fallback else "; cached safety unconfirmed"), safe_state="failed")
            finally:
                self._ready = False

    async def _safe_cached_brokers(self, lease):
        """Storage failure cannot prevent a best-effort stop of known adapters.

        This does not confirm safety for uncached deployments or release the
        owner. The original close error remains visible even when all ACKs pass.
        """
        try:
            validate_lease(lease, self.repository.root)
        except LifecycleError:
            return False
        confirmed = True
        for broker in self._brokers.values():
            try:
                confirmed = (await _settle(broker.ensure_safe_state()) != "failed") and confirmed
            except Exception:
                confirmed = False
        return confirmed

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

    def _complete_command(self, lease, receipt, result, *, state="completed"):
        def write(conn):
            current = find_command_by_operation(conn, receipt.operation_id)
            if current is None:
                raise LifecycleError("command-not-found", "Command receipt disappeared before completion",
                                     unavailable=True)
            transition_command(conn, current, state, result=result)
            return _ok("command-result-stored", "Command result persisted")
        stored = self._tx(lease, write, transaction="command", operation_id=receipt.operation_id)
        return result if stored.status == "ok" else stored

    @staticmethod
    def _command_target(request):
        return ExecutionTarget(package_version=request.target_version,
            artifact_sha256=request.target_artifact_sha256,
            approval_id=request.target_approval_id)

    def _check_command_revision(self, lease, receipt):
        current = self._deployment(lease, receipt.request.package_id)
        revision = 0 if current is None else current.revision
        if revision != receipt.request.expected_deployment_revision:
            result = _error("command-precondition-failed",
                "Deployment revision changed after the command was reviewed", deployment=current)
            return current, self._complete_command(lease, receipt, result)
        return current, None

    async def _activate_action(self, lease, package_id, version, *, command=None):
        expected = None
        if command is not None:
            current, rejected = self._check_command_revision(lease, command)
            if rejected is not None:
                return rejected
            expected = self._command_target(command.request)
        eligible, captured = self._eligible(lease, package_id, version, expected=expected,
                                            operation_id=command.operation_id if command else None)
        if eligible.status != "ok":
            return self._complete_command(lease, command, eligible) if command else eligible
        target = captured["target"]
        current = self._deployment(lease, package_id)
        if current and current.active == target:
            result = _ok("already-active", "Exact version is already selected", deployment=current)
            return self._complete_command(lease, command, result) if command else result
        bindings = {ref.provider_binding_id for _, ref in eligible.approval.grant.provider_binding.providers.items()}
        for other in self._all(lease).deployments:
            if other.package_id != package_id and other.active is not None:
                grant = self._broker(lease, other.active).grant
                if bindings.intersection(ref.provider_binding_id for _, ref in grant.provider_binding.providers.items()):
                    result = _error("provider-in-use", "Another deployment owns the selected providers")
                    return self._complete_command(lease, command, result) if command else result
        pending = self._begin(lease, package_id, "activation", event_target=target,
                              operation_id=command.operation_id if command else None)
        safe = await self._safe(lease, pending.active or target)
        if safe == "failed":
            return self._unsafe(lease, pending)
        eligible, _ = self._eligible(lease, package_id, version, expected=target,
                                     operation_id=command.operation_id if command else None)
        if eligible.status != "ok":
            await self._recover_one(lease, pending, safe_state=safe)
            return eligible
        return self._finish(lease, pending, active=target, previous=pending.active,
            state="active", reason="deployment-activated", safe_state=safe)

    async def _deactivate_action(self, lease, package_id, *, command=None):
        if command is not None:
            current, rejected = self._check_command_revision(lease, command)
            if rejected is not None:
                return rejected
        else:
            current = self._deployment(lease, package_id)
        if current is None or current.active is None:
            result = _ok("already-disabled", "No version selected", deployment=current)
            return self._complete_command(lease, command, result) if command else result
        pending = self._begin(lease, package_id, "deactivation",
                              operation_id=command.operation_id if command else None)
        safe = await self._safe(lease, pending.active)
        if safe == "failed":
            return self._unsafe(lease, pending)
        return self._finish(lease, pending, active=None, previous=None, state="disabled",
                            reason="deployment-disabled", safe_state=safe,
                            event_target=pending.active)

    async def _rollback_action(self, lease, package_id, *, command=None):
        if command is not None:
            current, rejected = self._check_command_revision(lease, command)
            if rejected is not None:
                return rejected
            expected = self._command_target(command.request)
            if current is None or current.previous != expected:
                result = _error("command-precondition-failed",
                    "Rollback target changed after the command was reviewed", deployment=current)
                return self._complete_command(lease, command, result)
            eligible, _ = self._eligible(lease, package_id, expected.package_version,
                                         expected=expected, operation_id=command.operation_id)
            if eligible.status != "ok":
                return self._complete_command(lease, command, eligible)
        else:
            current = self._deployment(lease, package_id)
        if current is None or current.previous is None:
            result = _ok("rollback-unavailable", "No unconsumed previous version; selection unchanged",
                         deployment=current)
            return self._complete_command(lease, command, result) if command else result
        pending = self._begin(lease, package_id, "rollback",
                              operation_id=command.operation_id if command else None)
        safe = await self._safe(lease, pending.active)
        if safe == "failed":
            return self._unsafe(lease, pending)
        eligible, _ = self._eligible(lease, package_id, pending.previous.package_version,
                                     expected=pending.previous,
                                     operation_id=command.operation_id if command else None)
        if eligible.status != "ok" and command is not None:
            await self._recover_one(lease, pending, safe_state=safe)
            return eligible
        target = pending.previous if eligible.status == "ok" else None
        return self._finish(lease, pending, active=target, previous=None,
            state="active" if target else "disabled",
            reason="deployment-rolled-back" if target else "rollback-disabled", safe_state=safe)

    def _execute_version_decision(self, lease, receipt):
        """Commit short human decisions, journal and receipt together, without provider effects."""
        request = receipt.request

        def write(connection):
            current = find_command_by_operation(connection, receipt.operation_id)
            if current != receipt or current.state != "accepted":
                raise LifecycleError("command-receipt-stale", "Command changed before decision", unavailable=True)
            connection.execute("SAVEPOINT version_decision")
            try:
                if request.command == "approve":
                    # The peer UID authenticates the decision. The CLI reviewer label
                    # remains in the persisted request, not an authenticated identity.
                    result = self._gate._approve(connection, request.package_id, request.target_version,
                        reviewer=f"uid-{receipt.caller_uid}", review_sha256=request.review_sha256,
                        expected_revision=request.expected_package_revision)
                else:
                    result = self.repository._retire(connection, request.package_id, request.target_version,
                        expected_revision=request.expected_package_revision)
            except LifecycleError as exc:
                if exc.unavailable:
                    raise
                connection.execute("ROLLBACK TO version_decision")
                result = _error(exc.code, exc.message)
            connection.execute("RELEASE version_decision")
            # PackageRecord supplies version, artifact hash and approval ID for an
            # exact later activation. Never copy the grant or full review into a receipt.
            terminal = LifecycleResult(status=result.status, code=result.code, message=result.message,
                record=result.record, verification_codes=result.verification_codes)
            transition_command(connection, current, "completed", result=terminal)
            return terminal

        return self._tx(lease, write, transaction="approval" if request.command == "approve" else "retirement",
                        operation_id=receipt.operation_id)

    async def _execute_command_receipt(self, lease, receipt):
        request = receipt.request
        if isinstance(request, LifecycleAdminRequest):
            if request.command in {"approve", "retire"}:
                return self._execute_version_decision(lease, receipt)
            if request.command == "stage":
                result = self.repository.stage(Path(request.source_path), package_id=request.package_id,
                    package_version=request.target_version,
                    expected_artifact_sha256=request.source_artifact_sha256, expected_absent=True,
                    _operation_id=receipt.operation_id, _lease=lease)
            elif request.command == "assess":
                result = await self._gate.assess(request.package_id, request.target_version,
                    expected_revision=request.expected_package_revision,
                    _operation_id=receipt.operation_id, _lease=lease)
            else:
                result = _error("command-not-supported", "This online administration command is not available")
            # Keep receipts bounded; authoritative records/evidence remain in the repository.
            terminal = LifecycleResult(status=result.status, code=result.code, message=result.message)
            return self._complete_command(lease, receipt, terminal)
        if request.command == "activate":
            return await self._activate_action(lease, request.package_id, request.target_version,
                                               command=receipt)
        if request.command == "deactivate":
            return await self._deactivate_action(lease, request.package_id, command=receipt)
        return await self._rollback_action(lease, request.package_id, command=receipt)

    async def _run_command(self, receipt):
        async def action(lease):
            current = self._commands.by_operation(receipt.operation_id, _lease=lease)
            if current.status != "ok" or current.receipt.state != "accepted":
                return _error("command-state-invalid", "Command is not available for execution")
            return await self._execute_command_receipt(lease, current.receipt)

        operation = await self._operate(action)
        if operation.code == "runtime-owner-closed" and self._close_task is not None:
            await asyncio.shield(self._close_task)
        observed = self._commands.by_operation(receipt.operation_id, _lease=self._owner_lease)
        if observed.status != "ok" or observed.receipt is None:
            return observed
        if (observed.status == "ok" and observed.receipt.state == "running"
                and self._ready and not self._closing):
            async def reconcile_only(lease):
                return _ok("command-reconciled", "Incomplete command reconciled")
            await self._operate(reconcile_only)
            observed = self._commands.by_operation(receipt.operation_id, _lease=self._owner_lease)
        elif (operation.status == "error" and observed.receipt.state == "accepted"
                and self._owner_lease is not None and self._ready and not self._closing):
            interrupted = _error("command-interrupted", "Command execution stopped before durable intent")
            self._complete_command(self._owner_lease, observed.receipt, interrupted, state="interrupted")
            observed = self._commands.by_operation(receipt.operation_id, _lease=self._owner_lease)
        return observed if observed.status != "ok" else command_response(observed.receipt)

    async def _run_assessment(self, receipt):
        """Serialize the durable boundaries, allowing control during the harness."""
        async def transact(action, phase):
            async def operate(lease):
                def write(connection):
                    current = find_command_by_operation(connection, receipt.operation_id)
                    expected = "accepted" if phase == "prepare" else "running"
                    if current is None or current.state != expected:
                        return _error("command-state-invalid", "Assessment command changed")
                    result = action(connection)
                    if phase == "prepare" and result.status == "ok":
                        transition_command(connection, current, "running")
                    else:
                        terminal = LifecycleResult(status=result.status, code=result.code, message=result.message)
                        transition_command(connection, current, "completed", result=terminal)
                    return result
                return self._tx(lease, write, transaction="assessment-start" if phase == "prepare" else "assessment",
                                operation_id=receipt.operation_id)
            return await self._operate(operate)

        try:
            request = receipt.request
            result = await self._gate.assess(request.package_id, request.target_version,
                expected_revision=request.expected_package_revision, _operation_id=receipt.operation_id,
                _lease=self._owner_lease, _transact=transact, _observe_runner=self._assessment_runners.add)
            observed = self._commands.by_operation(receipt.operation_id, _lease=self._owner_lease)
            if (observed.status == "ok" and observed.receipt.state in {"accepted", "running"}
                    and self._ready and not self._closing and result.status == "error"):
                self._complete_command(self._owner_lease, observed.receipt,
                    LifecycleResult(status=result.status, code=result.code, message=result.message), state="interrupted")
                observed = self._commands.by_operation(receipt.operation_id, _lease=self._owner_lease)
            return observed if observed.status != "ok" else command_response(observed.receipt)
        finally:
            self._assessment_runners = {runner for runner in self._assessment_runners
                                        if not runner.child_stopped}
            if self._assessment_runners:
                self._ready = False
                async with self._op_lock:
                    if self._owner_lease is not None:
                        await _settle(self._safe_cached_brokers(self._owner_lease))

    async def review_package(self, request):
        """Verify human review material under the resident operation lock."""
        from .filesystem import capture
        from .review import ReviewRequest

        if type(request) is not ReviewRequest or not self._resident or self._owner_lease is None:
            return _error("execution-host-unavailable", "Resident runtime owner is unavailable"), None
        captured = {}

        async def action(lease):
            result = self._gate.review(request.package_id, request.package_version,
                expected_revision=request.expected_package_revision, _lease=lease)
            if result.status == "ok":
                snapshot = capture(self.repository.root / "artifacts" / result.review.artifact_sha256)
                try:
                    captured["source"] = snapshot["backend.py"].decode("utf-8")
                except UnicodeDecodeError:
                    return _error("review-encoding-unsupported", "Online review requires UTF-8 backend source")
            return result

        result = await self._operate(action)
        return result, captured.get("source") if result.status == "ok" else None

    def query_command(self, request_id: str, *, caller_uid: int) -> LifecycleCommandResult:
        """Observe a durable result under the resident lease, without recovery/effects."""
        if not self._resident or self._owner_lease is None:
            return _command_error("execution-host-unavailable", "Resident runtime owner is unavailable")
        observed = self._commands.get(request_id, caller_uid=caller_uid, _lease=self._owner_lease)
        if observed.status != "ok":
            return _command_error(observed.code, observed.message)
        return command_response(observed.receipt)

    async def execute_command(self, request: LifecycleCommandRequest | LifecycleAdminRequest,
                              *, caller_uid: int) -> LifecycleCommandResult:
        """Execute one durable administrative request under resident ownership."""
        if (not self._resident or self._owner_lease is None or not self._ready
                or self._closing or self._closed):
            return _command_error("execution-host-unavailable", "Resident runtime owner is unavailable")
        is_assessment = isinstance(request, LifecycleAdminRequest) and request.command == "assess"
        if is_assessment and self._assessment_task is not None and not self._assessment_task.done():
            existing = self._commands.get(request.request_id, caller_uid=caller_uid, _lease=self._owner_lease)
            if existing.status != "ok" and existing.code != "command-not-found":
                return _command_error(existing.code, existing.message)
            if existing.receipt is None or (existing.receipt.state == "accepted"
                    and existing.receipt.operation_id not in self._command_tasks):
                return _command_error("assessment-busy", "Another host assessment is running; retry later")
        accepted = self._commands.accept(request, caller_uid=caller_uid, _lease=self._owner_lease)
        if accepted.status != "ok" or accepted.receipt is None:
            return accepted
        receipt = accepted.receipt
        if receipt.state in {"completed", "interrupted"}:
            return command_response(receipt)
        task = self._command_tasks.get(receipt.operation_id)
        if task is None:
            if receipt.state == "running":
                return _command_error("command-in-progress", "Command execution belongs to an unresolved session",
                                      receipt=receipt)
            task = asyncio.create_task(self._run_assessment(receipt) if is_assessment else self._run_command(receipt))
            if is_assessment:
                self._assessment_task = task
            self._command_tasks[receipt.operation_id] = task
            task.add_done_callback(lambda done, operation_id=receipt.operation_id:
                                   self._command_tasks.pop(operation_id, None))
        return await asyncio.shield(task)

    async def activate(self, package_id, version):
        async def action(lease):
            return await self._activate_action(lease, package_id, version)
        return await self._operate(action)

    async def deactivate(self, package_id):
        async def action(lease):
            return await self._deactivate_action(lease, package_id)
        return await self._operate(action)

    async def rollback(self, package_id):
        async def action(lease):
            return await self._rollback_action(lease, package_id)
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
            self._runners.add(runner)
            try:
                cycle = await runner.run_cycle(cycle_id=pending.pending_session)
            finally:
                if runner.child_stopped:
                    self._runners.discard(runner)
            if not runner.child_stopped:
                raise LifecycleError("runtime-child-unconfirmed", "Candidate termination is not confirmed", unavailable=True)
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
