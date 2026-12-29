"""What the grove draws: blocks (groups) of trees (places) that lemons hang on."""

import dataclasses

from .kinds.citrus import CITRUS
from .kinds.kind import Kind

FAR = "far:"  # starts the channel here of a connected grove's lemon (`remote_groves.opening`)


@dataclasses.dataclass(frozen=True)
class Lemon:
    channel: str
    notification_id: int
    name: str
    brief_id: str  # the WordyBin half of the Lemon-ID, or "" without a brief
    status: str  # the brief's Status word, or ""
    working: bool  # mid-turn
    quiet: bool  # read, between turns, no status: drawn dimmed
    model: str
    provider: str  # the model's, as `anthropic`, else its backend's; "" when unknown
    context: str  # "42%", or "" when not configured
    emoji: str
    pinned: bool
    born: float  # when lemonaid first saw it, epoch seconds
    session: str  # the terminal container it runs in, for display only
    window: str  # its window in that container, "" when it has none
    hidden: bool  # its brief says `Hidden: yes`, as a reviewer's does
    jump_problem: str = ""
    named: bool = False  # its name was given, in the inbox or by `inbox rename`, not derived
    unread: bool = False  # it has news the inbox marks unread
    counts_unread: bool = True  # its unread mark counts toward its group's unread count and age
    branch: str = ""
    cwd: str = ""
    age: str = ""  # since it last reported, as `4m ago`
    updated: float = 0.0  # when it last reported, epoch seconds
    fresh: str = ""  # `freshness.color` as it was built
    contested: bool = False  # an open challenge disputes its Status
    prs: tuple[tuple[str, str], ...] = ()  # its PRs as the inbox shows them: number, and URL or ""
    grafted_onto: str = ""  # the lemon whose tree a graft puts it on (Lemon-ID, else channel)
    lead: bool = False  # the lead of its group
    parent: str = ""  # the channel of its nearest live ancestor, or ""
    bookmark: bool = False  # a terminal `lemonaid mark` named, where no lemon runs
    lemon_id: str = ""  # the whole Lemon-ID, or "" without a brief
    grove: str = ""  # what to call the connected grove it runs on; `far` says whether it does
    offline: bool = False  # that grove doesn't answer, so this is how the lemon last was
    shown_by: str = ""  # the `remote_groves.selections.Selection.id` that puts it here, or ""
    party: str = ""  # who an `outside` status waits on, as its brief names them

    @property
    def far(self) -> bool:
        """Whether it runs on a connected grove, which alone may change it or tell of its news."""
        return self.channel.startswith(FAR)


@dataclasses.dataclass(frozen=True)
class Tree:
    key: str  # its main lemon's terminal container, else its place; a graft adds other lemons
    label: str
    lemons: tuple[Lemon, ...]  # its main lemon first: see `source.blocks.main_first`
    lead: bool  # holds the group's lead
    kind: Kind = CITRUS
    uid: str = ""  # what another machine follows it by: see `source.tree_ids`
    grove: str = (
        ""  # what to call the connected grove its lemons run on, which ends its label (`grove_end`)
    )
    grove_color: str = ""
    grove_at: tuple[str, ...] = ()  # its addresses, by which a browser knows the color it gave it

    @property
    def born(self) -> float:
        return min(lemon.born for lemon in self.lemons)

    @property
    def far(self) -> bool:
        return any(lemon.far for lemon in self.lemons)

    @property
    def grove_end(self) -> str:
        return f" · {self.grove}" if self.grove else ""


LOOSE = "loose"  # the `uid` of the block for lemons in no group


@dataclasses.dataclass(frozen=True)
class Block:
    name: str  # the group's name; "" for lemons in no group
    digit: str  # its place in the inbox's group order; "0" for no group, or "1" with `grove_first_block = 1`
    color: str
    trees: tuple[Tree, ...]
    home: str = ""  # block 0's only: the group it holds along with the lemons in no group
    kinds: tuple[Kind, ...] = (CITRUS,)  # what it grows: each tree is one, and so is a bare one
    uid: str = ""  # what another machine follows it by: its group's, or `LOOSE`

    @property
    def title(self) -> str:
        return self.home or self.name or "no group"


@dataclasses.dataclass(frozen=True)
class Plot:
    """A block's ground in grove coordinates, which stays put once given."""

    x: int
    y: int
    w: int
    h: int
    roundness: float  # how square its corners are: 2 rounds them most, 12 nearly not at all
    seed: int  # wobbles the outline
    texture: str  # "rows", "diag", "wave", "dots"


@dataclasses.dataclass(frozen=True)
class Spot:
    """Where a tree stands, relative to its plot's corner."""

    x: int
    y: int
    letter: str


WORLD_WIDTH = 210
WORLD_HEIGHT = 60
