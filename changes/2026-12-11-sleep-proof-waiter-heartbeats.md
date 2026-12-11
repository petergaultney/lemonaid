# Patch

#### Fixed

- **A waiter that stops polling is reported deaf again, and sleep no longer makes one look deaf.** A waiter's heartbeat now counts only time the computer is awake, so a scout that hangs shows as deaf even while the scout host runs, and waking from sleep no longer stops a waiter that was polling.
