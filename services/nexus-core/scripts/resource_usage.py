"""CPU and RAM sampling for the Pi bench scripts (H4 overhead evidence).

``ResourceSampler`` wraps a measured block: a daemon thread samples the RSS of this
process plus its live children (the package runs in a subprocess) and the system-wide
CPU and memory usage. CPU time comes from the process counters at the edges of the
block, including reaped children, so short-lived package subprocesses are counted
even when they finish between two samples (``children_*`` is Linux/macOS only).
"""

from __future__ import annotations

import statistics
import threading
import time

import psutil


def _stats(values: list[float]) -> dict | None:
    if not values:
        return None
    return {"mean": round(statistics.fmean(values), 3), "max": round(max(values), 3)}


def _cpu_seconds(process: psutil.Process) -> float:
    times = process.cpu_times()
    return (
        times.user
        + times.system
        + getattr(times, "children_user", 0.0)
        + getattr(times, "children_system", 0.0)
    )


class ResourceSampler:
    def __init__(self, interval_seconds: float = 0.1, process: psutil.Process | None = None):
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive")
        self._interval = interval_seconds
        self._process = process or psutil.Process()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._rss_mib: list[float] = []
        self._system_cpu: list[float] = []
        self._system_memory: list[float] = []
        self._cpu_started = 0.0
        self._cpu_finished = 0.0
        self._wall_started = 0.0
        self._wall_finished = 0.0

    def _sample(self) -> None:
        rss = 0
        for proc in [self._process, *self._process.children(recursive=True)]:
            try:
                rss += proc.memory_info().rss
            except psutil.Error:
                continue  # child exited between listing and reading
        self._rss_mib.append(rss / (1024 * 1024))
        self._system_cpu.append(psutil.cpu_percent(interval=None))
        self._system_memory.append(psutil.virtual_memory().percent)

    def _loop(self) -> None:
        while not self._stop.wait(self._interval):
            self._sample()

    def __enter__(self) -> ResourceSampler:
        psutil.cpu_percent(interval=None)  # prime: the first call has no reference point
        self._wall_started = time.perf_counter()
        self._cpu_started = _cpu_seconds(self._process)
        self._thread = threading.Thread(target=self._loop, name="resource-sampler", daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *exc_info) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join()
        self._sample()  # guarantees one sample even for blocks shorter than the interval
        self._cpu_finished = _cpu_seconds(self._process)
        self._wall_finished = time.perf_counter()

    def summary(self) -> dict:
        wall = self._wall_finished - self._wall_started
        cpu = self._cpu_finished - self._cpu_started
        return {
            "sampler": "psutil",
            "interval_ms": round(self._interval * 1000, 3),
            "samples": len(self._rss_mib),
            "wall_seconds": round(wall, 6),
            "process_tree_cpu_seconds": round(cpu, 6),
            # Share of one core; can exceed 100 on multi-core hosts.
            "process_tree_cpu_percent": round(100 * cpu / wall, 3) if wall > 0 else None,
            "process_tree_rss_mib": _stats(self._rss_mib),
            "system_cpu_percent": _stats(self._system_cpu),
            "system_memory_percent": _stats(self._system_memory),
            "cpu_count": psutil.cpu_count(),
        }
