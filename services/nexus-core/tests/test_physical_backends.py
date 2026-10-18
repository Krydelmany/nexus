from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from scripts import physical_backends as backends
from scripts.resource_usage import ResourceSampler

CORE_ROOT = Path(__file__).resolve().parents[1]


def _iio_device(root: Path, index: int, name: str, temp: str = "23400", humidity: str = "51700") -> Path:
    device = root / f"iio_device{index}"  # real sysfs uses "iio:deviceN"; ":" is invalid on Windows
    device.mkdir(parents=True)
    (device / "name").write_text(f"{name}\n")
    (device / "in_temp_input").write_text(f"{temp}\n")
    (device / "in_humidityrelative_input").write_text(f"{humidity}\n")
    return device


def test_iio_reader_converts_milli_units(tmp_path):
    _iio_device(tmp_path, 0, "dht11@4")

    read, stats = backends.make_dht_iio_reader(3, 0, root=tmp_path, sleep=lambda _: None)

    assert read() == (23.4, 51.7)
    assert stats["attempts"] == 1
    assert stats["failures"] == 0
    assert stats["iio_device"].endswith("iio_device0")


def test_iio_reader_keeps_negative_dht22_temperatures(tmp_path):
    _iio_device(tmp_path, 0, "dht11@4", temp="-5300")

    read, _ = backends.make_dht_iio_reader(1, 0, root=tmp_path, sleep=lambda _: None)

    assert read()[0] == -5.3


def test_iio_reader_retries_then_raises_with_last_error(tmp_path):
    device = _iio_device(tmp_path, 0, "dht11@4")
    (device / "in_temp_input").unlink()  # the driver answers EIO; a missing file is the closest stand-in
    sleeps = []

    read, stats = backends.make_dht_iio_reader(3, 2.1, root=tmp_path, sleep=sleeps.append)

    with pytest.raises(RuntimeError, match="after 3 attempts"):
        read()
    assert stats["attempts"] == 3
    assert stats["failures"] == 3
    assert "FileNotFoundError" in stats["last_error"]
    assert sleeps == [2.1, 2.1, 2.1]


def test_iio_reader_recovers_after_a_failed_attempt(tmp_path):
    device = _iio_device(tmp_path, 0, "dht11@4")
    (device / "in_temp_input").write_text("garbage\n")

    def fix_then_wait(_seconds):
        (device / "in_temp_input").write_text("24000\n")

    read, stats = backends.make_dht_iio_reader(3, 0, root=tmp_path, sleep=fix_then_wait)

    assert read() == (24.0, 51.7)
    assert stats["attempts"] == 2
    assert stats["failures"] == 1


def test_find_device_ignores_other_iio_devices(tmp_path):
    _iio_device(tmp_path, 0, "mcp3008")
    expected = _iio_device(tmp_path, 1, "dht11@4")

    assert backends.find_dht_iio_device(tmp_path) == expected


def test_find_device_explains_missing_overlay(tmp_path):
    _iio_device(tmp_path, 0, "mcp3008")

    with pytest.raises(RuntimeError, match="dtoverlay=dht11,gpiopin=4"):
        backends.find_dht_iio_device(tmp_path)


def test_find_device_refuses_to_guess_between_two_sensors(tmp_path):
    _iio_device(tmp_path, 0, "dht11@4")
    _iio_device(tmp_path, 1, "dht11@17")

    with pytest.raises(RuntimeError, match="--iio-device"):
        backends.find_dht_iio_device(tmp_path)


def test_explicit_device_skips_autodetection(tmp_path):
    device = _iio_device(tmp_path / "elsewhere", 7, "unexpected-name")

    read, stats = backends.make_dht_iio_reader(1, 0, device=device, root=tmp_path / "missing")

    assert read() == (23.4, 51.7)
    assert stats["iio_device"] == str(device)


def test_make_dht_reader_rejects_unknown_sensor():
    with pytest.raises(ValueError, match="unknown sensor"):
        backends.make_dht_reader("ds18b20", pin=4, retries=1, interval_seconds=0)


def test_dht22_waits_longer_than_dht11_between_reads():
    assert set(backends.MIN_READ_INTERVAL_SECONDS) == set(backends.SENSORS)
    assert backends.MIN_READ_INTERVAL_SECONDS["dht22"] >= 2.0
    assert backends.MIN_READ_INTERVAL_SECONDS["dht11"] >= 1.0


def test_resource_sampler_reports_cpu_and_memory_for_a_short_block():
    with ResourceSampler(0.01) as sampler:
        sum(i * i for i in range(200_000))

    summary = sampler.summary()
    assert summary["samples"] >= 1
    assert summary["wall_seconds"] > 0
    assert summary["process_tree_cpu_seconds"] >= 0
    assert summary["process_tree_rss_mib"]["max"] > 0
    assert 0 <= summary["system_memory_percent"]["max"] <= 100
    assert set(summary["system_cpu_percent"]) == {"mean", "max"}


def test_resource_sampler_rejects_non_positive_interval():
    with pytest.raises(ValueError):
        ResourceSampler(0)


def _run_script(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, *args],
        cwd=CORE_ROOT,
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


@pytest.mark.parametrize(
    "script",
    ["scripts/run_thermal_guardian_physical.py", "scripts/benchmark_physical_adapters.py"],
)
def test_physical_scripts_offer_sensor_choice_without_gpio(script):
    completed = _run_script(script, "--help")

    assert completed.returncode == 0, completed.stderr
    assert "--sensor {dht11,dht22}" in completed.stdout


def test_benchmark_fake_only_includes_resource_usage():
    completed = _run_script(
        "scripts/benchmark_physical_adapters.py", "--fake-only", "--fake-samples", "5"
    )

    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["sensor"] == "dht11"
    assert result["resource_usage"]["fake_adapters"]["samples"] >= 1
    assert result["fake_adapter_latency_ms"]["sensor:dht22.read"]["samples"] == 5
