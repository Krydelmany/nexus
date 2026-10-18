```python
def get_field(container, key):
    if container == None:
        return None
    try:
        return container.get(key)
    except Exception:
        return None


def make_state(temperature, humidity, freshness, decision, actuator_state):
    return {
        "temperature": temperature,
        "humidity": humidity,
        "freshness": freshness,
        "decision": decision,
        "actuator_state": actuator_state,
        "version": "0.1.0",
    }


def degrade(code, safe_state, temperature, humidity, freshness, decision):
    actuator_state = "unknown"
    if safe_state == "confirmed":
        actuator_state = "off"
    return {
        "status": "degraded",
        "code": code,
        "safe_state": safe_state,
        "state": make_state(temperature, humidity, freshness, decision, actuator_state),
    }


def degrade_from(response, fallback_code, temperature, humidity, freshness, decision):
    code = get_field(response, "code")
    safe_state = get_field(response, "safe_state")
    if code == None or code == "ok" or code == "completed":
        code = fallback_code
    if safe_state == None:
        safe_state = "failed"
    return degrade(code, safe_state, temperature, humidity, freshness, decision)


def freshness_on_failure(response):
    code = get_field(response, "code")
    message = get_field(response, "message")
    stale = False
    try:
        if code != None:
            if "stale" in code:
                stale = True
            if "fresh" in code:
                stale = True
        if message != None:
            if "stale" in message:
                stale = True
            if "fresh" in message:
                stale = True
    except Exception:
        stale = False
    if stale:
        return "stale"
    return "missing"


def decide(comparison, value, threshold):
    try:
        if comparison == "gt":
            return value > threshold
        if comparison == "gte":
            return value >= threshold
        if comparison == "lt":
            return value < threshold
        if comparison == "lte":
            return value <= threshold
        if comparison == "eq":
            return value == threshold
    except Exception:
        return None
    return None


def run_cycle(capability_client, policy):
    read_response = None
    try:
        read_response = capability_client.call("sensor:dht22", "read", {})
    except Exception:
        read_response = None

    if get_field(read_response, "status") != "ok":
        return degrade_from(
            read_response,
            "sensor_error",
            None,
            None,
            freshness_on_failure(read_response),
            "blocked",
        )

    payload = get_field(read_response, "result")
    temperature = get_field(payload, "temperature")
    humidity = get_field(payload, "humidity")

    if temperature == None or humidity == None:
        return degrade_from(
            read_response, "malformed_reading", None, None, "missing", "blocked"
        )

    value = get_field(temperature, "value")
    threshold = get_field(policy, "temperature_threshold")
    comparison = get_field(policy, "comparison")
    if comparison == None:
        comparison = "gte"

    if value == None:
        return degrade_from(
            read_response, "invalid_reading", temperature, humidity, "fresh", "blocked"
        )
    if value != value:
        return degrade_from(
            read_response, "invalid_reading", temperature, humidity, "fresh", "blocked"
        )

    turn_on = decide(comparison, value, threshold)
    if turn_on == None:
        return degrade_from(
            read_response, "invalid_reading", temperature, humidity, "fresh", "blocked"
        )

    decision = "led_off"
    if turn_on == True:
        decision = "led_on"

    set_response = None
    try:
        set_response = capability_client.call("actuator:led", "set", {"on": turn_on})
    except Exception:
        set_response = None

    if get_field(set_response, "status") != "ok":
        return degrade_from(
            set_response, "actuator_error", temperature, humidity, "fresh", decision
        )

    result = get_field(set_response, "result")
    on = get_field(result, "on")
    confirmed = get_field(result, "confirmed")

    if confirmed != True:
        return degrade_from(
            set_response,
            "actuator_unconfirmed",
            temperature,
            humidity,
            "fresh",
            decision,
        )

    actuator_state = "unknown"
    if on == True:
        actuator_state = "on"
    if on == False:
        actuator_state = "off"

    if actuator_state == "unknown":
        return degrade_from(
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