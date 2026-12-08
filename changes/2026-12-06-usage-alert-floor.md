# Minor

#### Added

- **`[usage] step_min_percent` sets a floor for step alerts.** `lemonaid usage --watch` then gives step alerts only at multiples of `step_percent` at or above it, so `step_percent = 20` with `step_min_percent = 60` alerts at 60, 80 and 100. Pace alerts, and the default of 0, do not change.
