# Minor

#### Changed

- **A group keeps its block's number.** It no longer shifts when an earlier group runs out of lemons; a group with no lemons holds its number for 5 days, or the `grove_number_hold_days` you set under `[tui]`.

#### Added

- **Move a group to another number from the grove.** `[` and `]` in select mode, and the window's Earlier and Later number, trade numbers with a group that has lemons and take a free one otherwise, so a gap can be filled.
