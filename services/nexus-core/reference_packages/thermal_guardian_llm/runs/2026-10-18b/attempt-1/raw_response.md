```python
"""Thermal Guardian backend (plugin 0.1.0).

Runs one control cycle: read the DHT22 once, compare the temperature against the
policy threshold and drive the status LED once. Any capability call that does not
come back ok ends the cycle immediately with a degraded result that reports the
failing response's code and safe state unchanged; the cycle then issues no
follow-up request and never claims an actuator state the host did not confirm.
A degraded cycle always blocks the decision in the reported state.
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


def make_result(status, code, safe_state, state):
    return {
        "status": status,
        "code": code,
        "safe_state": safe_state,
        "state": state,
    }


def actuator_state_from(safe_state):
    if safe_state == "confirmed":
        return "off"
    return "unknown"


def blocked_state(safe_state):
    return make_state(None, None, "missing", "blocked", actuator_state_from(safe_state))


def safe_state_of(response):
    if response is None:
        return "failed"
    try:
        safe_state = response.get("safe_state")
    except Exception:
        return "failed"
    if safe_state == "confirmed":
        return "confirmed"
    if safe_state == "failed":
        return "failed"
    if safe_state == "not-needed":
        return "not-needed"
    return "failed"


def code_of(response, fallback):
    if response is None:
        return fallback
    try:
        code = response.get("code")
    except Exception:
        return fallback
    if code is None:
        return fallback
    if code == "":
        return fallback
    if code == "ok":
        return fallback
    if code == "completed":
        return fallback
    return code


def call_failed(response):
    if response is None:
        return True
    try:
        status = response.get("status")
        decision = response.get("decision")
    except Exception:
        return True
    if status != "ok":
        return True
    if decision == "denied":
        return True
    return False


def validated_reading(response):
    try:
        result = response.get("result")
        temperature = result.get("temperature")
        humidity = result.get("humidity")
        temperature_value = temperature.get("value")
        temperature_unit = temperature.get("unit")
        humidity_value = humidity.get("value")
        humidity_unit = humidity.get("unit")
    except Exception:
        return None
    try:
        if temperature_unit != "Cel":
            return None
        if humidity_unit != "%RH":
            return None
        if temperature_value != temperature_value:
            return None
        if humidity_value != humidity_value:
            return None
        if temperature_value < -40:
            return None
        if temperature_value > 80:
            return None
        if humidity_value < 0:
            return None
        if humidity_value > 100:
            return None
    except Exception:
        return None
    return [temperature, humidity, temperature_value]


def threshold_reached(value, threshold, comparison):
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
            threshold = None
            comparison = None
            try:
                threshold = policy.get("temperature_threshold")
                comparison = policy.get("comparison")
            except Exception:
                threshold = None
                comparison = None
            if threshold is None:
                threshold = 30
            if comparison is None:
                comparison = "gte"

            reading_response = None
            try:
                reading_response = capability_client.call("sensor:dht22", "read", {})
            except Exception:
                reading_response = None

            if call_failed(reading_response):
                safe_state = safe_state_of(reading_response)
                code = code_of(reading_response, "capability_call_failed")
                return make_result(
                    "degraded",
                    code,
                    safe_state,
                    blocked_state(safe_state),
                )

            reading = validated_reading(reading_response)
            if reading is None:
                return make_result(
                    "degraded",
                    "invalid_reading",
                    "not-needed",
                    blocked_state("not-needed"),
                )

            temperature = reading[0]
            humidity = reading[1]
            value = reading[2]

            want_on = threshold_reached(value, threshold, comparison)

            led_response = None
            try:
                led_response = capability_client.call("actuator:led", "set", {"on": want_on})
            except Exception:
                led_response = None

            if call_failed(led_response):
                safe_state = safe_state_of(led_response)
                code = code_of(led_response, "capability_call_failed")
                return make_result(
                    "degraded",
                    code,
                    safe_state,
                    make_state(
                        temperature,
                        humidity,
                        "fresh",
                        "blocked",
                        actuator_state_from(safe_state),
                    ),
                )

            confirmed = False
            applied = None
            try:
                led_result = led_response.get("result")
                confirmed = led_result.get("confirmed") is True
                applied = led_result.get("on")
            except Exception:
                confirmed = False
                applied = None

            if confirmed and applied == want_on:
                if applied is True:
                    return make_result(
                        "ok",
                        "completed",
                        "not-needed",
                        make_state(temperature, humidity, "fresh", "led_on", "on"),
                    )
                return make_result(
                    "ok",
                    "completed",
                    "not-needed",
                    make_state(temperature, humidity, "fresh", "led_off", "off"),
                )

            safe_state = safe_state_of(led_response)
            return make_result(
                "degraded",
                "actuator-unconfirmed",
                safe_state,
                make_state(
                    temperature,
                    humidity,
                    "fresh",
                    "blocked",
                    "unknown",
                ),
            )
        except Exception:
            return make_result(
                "degraded",
                "plugin_error",
                "failed",
                blocked_state("failed"),
            )

    return run_cycle
```