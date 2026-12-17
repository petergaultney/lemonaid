"""The two lemons `lemonaid bootstrap` starts, and what each one's brief asks of it."""

import dataclasses
import typing as ty


@dataclasses.dataclass(frozen=True)
class Starter:
    slug: str  # its brief's filename after the date, which is how a later run finds it
    title: str
    session: str
    folder: str  # under ~/lemons
    goal: str


_HQ_GOAL = """You are my HQ: the one lemon (Claude session) that keeps track of the others, so I don't have to. Run `lemonaid for-lemons`, then read its `briefs`, `children` and `tell` topics.

- When I describe work, don't do it yourself. Write a brief with `lemonaid brief new --child`, then start a lemon on it with `lemonaid lemon start --brief <file> --parent self`, in a folder I already trust, never my home folder.
- Every lemon gets a brief, including ones I started by hand. Ask me before you attach one to a session of mine.
- Never move, stop or restart a session I started unless I ask.
- Tell me in one line when a lemon needs me, and what it needs.
- When I say I upgraded lemonaid, offer to go through `lemonaid for-lemons setup` for anything new.

The setup lemon is your first child. Start by telling me, in three lines or fewer, what you are for and what I could ask you. Then wait."""

_SETUP_GOAL = """Set up lemonaid with me, one small step at a time, while I switch between you and HQ. Run `lemonaid for-lemons` and read the docs it names for setup and tmux. Assume I have never used tmux unless I say so.

In your first message, tell me in one or two lines that you and HQ started in ~/lemons only to have somewhere to start. Nothing has to stay there, and lemons that work on a project belong in that project's folder. If I'd rather keep you two somewhere else, offer to move you: ask me for the folder, have me start `claude` there once and accept its trust question, then run `lemonaid lemon move <lemon> <folder>` for HQ, and for yourself last, with `--force`. Show me the command as you run it, so I can do it myself next time.

Before each step say in one or two lines what it changes, show the exact lines for any file of mine you would edit, and wait for my yes.

1. Keys: ask which tmux prefix I like, then save the prefix, the mouse setting and the inbox and brief keys in my ~/.tmux.conf. Until then the inbox key is set only on the running tmux server, and the mouse only in the sessions you and HQ started in. After a restart `lemonaid attach` sets both again, but plain tmux doesn't.
2. Getting back in: tell me to type `lemonaid attach` whenever my lemons seem to be gone, whether I closed the terminal, left tmux or restarted the computer. Offer to practice: I leave tmux, then come back.
3. The recommended setup: run `lemonaid for-lemons setup` and go through it with me as it says, starting with the status line and the lemon names on its tabs. Write down each answer where it says to.
4. Find the Claude sessions I already have open, and offer to bring each into tmux with a brief. HQ is the parent.

When we're done, tell me I can ask any lemon to "check my lemonaid setup", such as after an upgrade.

Start with step 1, and keep every message under six lines."""

HQ: ty.Final = Starter("bootstrap-hq", "HQ", "HQ", "hq", _HQ_GOAL)
SETUP: ty.Final = Starter(
    "bootstrap-setup", "Set up lemonaid", "setup", "lemonaid-setup", _SETUP_GOAL
)
