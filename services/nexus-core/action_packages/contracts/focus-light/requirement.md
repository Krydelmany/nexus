Requirement (focus-light 0.1.0): a "do not disturb" light. The LED tells people
nearby that the user is focused.

- `start_focus` with `minutes` (1 to 60): turn the LED on and start a countdown of
  `minutes * 60` seconds. State: active = true, remaining_s = minutes * 60,
  blinks_left = 0. Ask to be woken in 1000 ms. Pressing it while a focus is already
  running restarts the countdown with the new value.
- While active, on each wake: subtract the real elapsed time from remaining_s. The
  host may wake you late, so use `elapsed_ms` rounded to the nearest second, never
  assume one second per wake. While time remains, keep the LED on and ask to be
  woken in 1000 ms.
- When remaining_s reaches 0: turn the LED off, set active = false and
  remaining_s = 0, then blink 3 times: the LED goes on 500 ms after the end, off at
  1000 ms, on at 1500 ms, off at 2000 ms, on at 2500 ms and off at 3000 ms. Use
  blinks_left to count the remaining LED changes and ask to be woken in 500 ms
  between them. After the last change (LED off) do not ask to be woken again.
- `stop_focus`: at any moment (active, blinking or idle) turn the LED off, set
  active = false, remaining_s = 0, blinks_left = 0 and do not ask to be woken.
- Every LED change goes through `actuator:led`/`set`. If the host does not answer
  "ok", return an error result instead of claiming a state.
