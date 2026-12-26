# Subscription usage

`lemonaid usage` shows how much of each Claude and Codex subscription limit window is used, and how that compares with the straight line to the window's reset.

```bash
lemonaid usage          # one line per limit window, then exit
lemonaid usage --watch  # block until an alert, print it, and exit
```

On a terminal, two parts of each line are colored, on separate scales.

- **Used, with its pace.** Pace is usage so far divided by the share of the window elapsed, where 1.0 is exactly on pace. The colors are green at 0.85, yellow at 1.05, orange at 1.25 and red at 1.4 by default (set with `pace_color_ratios`), so being exactly on pace is a yellow-green. Past red the color slides to magenta, fully reached at 1.2 times the red ratio (1.68 by default). Cyan and blue are further below green than orange and red are above it, so a window far under its allowance (wasted allowance) reads as blue. The scale is logarithmic, so running at twice the pace and at half the pace are equally far apart. With too little of the window elapsed to judge, it is dim.
- **Projected at reset.** The usage expected at reset if the pace so far continues, on a linear scale from 0 to 100% of the cap: blue at 0, green at 55%, yellow at 75%, orange at 90%. Red means reaching or passing the cap, so anything less says how close the window is expected to come.

`--no-color` or `NO_COLOR` turns color off, and output that isn't a terminal is never colored.

Example line: `codex primary (10080min): 77% used (pace 2.85x), elapsed 27%, projected 285% at reset, runs out Fri 10:04 EDT, resets in 4d 2h (Tue 23:30 EDT)`.

## Typical week

The clock assumes usage is spread evenly through a window. Most people's isn't: a 7-day window that started on Wednesday has a Thursday and Friday of work behind it by Friday evening, but only 33% of its time, so the clock projects running out when the weekend will bring the window back on track. With `weekly_curve = true` in [`[usage]`](config.md#usage), each 7-day window is judged against a typical week instead.

```bash
lemonaid usage --curve  # print each harness's typical week, and how well it predicts your past windows
```

Run `--curve` first: it shows whether your week is regular enough for the typical week to beat the clock, without turning anything on.

- **What changes.** Elapsed becomes the share of a typical week's usage that falls between the window's start and now, and pace, projection, run-out time and alerts follow from it. The summary shows it as `typical-week elapsed 49% (clock 46%)`, and adds `past weeks 105-140%` to the projection (the projection if this window goes the way each past week went) along with the clock's own pace and projection. The five-hour windows keep the clock.
- **Usage view.** The inbox and grove usage tables keep the clock's pace and elapsed, and add `Wk pace`, `Wk elapsed` and `Wk projected` beside them. Below the table, each 7-day window gets a chart from its start to its reset: the path the typical week projects, the clock's straight line, the band the past weeks span from now on, and the 100% line. A phone finds the same figures and charts at the top of the stand's settings page.
- **Where it comes from.** Token counts per API call in Claude Code transcripts (`~/.claude/projects`, or under `CLAUDE_CONFIG_DIR`) and Codex session files (`sessions` and `archived_sessions` under `CODEX_HOME`), weighted by relative API price: cache reads count a tenth of input, and output five times (eight for Codex). Totals per hour are kept in `usage/hourly.json` under the state directory, so the history outlives Claude Code's transcript cleanup. They are rebuilt at most once a day, on the first read after midnight, which takes a few seconds; only transcripts changed since the last build are read again.
- **How it is learned.** 168 hourly weights, Monday 00:00 first, from complete days in the last `curve_weeks` weeks. Each calendar week is scaled by its own mean weekday, so growth from week to week doesn't let the latest week dominate.
- **The past-weeks range.** It runs from the lowest to the highest projection if the rest of this window goes the way one of the past weeks in the typical week did. A week with days left out counts too, with those days filled in from the typical week, so the typical week's own projection is always inside the range.
- **The week before steadies the projection.** Usage so far divided by the typical week's share of it gives the window's level, but early in a window, and over a weekend especially, that share is small, and an unusually busy or idle start would set the level for the whole window. So the 7 days before the window started count as if 30% of a typical week had already been seen at their level. Pace, projection, run-out time, the past-weeks range and the chart all use the blended level from now on. The hourly totals end where the cache was last built, so the hours since are assumed to have run at the blended level. `--curve` reports how far each way of projecting a window's total (the clock, the typical week alone, and with the week before) was from what past windows reached.
- **Light days and weeks are left out.** A week whose total is under a third of the median of the four most recent weeks is left out whole, such as a vacation, or the weeks before you used a harness regularly. A Monday to Friday day under a quarter of its week's median weekday is left out too, such as a holiday. Weekend days are never left out on their own, since a quiet weekend is part of the pattern.
- **Until there is enough history,** at least 14 kept days with every weekday seen, the window keeps the clock.

## Alerts

`--watch` prints one line per alert and exits, so a Claude background Bash task wakes its session once. Rearm it after each wake. To stop it, run `lemonaid watch stop --self usage`; never use `pkill` ([why](watch.md#never-pkill-a-waiter)). It registers as your `usage` waiter only if it has a lemon identity. Without one, it prints that on stderr. Then stop it by its task or pid.

- **A step crossing.** Usage crosses a multiple of `step_percent` (20 by default) in any window, at or above `step_min_percent` (0 by default). The line also gives the elapsed share of the window and either the projected percentage at reset or the projected run-out time. A window seen for the first time, or after it resets, is baselined silently at its current step. A step alerts once per window: a lower reading after a higher one (for example from a different session's older capture) does not re-arm it.
- **Over pace.** Usage divided by the elapsed share of the window projects past `pace_over_percent` (100 by default) at reset. The line says when it would run out and how long before the reset that is. It fires once per window.
- **Back on pace.** After an over-pace alert, the projection falls under `pace_recovered_percent` (90% of `pace_over_percent` by default). It fires once, then over-pace can fire again.

Pace alerts are skipped until `pace_min_elapsed_percent` (5 by default) of the window has passed, or usage has passed `pace_min_used_percent` (also 5 by default). A window already over pace when first seen alerts at once.

Which alerts have fired is kept in `usage/alerted.json` under the state directory, so restarts don't repeat them. Every watcher reads and writes this one record on each poll, so when several run at once, an alert usually fires in only one of them. Two watchers that poll at the same moment can both fire it. Delete it to start over.

Thresholds are set in [`[usage]`](config.md#usage).

## Where the data comes from

- **Codex:** Codex's own `account/rateLimits/read`, which the scout host asks each minute while something shows usage, so a figure can be about a minute old (see [What lemonaid asks Codex](codex.md#what-lemonaid-asks-codex)).
- **Claude:** Claude Code passes `rate_limits` (`five_hour` and `seven_day`) to its statusLine command. `lemonaid-claude-statusline` saves them to `usage/claude-rate-limits.json` under the state directory on every render. This is undocumented Claude Code behavior, seen in 2.1.294. Use `lemonaid-claude-statusline` as the statusLine command, as described in [claude.md](claude.md). A statusLine command that wraps it must pass stdin through unchanged.

Data updates only while a session of that harness is active.
