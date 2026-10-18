"""Host-side hardware backends for the Pi bench scripts (DHT sensor + LED).

These factories return the plain callables injected into ``PhysicalDht22Adapter`` and
``PhysicalLedAdapter``; the plugin never sees them. Hardware libraries are imported
inside the factories so importing this module (tests, ``--help``) needs no GPIO.

Sensors:

* ``dht11`` — bench stand-in, bit-banged from Python through ``RPi.GPIO`` and the PyPI
  ``dht11`` package (the 2026-09-18 bench path).
* ``dht22`` — the pre-registered study sensor, read through the kernel IIO driver
  (``dtoverlay=dht11,gpiopin=4`` in ``/boot/firmware/config.txt``; the driver decodes
  both DHT11 and DHT22). The kernel times the pulses with interrupts instead of
  Python polling, and no extra Python library is required. The driver caches a
  reading for about 2 s, which matches the DHT22 minimum sampling period.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

SENSORS = ("dht11", "dht22")
# Minimum spacing between physical reads: DHT11 samples at 1 Hz, DHT22 at 0.5 Hz.
MIN_READ_INTERVAL_SECONDS = {"dht11": 1.1, "dht22": 2.1}
IIO_ROOT = Path("/sys/bus/iio/devices")
IIO_DRIVER_PREFIX = "dht11"


def make_dht11_reader(pin: int, retries: int, interval_seconds: float):
    import RPi.GPIO as GPIO
    import dht11

    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)
    sensor = dht11.DHT11(pin=pin)
    stats = {"attempts": 0, "failures": 0, "last_error": None}

    def read():
        for _ in range(retries):
            stats["attempts"] += 1
            result = sensor.read()
            if result.is_valid():
                return float(result.temperature), float(result.humidity)
            stats["failures"] += 1
            stats["last_error"] = f"dht11 error code {getattr(result, 'error_code', None)}"
            time.sleep(interval_seconds)
        raise RuntimeError(
            f"DHT read failed after {retries} attempts (last error {stats['last_error']})"
        )

    return read, stats


def find_dht_iio_device(root: Path = IIO_ROOT) -> Path:
    """Return the IIO device directory created by the ``dht11`` kernel driver."""
    # Entries are ``iio:deviceN`` and ``triggerN``; the driver's ``name`` file identifies the sensor.
    matches = []
    for device in sorted(root.iterdir()) if root.is_dir() else ():
        try:
            name = (device / "name").read_text().strip()
        except OSError:
            continue
        if name.startswith(IIO_DRIVER_PREFIX):
            matches.append(device)
    if not matches:
        raise RuntimeError(
            f"no DHT IIO device under {root}: add 'dtoverlay=dht11,gpiopin=4' to "
            "/boot/firmware/config.txt and reboot"
        )
    if len(matches) > 1:
        raise RuntimeError(
            f"more than one DHT IIO device ({', '.join(m.name for m in matches)}): pass --iio-device"
        )
    return matches[0]


def make_dht_iio_reader(
    retries: int,
    interval_seconds: float,
    *,
    device: Path | None = None,
    root: Path = IIO_ROOT,
    sleep: Callable[[float], None] = time.sleep,
):
    """Reader for the kernel IIO driver: values are milli-degrees Celsius and milli-percent RH."""
    device = device or find_dht_iio_device(root)
    stats = {"attempts": 0, "failures": 0, "last_error": None, "iio_device": str(device)}

    def read():
        for _ in range(retries):
            stats["attempts"] += 1
            try:
                temperature = int((device / "in_temp_input").read_text().strip()) / 1000
                humidity = int((device / "in_humidityrelative_input").read_text().strip()) / 1000
            except (OSError, ValueError) as exc:
                # The driver answers EIO/ETIMEDOUT when the pulse train is incomplete.
                stats["failures"] += 1
                stats["last_error"] = f"{type(exc).__name__}: {exc}"
                sleep(interval_seconds)
                continue
            return temperature, humidity
        raise RuntimeError(
            f"DHT read failed after {retries} attempts (last error {stats['last_error']})"
        )

    return read, stats


def make_dht_reader(
    sensor: str,
    *,
    pin: int,
    retries: int,
    interval_seconds: float,
    iio_device: Path | None = None,
):
    if sensor == "dht11":
        return make_dht11_reader(pin, retries, interval_seconds)
    if sensor == "dht22":
        return make_dht_iio_reader(retries, interval_seconds, device=iio_device)
    raise ValueError(f"unknown sensor {sensor!r}; expected one of {SENSORS}")


def make_led_writer(pin: int):
    import RPi.GPIO as GPIO

    GPIO.setwarnings(False)
    GPIO.setmode(GPIO.BCM)
    GPIO.setup(pin, GPIO.OUT, initial=GPIO.LOW)

    def write(on: bool) -> bool:
        GPIO.output(pin, GPIO.HIGH if on else GPIO.LOW)
        return True

    def cleanup():
        GPIO.output(pin, GPIO.LOW)
        GPIO.cleanup(pin)

    return write, cleanup
