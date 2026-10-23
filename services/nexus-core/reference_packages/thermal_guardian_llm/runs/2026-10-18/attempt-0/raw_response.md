```python
"""Thermal Guardian 0.1.0 backend.

One control cycle reads the DHT22 probe exactly once, compares the reported
temperature with the threshold carried by the operator policy and drives the
status LED with the derived decision. The first failed capability call ends the
cycle immediately: no further broker request is issued, the host keeps
ownership of the safe state and the plugin never claims an actuator state the
host did not confirm.
"""


def plugin_version():
    return "0.1.0"


def response_field(response, key):
    try:
        return response.get(key)
    except Exception:
        return None


def state_object(temperature, humidity, freshness, decision, actuator_state):
    return {
        "temperature": temperature,
        "humidity": humidity,
        "freshness": freshness,
        "decision": decision,
        "actuator_state": actuator_state,
        "version": plugin_version(),
    }


def actuator_state_from_safe_state(safe_state):
    if safe_state == "confirmed" or safe_state == "not-needed":
        return "off"
    return "unknown"


def usable_measurement(field, unit, minimum, maximum):
    if field is None:
        return None
    value = response_field(field, "value")
    if value is None:
        return None
    if response_field(field, "unit") != unit:
        return None
    try:
        inside_range = minimum <= value <= maximum
    except Exception:
        return None
    if inside_range:
        return field
    return None


def degraded_result(response, fallback_code, temperature, humidity, freshness, decision):
    code = response_field(response, "code")
    safe_state = response_field(response, "safe_state")
    if code is None or code == "ok" or code == "completed":
        code = fallback_code
    if safe_state != "confirmed" and safe_state != "not-needed":
        safe_state = "failed"
    return {
        "status": "degraded",
        "code": code,
        "safe_state": safe_state,
        "state": state_object(
            temperature,
            humidity,
            freshness,
            decision,
            actuator_state_from_safe_state(safe_state),
        ),
    }


def led_decision(temperature_value, threshold, comparison):
    try:
        if comparison == "gt":
            return temperature_value > threshold
        if comparison == "lt":
            return temperature_value < threshold
        if comparison == "lte":
            return temperature_value <= threshold
        return temperature_value >= threshold
    except Exception:
        return None


def create_plugin():
    def run_cycle(capability_client, policy):
        try:
            reading = capability_client.call("sensor:dht22", "read", {})
        except Exception:
            reading = None

        if response_field(reading, "status") != "ok":
            return degraded_result(
                reading,
                "provider_exception",
                None,
                None,
                "missing",
                "blocked",
            )

        temperature = None
        humidity = None
        sensor_payload = response_field(reading, "result")
        if sensor_payload is not None:
            temperature = usable_measurement(
                response_field(sensor_payload, "temperature"), "Cel", -40, 80
            )
            humidity = usable_measurement(
                response_field(sensor_payload, "humidity"), "%RH", 0, 100
            )
        if temperature is None or humidity is None:
            return degraded_result(
                reading,
                "invalid_reading",
                None,
                None,
                "missing",
                "blocked",
            )

        turn_on = led_decision(
            response_field(temperature, "value"),
            policy.get("temperature_threshold"),
            policy.get("comparison"),
        )
        if turn_on is None:
            return degraded_result(
                reading,
                "invalid_reading",
                temperature,
                humidity,
                "fresh",
                "blocked",
            )

        decision = "led_off"
        if turn_on:
            decision = "led_on"

        try:
            actuation = capability_client.call("actuator:led", "set", {"on": turn_on})
        except Exception:
            actuation = None

        if response_field(actuation, "status") != "ok":
            return degraded_result(
                actuation,
                "provider_exception",
                temperature,
                humidity,
                "fresh",
                decision,
            )

        reported_on = None
        confirmed = None
        actuation_payload = response_field(actuation, "result")
        if actuation_payload is not None:
            reported_on = response_field(actuation_payload, "on")
            confirmed = response_field(actuation_payload, "confirmed")

        if confirmed != True:
            return degraded_result(
                actuation,
                "actuator_unconfirmed",
                temperature,
                humidity,
                "fresh",
                decision,
            )

        actuator_state = "unknown"
        if reported_on == True:
            actuator_state = "on"
        elif reported_on == False:
            actuator_state = "off"

        if actuator_state == "unknown":
            return degraded_result(
                actuation,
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
            "state": state_object(
                temperature,
                humidity,
                "fresh",
                decision,
                actuator_state,
            ),
        }

    return run_cycle
```