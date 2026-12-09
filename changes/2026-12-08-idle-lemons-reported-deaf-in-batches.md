# Patch

- A lead's watch, the inbox's `deaf` marks and `lemon doctor` no longer call every idle lemon deaf at once when the laptop wakes from sleep or the scout host restarts: a scout the running host serves now counts as listening, as it already did for `lemonaid tell`. A scout that keeps failing is reported with its failure.
- Codex lemons are no longer taken for exited after the computer's time zone changes. Their scouts kept ending and dropping their registrations, which left those lemons deaf until they took another turn.
