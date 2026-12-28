# Minor

#### Changed

- **Watching many PRs starts far fewer `gh` processes.** The shared reader re-reads up to 5 changed PRs in one call, and a call GitHub never answers waits for the next minute instead of being retried in ever smaller pieces.
