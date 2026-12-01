# Patch

#### Fixed

- **An `[inbox] arrange` arranger now has time to start before lma expects its first answer.** On a slow machine a new arranger could take longer than the 2s answer timeout just to start, so lma stopped it, restarted it and showed "no answer in 2s". A new arranger now gets 10s more for its first answer.
