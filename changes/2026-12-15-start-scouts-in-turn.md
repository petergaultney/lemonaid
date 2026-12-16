# Patch

#### Fixed

- **The scout host no longer takes two cores for half a minute after a restart.** Its scouts check for changes two at a time instead of all at once, and settle after two checks instead of polling for several seconds; with about a hundred lemons, changes made while it was down also arrive sooner.
