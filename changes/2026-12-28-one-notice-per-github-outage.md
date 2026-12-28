# Minor

#### Changed

- **A flapping GitHub connection is one outage.** A lemon hears "Cannot reach GitHub" once, and once more when the connection has held for 30 minutes across the whole machine, instead of once per flap.
- **A lemon that only links to PRs, or only parents their authors, no longer hears about GitHub outages.** More precisely, a PR subscription that wakes its lemon only for a merge or close doesn't report them.
- **Watching many PRs starts far fewer `gh` processes.** The shared reader re-reads up to 5 changed PRs in one call, and a call GitHub never answers waits for the next minute instead of being retried in ever smaller pieces.
