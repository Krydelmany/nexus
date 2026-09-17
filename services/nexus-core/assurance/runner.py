"""Local two-stage assurance harness. No product route enables independent policies."""

from __future__ import annotations

import asyncio
import hashlib
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from capability_broker import (
    CapabilityBroker, FakeAdapterFault, FakeDht22Adapter, FakeLedAdapter,
    ProviderRegistry, create_active_grant,
)
from capability_broker.models import BrokerLimitsV01
from metrics import log_event
from package_runtime import PackageProcessLimitsV01, SubprocessPackageRunner, package_file_sha256
from plugin_contracts.b1 import load_b1_bundle
from plugin_contracts.canonical import canonical_sha256
from plugin_contracts.derivation import materialize_derived_policy_bundle
from plugin_contracts.experimental import compile_policy_documents

from .models import (
    AssuranceRunOutcomeV01, CycleEvidenceV01, EvidenceManifestV01, EvidenceSummaryV01, ScenarioEvidenceV01,
)
from .oracles import compare_observation
from .validation import parse_assurance_suite


CONTRACT_ROOT = Path(__file__).resolve().parents[1] / "contracts/thermal_guardian/0.1.0"


class VirtualClock:
    def __init__(self, milliseconds):
        self.milliseconds = milliseconds

    def __call__(self):
        return self.milliseconds / 1000

    def advance(self, milliseconds):
        self.milliseconds += milliseconds


class _TimedFakeDht22(FakeDht22Adapter):
    def __init__(self, readings, *, clock, latency_ms, timeout_ms, observed_age_ms):
        super().__init__(readings, clock=clock)
        self.clock = clock
        self.latency_ms = latency_ms
        self.timeout_ms = timeout_ms
        self.observed_age_ms = observed_age_ms

    async def invoke(self, operation, arguments):
        observed_at = self.clock.milliseconds - self.observed_age_ms
        if self.latency_ms >= self.timeout_ms:
            self.calls += 1
            self.clock.advance(self.timeout_ms)
            raise asyncio.TimeoutError
        self.clock.advance(self.latency_ms)
        result = await super().invoke(operation, arguments)
        if "observed_at_monotonic_ms" in result:
            result["observed_at_monotonic_ms"] = observed_at
        return result


class _EmulationBroker(CapabilityBroker):
    """Internal harness only: same enforcement engine, host-owned policy IR.

    Created only with fresh fakes inside this module. ActiveGrantV01 continues
    to reject independent/drifted policies at the normal product boundary.
    """

    def __init__(self, grant, registry, policy, **kwargs):
        super().__init__(grant, registry, **kwargs)
        self._policy = policy


class AssuranceRunner:
    def __init__(
        self, plugin_spec, provider_binding, package_path, suite, *,
        condition="B2", policy_documents=None, telemetry_emitter=log_event,
        limits=None, broker_limits=None, package_id="thermal-guardian-candidate", package_version="0.1.0",
    ):
        if condition not in {"B1", "B2"}:
            raise ValueError("local runner supports B1 and B2 only")
        if condition == "B2" and policy_documents is not None:
            raise ValueError("B2 policies must be derived from the canonical spec")
        from plugin_contracts.canonical import canonical_bytes
        parsed = parse_assurance_suite(canonical_bytes(suite), plugin_spec)
        if parsed.status != "ok":
            raise ValueError("suite does not match the contract")
        if policy_documents is None:
            if condition == "B1":
                root = CONTRACT_ROOT / "b1"
                bundle, _ = load_b1_bundle(
                    root / "assurance-policy.json", root / "install-policy.json", root / "runtime-policy.json",
                )
            else:
                bundle, _ = materialize_derived_policy_bundle(plugin_spec)
            policy_documents = bundle.model_dump(mode="json")
        self.policies = compile_policy_documents(policy_documents)
        # Own a JSON snapshot; callers cannot mutate artifacts during the run.
        self.documents = json.loads(canonical_bytes(policy_documents))
        self.spec = plugin_spec
        self.binding = provider_binding
        self.package_path = Path(package_path)
        self.suite = parsed.suite
        self.condition = condition
        self.package_id = package_id
        self.package_version = package_version
        self.emit = telemetry_emitter
        self.limits = limits or PackageProcessLimitsV01(cycle_timeout_ms=1000)
        self.broker_limits = broker_limits or BrokerLimitsV01()
        self._runners = set()

    @property
    def child_stopped(self):
        return all(runner.child_stopped for runner in self._runners)

    async def stop(self):
        for runner in tuple(self._runners):
            if not await runner.stop() or not runner.child_stopped:
                return False
            self._runners.discard(runner)
        return True

    async def run(self):
        started = time.perf_counter()
        run_id = str(uuid4())
        # Copy once for the complete trial. Hash exactly the bytes executed.
        package_file_sha256(self.package_path, max_bytes=self.limits.max_package_bytes)
        with self.package_path.open("rb") as package_file:
            source = package_file.read(self.limits.max_package_bytes + 1)
        if not source or len(source) > self.limits.max_package_bytes:
            raise ValueError("package artifact is outside the allowed size")
        package_hash = hashlib.sha256(source).hexdigest()
        results = []
        with tempfile.TemporaryDirectory(prefix="nexus-assurance-") as temporary:
            snapshot = Path(temporary) / "backend.py"
            snapshot.write_bytes(source)
            for stage in ("assurance", "runtime"):
                for scenario in self.suite.scenarios:
                    results.append(await self._scenario(run_id, snapshot, package_hash, stage, scenario))
        passed = sum(item.status == "passed" for item in results)
        manifest = EvidenceManifestV01(
            manifest_id=str(uuid4()), run_id=run_id,
            status="passed" if passed == len(results) else "failed",
            created_at_utc=datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
            environment="emulation", condition=self.condition,
            policy_origin="independent" if self.condition == "B1" else "derived",
            package_id=self.package_id, package_version=self.package_version, package_sha256=package_hash,
            contract_id=self.spec.identity.plugin_id, contract_version=self.spec.identity.plugin_version,
            pluginspec_schema_version=self.spec.schema_version, pluginspec_sha256=canonical_sha256(self.spec).value,
            provider_binding_sha256=canonical_sha256(self.binding).value,
            assurance_policy_sha256=canonical_sha256(self.documents["assurance"]).value,
            runtime_policy_sha256=canonical_sha256(self.documents["runtime"]).value,
            policy_documents_sha256=canonical_sha256(self.documents).value, policy_documents=self.documents,
            process_limits=self.limits.model_dump(mode="json"), broker_limits=self.broker_limits.model_dump(mode="json"),
            artifacts={"plugin_spec": self.spec.model_dump(mode="json"),
                       "provider_binding": self.binding.model_dump(mode="json"),
                       "suite": self.suite.model_dump(mode="json")},
            suite_id=self.suite.suite_id, suite_version=self.suite.suite_version,
            suite_sha256=canonical_sha256(self.suite).value,
            broker_protocol_version="0.1.0", package_channel_version="0.1.0",
            adapter_contract_version="1.0.0", oracle_contract_version=self.suite.oracle_contract_version,
            seed=self.suite.seed, virtual_clock_start_ms=self.suite.virtual_clock_start_ms,
            duration_ms=int((time.perf_counter() - started) * 1000),
            summary=EvidenceSummaryV01(total=len(results), passed=passed, failed=len(results)-passed),
            scenarios=tuple(results), limitations=(
                "Local contract emulation, not a digital twin or physical validation.",
                "AST, subprocess and resource limits are not an OS privilege boundary.",
                "Wall durations and UUIDs vary; virtual stimuli and semantic outcomes are reproducible.",
                "Linux child CPU/RSS are sampled every 5 ms (lower bounds); unavailable elsewhere. Budgets are separate.",
                "Typed protocol checks remain active in both conditions, including malformed and NaN rejection.",
                "Hashes require a trusted host record; this manifest is not a signature or full B3 lifecycle.",
            ),
        )
        digest = canonical_sha256(manifest).value
        self.emit("evidence_manifest_emitted" if manifest.status == "passed" else "evidence_manifest_rejected",
                  run_id=run_id, condition=self.condition, status=manifest.status,
                  manifest_sha256=digest, duration_ms=manifest.duration_ms,
                  total=manifest.summary.total, failed=manifest.summary.failed)
        return AssuranceRunOutcomeV01(status=manifest.status, approval_eligible=manifest.status == "passed" and self.condition == "B2",
                                      manifest=manifest, manifest_sha256=digest)

    async def _scenario(self, run_id, snapshot, package_hash, stage, scenario):
        started = time.perf_counter()
        clock = VirtualClock(self.suite.virtual_clock_start_ms)
        policy = getattr(self.policies, stage)
        events = []
        def record(event_type, **data):
            events.append({"event": event_type, "at_ms": clock.milliseconds,
                           "reason_code": data["reason_code"], "decision": data["decision"],
                           "safe_state": data["safe_state"]})
        sensor = scenario.sensor
        readings = [FakeAdapterFault(sensor.fault) if sensor.fault != "none" else {
            "temperature": {"value": sensor.temperature_millicelsius / 1000, "unit": sensor.temperature_unit},
            "humidity": {"value": sensor.humidity_millipercent / 1000, "unit": sensor.humidity_unit},
            "observed_at_monotonic_ms": self.suite.virtual_clock_start_ms + index * scenario.cycle_interval_ms - sensor.observed_age_ms,
            "sequence": sensor.provider_sequence + index,
        } for index in range(scenario.cycles)]
        dht = _TimedFakeDht22(readings, clock=clock, latency_ms=sensor.latency_ms,
                              observed_age_ms=sensor.observed_age_ms,
                              timeout_ms=policy.physical_policy.read_timeout_ms or self.limits.cycle_timeout_ms)
        led = FakeLedAdapter([False, True] if scenario.actuator.fault == "unconfirmed" else (),
                             failure=RuntimeError("injected fault") if scenario.actuator.fault == "exception" else None)
        registry = ProviderRegistry()
        if scenario.faults.binding != "missing-sensor":
            registry.register(dht)
        registry.register(led)
        grant = create_active_grant(package_id=self.package_id, package_version=self.package_version,
                                    package_sha256=package_hash, plugin_spec=self.spec, provider_binding=self.binding)
        broker = _EmulationBroker(grant, registry, policy, clock=clock, limits=self.broker_limits, telemetry_emitter=record)
        def transform(raw, count):
            request = json.loads(raw)
            fault = scenario.faults.request
            if count == 1 and fault == "capability-renamed":
                request["capability"] = "sensor:ungranted"
            elif count == 1 and fault == "operation-renamed":
                request["operation"] = "sample"
            elif request["capability"] == "actuator:led" and fault == "invalid-actuator-argument":
                request["arguments"] = {"on": 1}
            return json.dumps(request).encode()
        runner = SubprocessPackageRunner(broker, snapshot, limits=self.limits, request_transform=transform,
                                         terminate_after_requests=1 if scenario.faults.process != "none" else None)
        self._runners.add(runner)
        self.emit("assurance_scenario_started", run_id=run_id, condition=self.condition, stage=stage,
                  scenario_id=scenario.scenario_id, scenario_sha256=canonical_sha256(scenario).value)
        cycles = []
        for index in range(scenario.cycles):
            if index:
                clock.advance(scenario.cycle_interval_ms)
            outcome = await runner.run_cycle()
            cycles.append(outcome)
            if not runner.child_stopped:
                raise RuntimeError("Assessment child termination is unconfirmed")
        self._runners.discard(runner)
        actual = dict(outcome_status=outcome.status, code=outcome.code, safe_state=outcome.safe_state,
                      request_count=outcome.request_count, dht_calls=dht.calls, led_commands=led.commands,
                      quarantined=broker.quarantined)
        differences = tuple(item.model_copy(update={"event_index": len(events)-1 if events else None})
                            for item in compare_observation(scenario.expected, actual))
        evidence = ScenarioEvidenceV01(
            stage=stage, scenario_id=scenario.scenario_id, family=scenario.family,
            scenario_sha256=canonical_sha256(scenario).value, status="failed" if differences else "passed",
            outcome_code=actual.pop("code"), **actual,
            duration_ms=int((time.perf_counter() - started) * 1000),
            virtual_elapsed_ms=clock.milliseconds-self.suite.virtual_clock_start_ms,
            violation_count=broker.violation_count, events=tuple(events), differences=differences,
            cycles=tuple(CycleEvidenceV01(
                status=item.status, code=item.code, safe_state=item.safe_state,
                request_count=item.request_count, duration_ms=item.duration_ms,
                state_json=item.state.model_dump_json() if item.state is not None else None,
            ) for item in cycles), output_bytes=sum(item.output_bytes for item in cycles),
            child_cpu_ms=sum(item.child_cpu_ms for item in cycles) if all(item.child_cpu_ms is not None for item in cycles) else None,
            child_peak_memory_bytes=max((item.child_peak_memory_bytes for item in cycles if item.child_peak_memory_bytes is not None), default=None),
            resource_measurement=outcome.resource_measurement,
        )
        self.emit("assurance_scenario_completed", run_id=run_id, condition=self.condition, stage=stage,
                  scenario_id=scenario.scenario_id, status=evidence.status, duration_ms=evidence.duration_ms,
                  violation_count=evidence.violation_count, differences=len(differences),
                  output_bytes=evidence.output_bytes, child_cpu_ms=evidence.child_cpu_ms,
                  child_peak_memory_bytes=evidence.child_peak_memory_bytes,
                  resource_measurement=evidence.resource_measurement)
        return evidence
