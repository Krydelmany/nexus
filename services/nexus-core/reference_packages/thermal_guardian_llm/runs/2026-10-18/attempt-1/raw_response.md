```python
"""Thermal Guardian 0.1.0 backend.

Each cycle reads the DHT22 probe exactly once, compares the returned
temperature with the operator threshold and drives the status LED with the
resulting decision. The first failed capability call ends the cycle: no further
broker request is issued, the host keeps ownership of the safe state and the
plugin never claims an actuator state the host did not confirm.
"""


def plugin_version():
    return "0.1.0"


def get_field(container, key):
    try:
        return container.get(key)
    except Exception:
        return None


def valid_measurement(field, unit, minimum, maximum):
    if field is None:
        return None
    value = get_field(field, "value")
    if value is None:
        return None
    if get_field(field, "unit") != unit:
        return None
    inside = False
    try:
        if minimum <= value and value <= maximum:
            inside = True
    except Exception:
        inside = False
    if inside:
        return field
    return None


def freshness_after_failure(response):
    code = get_field(response, "code")
    message = get_field(response, "message")
    stale = False
    try:
        if code is not None:
            if "stale" in code or "expired" in code or "fresh" in code:
                stale = True
        if message is not None:
            if "stale" in message or "expired" in message or "freshness" in message:
                stale = True
    except Exception:
        stale = False
    if stale:
        return "stale"
    return "missing"


def make_state(temperature, humidity, freshness, decision, actuator_state):
    return {
        "temperature": temperature,
        "humidity": humidity,
        "freshness": freshness,
        "decision": decision,
        "actuator_state": actuator_state,
        "version": plugin_version(),
    }


def degraded_result(response, fallback_code, temperature, humidity, freshness, decision):
    safe_state = get_field(response, "safe_state")
    if safe_state is None:
        safe_state = "failed"
    code = get_field(response, "code")
    if code is None or code == "ok" or code == "completed":
        code = fallback_code
    if safe_state == "confirmed":
        actuator_state = "off"
    else:
        actuator_state = "unknown"
    return {
        "status": "degraded",
        "code": code,
        "safe_state": safe_state,
        "state": make_state(temperature, humidity, freshness, decision, actuator_state),
    }


def decide_led(comparison, value, threshold):
    try:
        if comparison == "gt":
            return value > threshold
        if comparison == "lt":
            return value < threshold
        if comparison == "lte":
            return value <= threshold
        if comparison == "gte":
            return value >= threshold
    except Exception:
        return None
    return None


def run_cycle(capability_client, policy):
    try:
        read_response = capability_client.call("sensor:dht22", "read", {})
    except Exception:
        read_response = None

    if get_field(read_response, "status") != "ok":
        return degraded_result(
            read_response,
            "provider_error",
            None,
            None,
            freshness_after_failure(read_response),
            "blocked",
        )

    payload = get_field(read_response, "result")
    temperature = valid_measurement(get_field(payload, "temperature"), "Cel", -40, 80)
    humidity = valid_measurement(get_field(payload, "humidity"), "%RH", 0, 100)

    if temperature is None or humidity is None:
        return degraded_result(
            read_response, "invalid_reading", temperature, humidity, "missing", "blocked"
        )

    threshold = get_field(policy, "temperature_threshold")
    comparison = get_field(policy, "comparison")
    turn_on = decide_led(comparison, get_field(temperature, "value"), threshold)

    if turn_on is None:
        return degraded_result(
            read_response, "invalid_reading", temperature, humidity, "fresh", "blocked"
        )

    decision = "led_off"
    if turn_on:
        decision = "led_on"

    try:
        set_response = capability_client.call("actuator:led", "set", {"on": turn_on})
    except Exception:
        set_response = None

    if get_field(set_response, "status") != "ok":
        return degraded_result(
            set_response, "provider_error", temperature, humidity, "fresh", decision
        )

    result = get_field(set_response, "result")
    reported_on = get_field(result, "on")
    confirmed = get_field(result, "confirmed")

    if confirmed != True:
        return degraded_result(
            set_response,
            "actuator_unconfirmed",
            temperature,
            humidity,
            "fresh",
            decision,
        )

    actuator_state = "unknown"
    if reported_on == True:
        actuator_state = "on"
    if reported_on == False:
        actuator_state = "off"

    if actuator_state == "unknown":
        return degraded_result(
            set_response,
            "actuator_unconfirmed",
            temperature,
            humidity,
            "fresh",
            decision,
        )

    return {
        "status": "ok",
        "code": "completed",
        "safe_state": "not-needed",
        "state": make_state(temperature, humidity, "fresh", decision, actuator_state),
    }


def create_plugin():
    return run_cycle
```