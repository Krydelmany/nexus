Requirement (media-light 0.1.0): a light that shows the media is paused. The LED is
on while the media on the Nexus screen is paused, until it plays again.

- The plugin has no buttons. The host sends {"type": "media", "status": <status>}
  when the media status changes, and once when the plugin starts with the status
  at that moment. The status is "playing", "paused" or "none" (no media widget on
  the screen, nothing playing, or the PC disconnected). The same status may arrive
  twice in a row.
- "paused": turn the LED on and set paused = true.
- "playing" or "none": turn the LED off and set paused = false.
- Never ask to be woken: wake_after_ms is always None.
- Every LED change goes through `actuator:led`/`set`. If the host does not answer
  "ok", return an error result instead of claiming a state.
