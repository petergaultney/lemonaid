"""The topics `lemonaid for-lemons` prints, each naming the guide's sections it covers.

Every `##` and `###` section of docs/for-lemons.md belongs to exactly one topic; a test fails
for a section no topic names. The topics stay here, not as marks in the guide, so that the guide
reads as plain Markdown.
"""

import re
import typing as ty
from collections import abc

_HEADING = re.compile(r"#{2,3} (?P<title>.+)")


class Section(ty.NamedTuple):
    title: str
    text: str


class Topic(ty.NamedTuple):
    name: str
    when: str
    sections: tuple[str, ...]


AUTO_READ = Topic("auto-read", "end a turn without marking your row unread, on this machine", ())
# Its text is this machine's configuration, not a section of the guide.

SETUP = Topic("setup", "set lemonaid up with the person, or check their setup for what's new", ())
# Its text is docs/setup.md, which people read too.

TOPICS = (
    SETUP,
    Topic(
        "inbox",
        "see the inbox as the user does, or list, read and add notifications",
        (
            "Inbox Commands",
            "See the inbox as the user sees it",
            "List notifications",
            "Get a specific notification",
            "Mark as read",
            "Add a notification",
            "Notification Fields",
        ),
    ),
    Topic("emoji-and-name", "set your emoji, or rename yourself", ("Emoji and display name",)),
    Topic(
        "pin",
        "pin a lemon, reorder pins, or bring back an archived row",
        ("Pinning, ordering pins and unarchiving",),
    ),
    Topic("snooze", "hide your row until later", ("Snoozing yourself",)),
    AUTO_READ,
    Topic(
        "places",
        "get a directory or worktree to work in, or list them",
        (
            "Places",
            "Just needing a directory",
            "When no configured root covers cwd",
            "Listing places",
        ),
    ),
    Topic(
        "open",
        "open a place with a session and a lemon in it; presets and launch options",
        ("Getting a session for a place",),
    ),
    Topic(
        "toss",
        "tear a place down: its windows, its lemons and its directory",
        ("Tearing one down",),
    ),
    Topic(
        "start",
        "start a lemon beside you or in another window, or a throwaway session",
        (
            "A lemon in another window: `lemon start`",
            "A session to try something out: untracked",
        ),
    ),
    Topic(
        "docs-mode",
        "change which docs a lemon loads, or see why a hook refused a call with a rule",
        ("Which docs a lemon loads",),
    ),
    Topic(
        "resume",
        "bring back a lemon that exited, went deaf or was tossed",
        ("Bringing one back: `lemon resume`",),
    ),
    Topic(
        "restart",
        "restart a live lemon in its own pane",
        ("Restarting one live lemon: `lemon restart`",),
    ),
    Topic(
        "move",
        "move a lemon, or yourself, to another place or directory",
        ("Moving one live lemon: `lemon move`",),
    ),
    Topic("end", "end a finished lemon, such as a reviewer", ("Ending one lemon: `lemon end`",)),
    Topic(
        "doctor",
        "check whether lemons are alive and will read their messages",
        ("Checking on lemons: `lemon doctor`",),
    ),
    Topic(
        "send-file",
        "show your user an image or file on your page in the stand",
        ("Sending your user a file",),
    ),
    Topic(
        "restore",
        "bring back every lemon lost when tmux died or a harness crashed",
        ("Restoring a lost tmux layout",),
    ),
    Topic("go", "jump to a lemon, or link to one", ("Direct lemon links",)),
    Topic(
        "keys", "work out which lemon the person means by a key like 5e", ("Lemons named by key",)
    ),
    Topic(
        "briefs",
        "create or attach a brief, name the lemon a command is for, or read its metadata",
        ("Briefs", "Frontmatter"),
    ),
    Topic(
        "status",
        "say where your work stands: Status, Now, Needs and Waiting on",
        ("Status and Now",),
    ),
    Topic(
        "edit-brief",
        "change a brief's sections, bullets, PRs or watched commands",
        ("Editing a brief",),
    ),
    Topic(
        "check-brief",
        "find out why a brief fails its check or refuses an edit",
        ("Checking a brief",),
    ),
    Topic(
        "show-brief",
        "print a brief, or link a Needs bullet to the section that explains it",
        ("Showing a brief, and what it needs",),
    ),
    Topic(
        "reply",
        "ask your user something in a thread in your brief, reply in one, or settle it (`## Threads`)",
        ("Threads with your user",),
    ),
    Topic(
        "child-briefs",
        "write the brief for a lemon you'll start, or for a reviewer; templates",
        ("Child briefs",),
    ),
    Topic("names", "change your signing name, or choose your children's names", ("Names",)),
    Topic(
        "handoff",
        "move your work to a fresh session or another harness, such as Claude to Codex",
        ("Harness handoff",),
    ),
    Topic(
        "clear",
        "learn what /clear keeps, or fix a brief it left behind",
        ("Fresh context after `/clear`",),
    ),
    Topic("tasks", "hand a task on, wait for another lemon's, or close one", ("Tasks",)),
    Topic(
        "children",
        "see your children, and which of them can be cleaned up",
        ("Children and their cleanup",),
    ),
    Topic("groups", "put lemons in a group, or move them to another", ("Groups",)),
    Topic("grove", "read the grove map, or move its blocks", ("The grove",)),
    Topic(
        "graft",
        "put a lemon on another lemon's tree, or combine two trees",
        ("Putting a lemon on another's tree",),
    ),
    Topic("gardening", "tidy the grove: lay out a block's trees", ("Gardening the grove",)),
    Topic("pages", "show the person a chart, dashboard, table or form", ("Pages",)),
    Topic(
        "tell",
        "message another lemon, or find out why it didn't get one",
        ("Lemon-to-lemon messages",),
    ),
    Topic(
        "po-boxes",
        "message a teammate's lemon on another machine",
        ("Teammates' lemons: PO boxes",),
    ),
    Topic(
        "watch",
        "be woken by everything your brief lists: mail, PRs, docs, other lemons",
        ("Watch everything in your attached brief",),
    ),
    Topic(
        "watch-children",
        "be woken when a child's Status changes, or it can be cleaned up",
        ("Watching children",),
    ),
    Topic(
        "watch-doc",
        "be woken by comments on a document, or edits to it",
        ("Watching a document for comments",),
    ),
    Topic("watch-pr", "be woken by a PR's comments, pushes, CI or merge", ("Watching a PR",)),
    Topic("watch-file", "be woken when a file changes", ("Watching a file or directory",)),
    Topic("run", "be woken when a long command ends", ("Waiting on a long command",)),
    Topic(
        "slack",
        "read a Slack link, or be woken by a thread or channel",
        ("Following a Slack thread or channel",),
    ),
    Topic("stop-watching", "stop or restart your waiters", ("Stopping your waiters",)),
    Topic(
        "usage",
        "check, or be warned about, Claude and Codex usage limits",
        ("Watching subscription usage",),
    ),
    Topic(
        "github-notifications",
        "go through the person's GitHub notifications",
        ("Triaging GitHub notifications",),
    ),
    Topic(
        "audit",
        "find out who archived, edited, moved or tossed something",
        ("Who did what: `lemonaid audit`",),
    ),
    Topic(
        "rules",
        "understand a rule that held your stop, or keep the pattern file",
        ("Rule checks at the end of your turn",),
    ),
    Topic(
        "tmux-keys",
        "set up the person's tmux keys or grove window",
        ("Setting up a person's tmux keys",),
    ),
    Topic(
        "hooks",
        "install the hooks that record sessions starting and ending",
        ("Recording sessions that haven't spoken",),
    ),
    Topic("skills", "install lemonaid's skills", ("Installing the skills",)),
)


def sections(guide: str) -> list[Section]:
    """The guide's `##` and `###` sections in order, each ending at the next one.

    A heading inside a fenced example is part of the example.
    """
    found: list[tuple[str, list[str]]] = []
    fenced = False
    for line in guide.splitlines(keepends=True):
        if line.lstrip().startswith("```"):
            fenced = not fenced
        heading = None if fenced else _HEADING.match(line)
        if heading:
            found.append((heading["title"].strip(), []))
        if found:
            found[-1][1].append(line)
    return [Section(title, "".join(lines)) for title, lines in found]


def topic_text(guide: str, topic: Topic) -> str:
    by_title = {section.title: section.text for section in sections(guide)}
    return "\n".join(by_title[title].rstrip("\n") + "\n" for title in topic.sections)


def index(topics: abc.Iterable[Topic]) -> str:
    listed = list(topics)
    width = max(len(topic.name) for topic in listed)
    return "".join(f"  {topic.name:{width}}  {topic.when}\n" for topic in listed)
