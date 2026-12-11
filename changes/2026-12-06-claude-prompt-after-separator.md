# Patch

#### Fixed

- **A Claude lemon gets its first prompt when its launch line has a flag with an optional value.** lemonaid now puts `--` before the prompt on a one-command launch line whose program is `claude` (`lemon start`, `place open`, brief handoff, restore), so such a flag can't take the prompt as its value and leave the lemon at an empty prompt.
