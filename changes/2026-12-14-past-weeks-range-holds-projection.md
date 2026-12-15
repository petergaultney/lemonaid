# Patch

#### Fixed

- **A 7-day window's past-weeks range always contains its typical-week projection.** A week with a day left out as light, such as a holiday, shaped the typical week but not the range, so the range could sit wholly above or below the projection; it now counts in both, with the missing day filled in from the typical week.
