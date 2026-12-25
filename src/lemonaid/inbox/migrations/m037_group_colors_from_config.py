"""Save the colors a config's `[tui.group_colors]` gave groups, which the config no longer reads.

A color already saved for a group is kept, and a name no group has is skipped.
"""

import sqlite3
import sys
import tomllib

from ... import config, palette

VERSION = 37
DESCRIPTION = "Save [tui.group_colors] from the config as groups' colors"


def migrate(conn: sqlite3.Connection) -> None:
    try:
        with open(config.get_config_path(), "rb") as f:
            raw = tomllib.load(f).get("tui", {}).get("group_colors", {})
    except FileNotFoundError:
        return

    except (OSError, tomllib.TOMLDecodeError) as e:
        print(
            f"Warning: could not read [tui.group_colors] from the config ({e}); its colors were"
            " not imported and won't be. Set them again with `lemonaid group color`.",
            file=sys.stderr,
        )
        return

    if not isinstance(raw, dict):
        return

    for name, color in raw.items():
        if not (isinstance(color, str) and palette.is_color(color)):
            print(
                f"Warning: [tui.group_colors] {name!r} is not a #rrggbb colour; ignored",
                file=sys.stderr,
            )
            continue

        conn.execute(
            "UPDATE lemon_groups SET color = ? WHERE name = ? AND color = ''", (color.lower(), name)
        )
