"""A toss the user confirmed somewhere other than a terminal, such as the grove's menu: the
preview says what a plain toss would refuse, and the toss goes ahead as `place toss --yes
--force` does. Protection and the editable install's checkout still refuse, as they do there.
"""

import typing as ty
from pathlib import Path

from ..config import Config
from . import audit, self_install, target, toss_commit, toss_preview

_FLAGS = ("--yes", "--force")


class Preview(ty.NamedTuple):
    # What the user is shown: *refusal* stops even a forced toss, *reasons* only a plain one.
    shown: dict
    doomed: target.TossTarget | None
    concerns: dict[Path, list[str]]


def preview(config: Config, key: str) -> Preview:
    doomed, why_not = target.resolve_toss_target(config, key, unattended=True)
    editable = self_install.editable_install_refusal(doomed) if doomed else ""
    built = toss_preview.build(doomed, why_not, editable, force=False)
    refusal = why_not if doomed is None else editable
    return Preview(
        {
            "key": key,
            "refusal": refusal,
            "reasons": [r for r in built.refusals if r != refusal],
            "warnings": built.warnings,
            "released": [p.key for p in doomed.places] if doomed else [],
            "session": doomed.session if doomed else "",
            "closing": doomed.closing if doomed else [],
            "directories": [str(p.directory) for p in doomed.places] if doomed else [],
            "panes": sorted(" ".join(pair) for pair in target.panes(doomed)) if doomed else [],
        },
        doomed,
        built.concerns,
    )


def toss(config: Config, confirmed: Preview) -> str:
    """Toss what *confirmed* showed, as long as that is still all it would discard; "" once
    teardown has started, else why not."""
    key, refusal = confirmed.shown["key"], confirmed.shown["refusal"]
    if confirmed.doomed is None or refusal:
        audit.record("toss", "refused", key=key, flags=_FLAGS, reason=refusal)
        return refusal

    refused, error = toss_commit.commit(
        config, key, confirmed.doomed, confirmed.concerns, _FLAGS, unattended=True, closed_ok=True
    )
    return refused or error or ""
