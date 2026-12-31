# Multi-lemon development

The lemonaid plan manager (HQ) owns the post-merge handoff in a local
development setup. As soon as a change lands on main:

1. Update the local main worktree. Tell authors of other active lemonaid branches
   to rebase on it; the author handles their own working tree and conflicts.
   A reviewer rechecks any PR whose head moves.
2. Find the source the tool was installed from. `uv tool dir` gives the tool
   environments' root, and `lemonaid-inbox/uv-receipt.toml` under it names the
   source as `editable = "<path>"` or `directory = "<path>"`.
   Choose the target from the user's trial instructions and that source. It is
   usually main, and may be a feature branch the user is actively testing, but a
   branch must also include current main.
3. Activate the new code.
   - **Editable install**: the tool runs from the checkout, so keep that
     checkout at least as current as the target. A new runtime dependency is
     not installed by a source change; add it with
     `uv pip install --python ~/.local/share/uv/tools/lemonaid-inbox/bin/python <package>`.
   - **Non-editable install**: the tool environment holds a copy built at
     install time, so updating the checkout changes nothing. Update the
     checkout, then reinstall from it with `uv tool install --reinstall <path>`,
     which also installs new dependencies.

   Verify the CLI starts, then restart long-running TUI/sidebar processes with
   `lemonaid tmux scratch --restart` so they load the new code.

Do not silently replace a feature branch the user is testing. If the installed
source or intended trial is unclear, confirm the target before switching it.

## Changes and releases

A PR describes its change in one file under `changes/`, and never adds a version to
`pyproject.toml` or edits `CHANGES.md` or a change file already on main, so two PRs
conflict only where their code does. The file is `changes/YYYY-MM-DD-two-to-six-word-title.md`,
dated the day the work started. Its first line is `# Patch`, `# Minor` or `# Major`, and
the rest is its changelog entry. `changes/README.md` has the format. A PR that changes
`src/` or `docs/for-lemons.md` adds a file; any other PR needs none. The `changes`
workflow (`.github/workflows/changes.yml`, `scripts/check-change-file.py`) enforces this.

**Merging a PR publishes nothing.** Its change file waits on main until the next release.

A PR's description gets its diff breakdown from the `diff-stats` workflow. A fork's PR
gets none until someone with write access runs `gh workflow run diff-stats.yml -f pr=<number>`,
and again after later pushes if the numbers should follow.

A release is made of the change files added since the previous `v*` tag. Its version is
that tag's raised by the highest bump among them, and its notes are their entries in
date order within each change type, with one heading per type. `scripts/release.py version`
and `scripts/release.py notes` print both and change nothing. Files keep their dated
names after a release.

`.github/workflows/release.yml` releases daily at 01:07 UTC (9:07 PM Eastern in daylight
time, 8:07 PM in winter), and on demand: run it from the Actions tab or with
`gh workflow run release.yml` to release sooner. A run takes the
latest main commit only if its `test` workflow passed and, if change files were added since the
highest tag, pushes the next version's tag to that commit. It builds from the tag,
publishes to PyPI as `lemonaid-inbox`, and creates a GitHub Release with the notes. It
never commits to main or opens a PR.

The planner polls pending tests every 30 seconds for up to 15 minutes. Missing or
unsuccessful tests, a timeout, or main advancing during planning (including while waiting)
defer the run without tagging. A warning and the run summary explain why; rerun after the
latest commit passes. The summary names the commit selected for a new release. Merges
after that selection belong to the next release.

`pyproject.toml` has no version: `hatch-vcs` takes it from the nearest `v*` tag, so a
build from a later commit is a dev version such as `0.116.1.dev3+g1a2b3c4`, and a tree
without git history builds as `0.0.0`. `CHANGES.md` keeps the history through 0.115.3.

PyPI accepts the upload through trusted publishing from the `pypi`
environment, so the repo holds no token. A run that fails after pushing its tag
is finished by the next run, scheduled or manual: a tag with no published
GitHub Release is built and published again, the PyPI step skips files already
uploaded, and a Release left as a draft is finished rather than created again. A
tag that can never finish (its build fails every time) holds up every later release:
fix the cause on main and run the workflow again, or delete the tag to abandon that
release.

The tool environment named `lemonaid` from before the rename has to be
removed once (`uv tool uninstall lemonaid`) before installing
`lemonaid-inbox`, from a checkout or from PyPI.

## Screenshots

The README's inbox screenshots come from a demo inbox of invented sessions,
`uv run scripts/demo-inbox.py --no-attach` (add `--top` for the strip), then
`uv run scripts/demo-screenshot.py docs/images/inbox-left.png`.

The grove screenshots come from `uv run scripts/demo-grove.py` and then
`uv run scripts/demo-screenshot.py docs/images/grove-overview.png --columns 232 --rows 62`;
for the zoomed block, `uv run scripts/demo-grove.py --keys 3 --columns 180 --rows 46` and the same
command with `grove-block.png`, `--columns 180 --rows 46`.

The grove window screenshot comes from `uv run --extra web scripts/demo-grove-window.py docs/images/grove-window.png`
(macOS), which stages the same grove and has the window write out its own picture, so no
other part of your screen is captured. The brief image in [places](places.md) is
`uv run scripts/demo-inbox.py --no-attach --width 50 --brief` rendered at `--columns 140 --rows 38`.

## Packages

- **inbox**: SQLite-backed session status storage with [Textual](https://textual.textualize.io/) TUI
- **claude**: Claude Code hook integration with transcript watching
- **codex**: Codex CLI hook integration with session watching
- **openclaw**: OpenClaw integration with turn-complete detection
- **opencode**: OpenCode integration with plugin events and live activity watching
- **brief** and **messages**: attached briefs, their popup and sidebar views, and the per-lemon file mailboxes behind `lemonaid tell`
- **places**: per-repo hooks that create and remove directories, and the tmux sessions opened in them
- **tmux** / **wezterm**: pane switching, the scratch pane and follow mode, session shapes
- **cmux**: switching to a session's workspace and surface

## Nothing is specific to one person

Lemonaid's code, help text, docs and defaults name no particular user.
The Needs heading is `### Needs` with an optional one-word name after it (`### Needs Sam`), and code refers to "the user", never a name.
A person's name belongs only in test data, as an example, and a new test that depends on the Needs heading should not use the maintainer's name for it.
Opinions about how one person works go in that person's own overlays and instructions, not here.

## Keeping harnesses replaceable

A module that isn't named for a harness doesn't compare against a harness's name. It asks an interface, a small frozen dataclass whose fields are the questions that part of lemonaid has for a harness, and each harness supplies its answers in a module of its own. A harness that supplies none gets the interface's defaults.

| Interface | Answers | Looked up in |
|---|---|---|
| `harness/program.py` | which processes are the harness's, and which sessions they run | `harness/programs.py` |
| `harness/mail.py` | how a lemon reads its mailbox | `harness/mailers.py` |
| `watch/harness_scout.py` | how its push scout starts and delivers | `watch/harness_scouts.py` |
| `hooks/harness_hooks.py` | which hooks lemonaid installs, and whether they run | `hooks/harnesses.py` |
| `hooks/harness_start.py` | what a session's start does around claiming its brief | the same module |
| `docs/harness_docs.py` | how it takes the docs lemonaid gives | the same module |
| `rules/harness_turns.py` | its transcripts' turns and commands | `rules/transcripts.py` |
| `inbox/harness_sessions.py` | whether a conversation can still be resumed | `inbox/session_kinds.py` |
| `stand/harness_page.py` | a lemon page's conversation and commands | `stand/harness_pages.py` |
| `launch/harness_launch.py` | how a terminal starts it unattended, and what its shared server does | `launch/harness_launches.py` |
| `harness/resume_line.py` | how a command line resumes its sessions, and which flags a resume keeps | `harness/resume_lines.py` |

`tests/test_harness_ratchet.py` fails when a module outside `harness/` compares against a harness's name more often than its `_ALLOWED` count, which holds the modules that still do. Lower a count, or delete its line, when you remove a comparison; the test also fails on a count that is too high. Never raise one.

## Keeping tmux replaceable

A harness that knows a lemon's conversation is gone records why in the row's `unreachable` metadata (`inbox/unreachable.py`). Callers ask `front_end/reach.py` whether text can reach a lemon, which uses the front end's own `reach` when it has one and that recorded reason otherwise, and `harness/resumable.py` whether a restart could resume it. Neither names a harness.

Code outside `src/lemonaid/front_end/tmux/` should not run `tmux` or import `lemonaid.front_end.tmux`, other than tmux's front end (`front_end/tmux/adapter.py`), so another terminal UI can take its place.
`tests/test_tmux_ratchet.py` fails when a file outside `front_end/tmux/` does either unless the file is in its `_ALLOWED` set, which holds the files that still do.
A change that removes the last such use from a file deletes the file from `_ALLOWED` (the test also fails on stale entries), and a new file may not be added.
Code that needs a tmux command calls a function in `src/lemonaid/front_end/tmux/`, and those functions run it through `tmux.run`.

## Where the inbox TUI's code lives

On Python 3.15, selected CLI imports use PEP 810's `__lazy_modules__` declarations
to load Textual only when rendering or color parsing is requested. Keep these
imports at module scope; Python 3.11 to 3.14 ignore the declarations and import
eagerly. `tests/test_lazy_imports.py` checks startup and first UI use in fresh
interpreters so test collection cannot mask an eager import.
`tests/test_cli_startup.py` discovers every registered command's help path, checks
all non-TUI console scripts, and executes notification hooks and common text/JSON
commands without Textual. New parser paths are included automatically; new console
scripts must be classified explicitly. These checks cover startup and the exercised
handler paths, rather than every possible argument or external-service response.

`inbox/tui/app.py` routes input: key bindings, `action_*` methods, mouse and
message handlers, refresh ticks and the brief overlay. Each action decides what
should happen and hands the work to the widget or module that owns it. The
widgets keep their own state; plain modules take explicit arguments.

Beside `app.py` sit the pieces the whole app uses: `inbox_content.py` (`InboxContent`, the
panes under the header: which view is up, the search, cards or columns, the notes and the
status line), `bindings.py` (the key table and which actions are allowed when), `styles.py`,
`utils.py`, `notes.py`, the help and error screens, and `claude_patch.py`.

The subpackages, each named for what it owns:

- `live/`: the inbox list. `inbox_list.py` (`InboxList`) owns the main and other-terminals
  tables, the fold, the arranger and where the cursor follows. A refresh reads the database
  (`inbox_frame.py`), asks the arranger (`inbox_arrange.py`), orders rows and group headers
  (`inbox_entries.py`) and draws them (`inbox_main_table.py`, `inbox_draw.py`).
- `watchers/`: background work the app polls: tmux focus (`focus.py`) and session titles
  (`session_names.py`).
- `rows/`: one session's row: its cells (`row_cells.py`, `inbox_rows.py`, `row_parts.py`),
  its card (`cards.py`), the cached brief details both draw from (`brief_cards.py`,
  `brief_rows.py`), and bringing a table in line with its rows (`table_rows.py`).
- `tables/`: the `DataTable`s: columns and widths, row keys, and moving the cursor across tables.
- `briefs/`: the brief opened up: the scratch pane's brief view, its questions,
  `brief_pane.py` (`BriefPane`, the brief shown in place of the inbox), and the popup.
- `edits/`: undoable changes to a row, groups and pins, and the dialogs that ask for them.
- `views/`: the history and snoozed views, `view_modes.py`, which says how each changes
  the footer, and the usage window `U` opens.
- `switching/`: putting the terminal on a session, resuming one from history, and what to
  show when either fails.

The subpackages import one way: `rows` and `tables` sit at the bottom, and nothing below
`app.py` imports `bindings`.
