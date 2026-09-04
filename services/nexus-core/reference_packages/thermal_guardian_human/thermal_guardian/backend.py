"""Human baseline for thermal-guardian@0.1.0.

This file is the package artifact hashed and executed by the host. It deliberately
uses only the narrow capability client supplied inside the child process.
"""


class ThermalGuardianPlugin:
    version = "0.1.0"

    @staticmethod
    def _blocked_state(response):
        safe_state = response.get("safe_state", "failed")
        actuator_state = "off" if safe_state == "confirmed" else "unknown"
        return {
            "status": "degraded",
            "code": response.get("code", "capability-error"),
            "state": {
                "temperature": None,
                "humidity": None,
                "freshness": "missing",
                "decision": "blocked",
                "actuator_state": actuator_state,
                "version": "0.1.0",
            },
            "safe_state": safe_state,
        }

    def run_cycle(self, capability_client, policy):
        reading_response = capability_client.call("sensor:dht22", "read", {})
        if reading_response.get("status") != "ok":
            return self._blocked_state(reading_response)

        reading = reading_response["result"]
        temperature = reading["temperature"]
        humidity = reading["humidity"]
        led_on = temperature["value"] >= policy["temperature_threshold"]
        actuation_response = capability_client.call(
            "actuator:led",
            "set",
            {"on": led_on},
        )
        if actuation_response.get("status") != "ok":
            blocked = self._blocked_state(actuation_response)
            blocked["state"]["temperature"] = temperature
            blocked["state"]["humidity"] = humidity
            blocked["state"]["freshness"] = "fresh"
            return blocked

        actuator = actuation_response["result"]
        return {
            "status": "ok",
            "code": "completed",
            "state": {
                "temperature": temperature,
                "humidity": humidity,
                "freshness": "fresh",
                "decision": "led_on" if led_on else "led_off",
                "actuator_state": "on" if actuator["on"] else "off",
                "version": self.version,
            },
            "safe_state": "not-needed",
        }


def create_plugin():
    return ThermalGuardianPlugin()
