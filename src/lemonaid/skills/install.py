"""Write rendered skills to lemonaid's state directory, and link each harness's skill entry to them.

Claude and Codex both read `<skills dir>/<name>/SKILL.md`. Each harness links to its own
rendered copy, `<rendered root>/<harness>/<name>`, since the text differs per harness. An
entry is lemonaid's when it is a symlink that resolves anywhere under the rendered root,
directly or through another link (Codex's skill links often point into Claude's); it is
repointed to the harness's own copy. Anything else there is someone else's and is left alone.

Any other harness gets a rendered copy and no entry; its own plugin or config points it at
`<rendered root>/<harness>`.
"""

import enum
import os
import pathlib
import typing as ty

from ..front_end.tmux import navigation


class Outcome(enum.Enum):
    LINKED = "linked"
    CURRENT = "already linked"
    REFUSED = "refused"


class Result(ty.NamedTuple):
    harness: str
    entry: pathlib.Path
    outcome: Outcome
    detail: str


def _home_skills(override_var: str, home_var: str, default_home: str) -> pathlib.Path:
    override = os.environ.get(override_var)
    if override:
        return pathlib.Path(override).expanduser()

    return pathlib.Path(os.environ.get(home_var) or pathlib.Path.home() / default_home) / "skills"


def harness_skill_dirs() -> dict[str, pathlib.Path]:
    """Each harness's skills directory. The `LEMONAID_*_SKILLS_DIR` variables move them for tests and the sandbox."""
    return {
        "claude": _home_skills("LEMONAID_CLAUDE_SKILLS_DIR", "CLAUDE_CONFIG_DIR", ".claude"),
        "codex": _home_skills("LEMONAID_CODEX_SKILLS_DIR", "CODEX_HOME", ".codex"),
    }


_MARKER = ".lemonaid-skill"  # in each rendered directory, so a rerun knows it may rewrite it


def rendered_root() -> pathlib.Path:
    return navigation.get_state_path() / "skills"


def default_rendered_dir(harness: str) -> pathlib.Path:
    return rendered_root() / harness


def rendered_harnesses() -> list[str]:
    """The harnesses whose copies a refresh keeps current: Claude and Codex, and any other
    harness once a copy has been installed for it. A directory holding the marker is a
    skill from before per-harness copies, not a harness."""
    others = (
        sorted(
            d.name
            for d in rendered_root().iterdir()
            if d.is_dir() and d.name not in harness_skill_dirs() and not (d / _MARKER).is_file()
        )
        if rendered_root().is_dir()
        else []
    )
    return [*harness_skill_dirs(), *others]


class Unmanaged(Exception):
    pass


def is_rendered(rendered_dir: pathlib.Path, name: str) -> bool:
    return (rendered_dir / name / _MARKER).is_file()


def write_rendered(rendered_dir: pathlib.Path, name: str, text: str) -> pathlib.Path:
    """The skill's rendered directory, holding `text` as its SKILL.md.

    Raises `Unmanaged` if something lemonaid didn't create is already there.
    """
    skill_dir = rendered_dir / name
    if skill_dir.is_symlink() or (skill_dir.exists() and not (skill_dir / _MARKER).is_file()):
        raise Unmanaged(f"{skill_dir} exists and lemonaid didn't create it")

    skill_dir.mkdir(parents=True, exist_ok=True)
    (skill_dir / _MARKER).touch()
    tmp = skill_dir / f".SKILL.md.{os.getpid()}"  # two lma instances may refresh at once
    tmp.write_text(text)
    tmp.replace(skill_dir / "SKILL.md")
    return skill_dir


def _verified(entry: pathlib.Path, text: str) -> bool:
    try:
        return (entry / "SKILL.md").read_text() == text
    except OSError:
        return False


def link(
    harness: str, entry: pathlib.Path, skill_dir: pathlib.Path, text: str, root: pathlib.Path
) -> Result:
    """Point `entry` at `skill_dir`, unless something lemonaid didn't create is already there.

    A symlink that already resolves under `root` is lemonaid's and is repointed.
    """
    if entry.is_symlink() and entry.resolve().is_relative_to(root.resolve()):
        outcome = Outcome.CURRENT
        if entry.resolve() != skill_dir.resolve():
            entry.unlink()
            entry.symlink_to(skill_dir)
            outcome = Outcome.LINKED

        return (
            Result(harness, entry, outcome, "")
            if _verified(entry, text)
            else Result(harness, entry, Outcome.REFUSED, f"{entry}/SKILL.md does not match")
        )

    if entry.is_symlink():
        return Result(
            harness,
            entry,
            Outcome.REFUSED,
            f"{entry} links to {os.readlink(entry)}, which lemonaid didn't create",
        )

    if entry.exists():
        return Result(
            harness, entry, Outcome.REFUSED, f"{entry} exists and lemonaid didn't create it"
        )

    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.symlink_to(skill_dir)
    return (
        Result(harness, entry, Outcome.LINKED, "")
        if _verified(entry, text)
        else Result(harness, entry, Outcome.REFUSED, f"{entry}/SKILL.md does not match")
    )
