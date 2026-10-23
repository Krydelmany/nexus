"""Human baseline for focus-light@0.1.0.

Runs inside the host subprocess under the package source policy. The host owns
the clock, the LED pin and every limit; this file only decides what to do next.
"""


def set_led(client, on):
    response = client.call("actuator:led", "set", {"on": on})
    return response.get("status") == "ok"


def failed(message):
    return {"status": "error", "message": message}


def done(state, wake_after_ms):
    return {"status": "ok", "state": state, "wake_after_ms": wake_after_ms}


def start_focus(client, params):
    if not set_led(client, True):
        return failed("led did not confirm")
    state = {"active": True, "remaining_s": params["minutes"] * 60, "blinks_left": 0}
    return done(state, 1000)


def stop_focus(client):
    if not set_led(client, False):
        return failed("led did not confirm")
    return done({"active": False, "remaining_s": 0, "blinks_left": 0}, None)


def wake(client, state, elapsed_ms):
    if state["active"]:
        remaining = state["remaining_s"] - (elapsed_ms + 500) // 1000
        if remaining > 0:
            return done({"active": True, "remaining_s": remaining, "blinks_left": 0}, 1000)
        if not set_led(client, False):
            return failed("led did not confirm")
        return done({"active": False, "remaining_s": 0, "blinks_left": 6}, 500)
    if state["blinks_left"] > 0:
        left = state["blinks_left"] - 1
        if not set_led(client, left % 2 == 1):
            return failed("led did not confirm")
        return done({"active": False, "remaining_s": 0, "blinks_left": left}, 500 if left else None)
    return done(state, None)


def handle_event(client, event, state):
    if event["type"] == "action" and event["action_id"] == "start_focus":
        return start_focus(client, event["params"])
    if event["type"] == "action" and event["action_id"] == "stop_focus":
        return stop_focus(client)
    if event["type"] == "wake":
        return wake(client, state, event["elapsed_ms"])
    return failed("unknown event")


def create_plugin():
    return handle_event
