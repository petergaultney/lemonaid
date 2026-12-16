# Patch

#### Fixed

- **The scout host no longer takes two cores in bursts when many Codex lemons are running.** Each Codex lemon's scout scanned every saved Codex process record for itself, usually all at the same moment; they now share one scan.
