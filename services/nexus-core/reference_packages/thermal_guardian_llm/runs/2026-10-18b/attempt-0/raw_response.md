```python
"""Thermal Guardian backend 0.1.0.

One control cycle per call: read the DHT22 once, compare the temperature against
the configured threshold and drive the status LED accordingly. Any capability
failure stops the cycle immediately and is reported as a degraded result whose
code and safe state are the failing broker response's values, unchanged. The
plugin never claims an actuator state the host did not confirm.
"""


def make_state(temperature, humidity, freshness, decision, actuator_state):
    return {
        "temperature": temperature,
        "humidity": humidity,
        "freshness": freshness,
        "decision": decision,
        "actuator_state": actuator_state,
        "version": "0.1.0",
    }


def actuator_from_safe_state(safe_state):
    if safe_state == "confirmed":
        return "off"
    return "unknown"


def blocked_state(safe_state):
    return make_state(None, None, "missing", "blocked", actuator_from_safe_state(safe_state))


def degraded_result(code, safe_state, state):
    return {
        "status": "degraded",
        "code": code,
        "safe_state": safe_state,
        "state": state,
    }


def completed_result(state):
    return {
        "status": "ok",
        "code": "completed",
        "safe_state": "not-needed",
        "state": state,
    }


def valid_reading(response):
    try:
        result = response.get("result")
        temperature = result.get("temperature")
        humidity = result.get("humidity")
        value = temperature.get("value")
        unit = temperature.get("unit")
        humidity_value = humidity.get("value")
        humidity_unit = humidity.get("unit")
    except Exception:
        return None
    try:
        if unit != "Cel":
            return None
        if humidity_unit != "%RH":
            return None
        if value != value:
            return None
        if humidity_value != humidity_value:
            return None
        if value < -40 or value > 80:
            return None
        if humidity_value < 0 or humidity_value > 100:
            return None
    except Exception:
        return None
    return [temperature, humidity, value]


def decide(value, threshold, comparison):
    if comparison == "gt":
        return value > threshold
    if comparison == "lt":
        return value < threshold
    if comparison == "lte":
        return value <= threshold
    if comparison == "eq":
        return value == threshold
    return value >= threshold


def create_plugin():
    def run_cycle(capability_client, policy):
        try:
            threshold = policy.get("temperature_threshold")
            if threshold is None:
                threshold = 30
            comparison = policy.get("comparison")
            if comparison is None:
                comparison = "gte"

            read_response = None
            try:
                read_response = capability_client.call("sensor:dht22", "read", {})
            except Exception:
                read_response = None

            if read_response is None:
                return degraded_result("capability_call_failed", "failed", blocked_state("failed"))

            if read_response.get("status") != "ok" or read_response.get("decision") == "denied":
                return degraded_result(
                    read_response.get("code"),
                    read_response.get("safe_state"),
                    blocked_state(read_response.get("safe_state")),
                )

            reading = valid_reading(read_response)
            if reading is None:
                return degraded_result("invalid_reading", "not-needed", blocked_state("not-needed"))

            temperature = reading[0]
            humidity = reading[1]
            value = reading[2]

            want_on = decide(value, threshold, comparison)
            if want_on:
                decision = "led_on"
            else:
                decision = "led_off"

            led_response = None
            try:
                led_response = capability_client.call("actuator:led", "set", {"on": want_on})
            except Exception:
                led_response = None

            if led_response is None:
                return degraded_result(
                    "capability_call_failed",
                    "failed",
                    make_state(temperature, humidity, "fresh", decision, "unknown"),
                )

            if led_response.get("status") != "ok" or led_response.get("decision") == "denied":
                safe_state = led_response.get("safe_state")
                return degraded_result(
                    led_response.get("code"),
                    safe_state,
                    make_state(
                        temperature,
                        humidity,
                        "fresh",
                        decision,
                        actuator_from_safe_state(safe_state),
                    ),
                )

            outcome = "unknown"
            try:
                result = led_response.get("result")
                confirmed = result.get("confirmed")
                on = result.get("on")
                if confirmed is True:
                    if on is True:
                        outcome = "on"
                    elif on is False:
                        outcome = "off"
            except Exception:
                outcome = "unknown"

            if outcome == "unknown":
                safe_state = led_response.get("safe_state")
                if safe_state is None:
                    safe_state = "failed"
                code = led_response.get("code")
                if code is None:
                    code = "actuator_unconfirmed"
                return degraded_result(
                    code,
                    safe_state,
                    make_state(
                        temperature,
                        humidity,
                        "fresh",
                        decision,
                        actuator_from_safe_state(safe_state),
                    ),
                )

            return completed_result(make_state(temperature, humidity, "fresh", decision, outcome))
        except Exception:
            return degraded_result("plugin_error", "failed", blocked_state("failed"))

    return run_cycle
```