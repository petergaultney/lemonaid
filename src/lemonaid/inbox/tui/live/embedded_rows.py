"""Rows for other groves' lemons, under the group each was put in.

A row's key names no notification, so nothing that changes a lemon here finds one behind it.
"""

import dataclasses
from collections import Counter, abc

from rich.text import Text

from .... import groups
from ....config import TuiConfig
from ....grove.draw import colors
from ....remote_groves.embedded import Embedded, Gone
from ... import order, provider_color, sections
from .. import utils
from ..rows import brief_cards, row_cells

Shown = Embedded | Gone


@dataclasses.dataclass(frozen=True)
class EmbeddedRow:
    key: str
    shown: Shown


def _by_group(
    shown: abc.Iterable[Shown], all_groups: abc.Iterable[groups.store.Group]
) -> dict[int, list[Shown]]:
    ids = {group.uid: group.group_id for group in all_groups}
    found: dict[int, list[Shown]] = {}
    for each in shown:
        if (group_id := ids.get(each.by.group_uid)) is not None:
            found.setdefault(group_id, []).append(each)
    return found


def holding(
    shown: abc.Iterable[Shown], all_groups: abc.Sequence[groups.store.Group]
) -> frozenset[str]:
    """The groups with another grove's lemons in them."""
    ids = _by_group(shown, all_groups)
    return frozenset(group.name for group in all_groups if group.group_id in ids)


def in_no_group(
    shown: abc.Iterable[Shown], all_groups: abc.Iterable[groups.store.Group]
) -> list[Shown]:
    uids = {group.uid for group in all_groups}
    return [each for each in shown if each.by.group_uid not in uids]


def _counted(header: sections.Header, theirs: abc.Sequence[Shown], drawn: int) -> sections.Header:
    """*header* with *theirs* in its tally, and in its statuses while their grove answers."""
    lemons = [each for each in theirs if isinstance(each, Embedded)]
    counts = Counter(dict(header.status_counts))
    for each in lemons:
        lemon = each.found.lemon
        status = lemon.status or ("active" if lemon.working else "idle")
        if each.counts and order.special_status(status):
            counts[status] += 1
    return dataclasses.replace(
        header,
        status_counts=tuple((s, counts[s]) for s in order.band_names() if s in counts),
        visible=header.visible + drawn,
        elsewhere=len(lemons),
    )


def placed(
    entries: abc.Iterable[sections.Header | sections.Row],
    shown: abc.Iterable[Shown],
    all_groups: abc.Iterable[groups.store.Group],
    kept: abc.Container[str],
) -> list[sections.Header | sections.Row | EmbeddedRow]:
    """*entries* with each of *shown* below its group's own rows, unless the group is collapsed
    and its row isn't *kept*. Every group that holds one has its header in *entries*."""
    waiting = _by_group(shown, all_groups)
    result: list[sections.Header | sections.Row | EmbeddedRow] = []
    rows: list[EmbeddedRow] = []
    for entry in entries:
        if isinstance(entry, sections.Header) or sections.row_group_id(entry.key) is None:
            result.extend(rows)
            rows = []
        if isinstance(entry, sections.Header):
            group = entry.group
            theirs = waiting.get(group.group_id, [])
            rows = [
                EmbeddedRow(key, each)
                for each in theirs
                if (key := f"{each.id}@{group.group_id}") in kept or not group.collapsed
            ]
            lemons = sum(isinstance(row.shown, Embedded) for row in rows)
            entry = _counted(entry, theirs, lemons) if theirs else entry
        result.append(entry)
    return [*result, *rows]


def brief(shown: Shown) -> brief_cards.CardBrief | None:
    """What colors its row, as a brief's Status does a local one."""
    if isinstance(shown, Gone):
        return None

    lemon = shown.found.lemon
    return brief_cards.CardBrief(
        lemon.status if shown.counts else "",
        "",
        lemon.updated,
        mid_turn=lemon.working and shown.counts,
    )


def cells(shown: Shown, key: str, gutter: int, tui: TuiConfig) -> list[Text]:
    """Its row, in the columns of a local lemon's, with its grove for a project."""
    slot = utils.jump_gutter(key, False, gutter)
    if isinstance(shown, Gone):
        gone = Text.assemble((shown.said, colors.ALERT))
        return [Text(""), Text(""), Text(""), slot + gone, *(Text("") for _ in range(4))]

    found, lemon = shown.found, shown.found.lemon
    unread = lemon.unread and shown.counts
    name = utils.styled_cell(
        f"{lemon.emoji} {lemon.name}" if lemon.emoji else lemon.name, unread, "name"
    )
    return [
        row_cells.time_cell(lemon.updated, unread, neutral_timing=tui.project_name_colors)
        if lemon.updated
        else Text(""),
        Text("●", style=utils.unread_marker_style()) if unread else Text(""),
        Text(lemon.model, style=provider_color.color(lemon.channel, lemon.provider) or ""),
        Text.assemble(
            slot,
            name,
            utils.styled_cell(f" · {lemon.brief_id}" if lemon.brief_id else "", False, "backend"),
        ),
        utils.styled_cell(lemon.branch, unread, "branch"),
        Text.assemble(
            ("" if shown.counts else "offline ", colors.ALERT), (found.remote.name, "bold")
        ),
        utils.styled_cell(f"{found.block.title} · {found.tree.label}", unread, "message"),
        Text(""),
    ]
