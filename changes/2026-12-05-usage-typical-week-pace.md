# Minor

#### Added

- **Usage pace can follow your typical week instead of the clock.** With `[usage] weekly_curve = true`, each 7-day window's elapsed share, pace, projection and alerts come from how your usage usually falls across the week, learned from your Claude and Codex transcripts, so a quiet weekend no longer makes Friday look over pace. `lemonaid usage --curve` shows the learned week and how well it would have predicted your past windows, so you can check it before turning it on.
