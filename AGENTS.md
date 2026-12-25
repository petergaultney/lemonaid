# Lemonaid Development Guidelines

## Never touch the live install or its state

The maintainer's installed `lemonaid` runs from a checkout, and every hook on the machine
writes their real inbox. A lemon working on lemonaid must not change either.

- **Work in a separate worktree or clone.** Never edit, switch branches in, or run
  `uv sync` in the checkout the tool is installed from (`uv tool list
  --show-paths` / the `.pth` under `~/.local/share/uv/tools/lemonaid-inbox` says which).
  For example, `git worktree add ../lemonaid-<branch> -b <branch> main`.
- **Run anything outside pytest through `scripts/sandbox`**: `scripts/sandbox
  lemonaid ...`, `scripts/sandbox lma`. It points the database, config, state
  directory, and tmux at `.z/sandbox/` in your worktree, seeded once from a
  read-only snapshot. A bare `uv run lemonaid ...` writes the live inbox.
- **Never open the live database, config, or `~/.local/state/lemonaid` for
  writing, and never touch the real tmux server's options or sessions,** without
  asking the maintainer first - including to repair something you broke. Say what
  happened and what you'd do.
- To show the maintainer a change working, give them `scripts/sandbox attach` or
  `scripts/sandbox lma` from the worktree. Making a branch live is their step.
- **Your own coordination commands are not development use.** A lemon working on or
  reviewing lemonaid still runs its own `lemonaid brief`, `tell`, `inbox` and `watch`
  commands with the installed `lemonaid`, as its brief asks. They write the live state
  on purpose, and `scripts/sandbox` would hide them from the other lemons.

## Lemonaid has users besides its author

Other people run lemonaid with their own setups. A default that suits the maintainer is a decision made for all of them.

When a setting is unset, lemonaid does nothing or says nothing. It never falls back to one way of working, such as a brief's Needs, a control center or a particular session, on every user's behalf.

## A preference is a config key, read again when it changes

A setting the user would carry to another machine is a key in `config.toml`, and running views pick up an edit without a restart, as `brief_statuses()` and `grove_trees()` in `src/lemonaid/config.py` do. Don't add a command or a stored choice that sets the same thing beside the key or wins over it. A choice about this machine's own data, such as a group's color, is stored with that data and has no config key.

## Terminology

**Mailbox vs inbox.** A lemon's *mailbox* holds the messages sent to it (`tell`,
`~/.lemons/mailbox/<lemon-id>/`, `lemonaid mailbox watch`). The *inbox* is only the user's
attention list (`lma`, `lemonaid inbox`). Never call the mailbox an inbox.

## Commits and pull requests

- **No harness attribution.** Commit messages and PR descriptions carry no "Generated with ..." line, no `Co-Authored-By` trailer naming an agent, and no "via X + agent" byline. The commit's author is the human responsible for the work.
- **Read a PR's live body immediately before every edit.** CI writes parts of it, such as the "Diff breakdown" section (`.github/workflows/diff-stats.yml`) at the bottom. Edit the fetched body and keep those parts; never write a body from memory over the live one.

## Before Committing

1. **Add one change file** to `changes/`, `YYYY-MM-DD-two-to-six-word-title.md`, dated the day the work started. Its first line is `# Patch`, `# Minor` or `# Major`; the rest is the changelog entry. See `changes/README.md`.
2. **Never add a version to `pyproject.toml`, or edit `CHANGES.md` or a change file already on main.** The version comes from the release tag; `CHANGES.md` is the history before `changes/`.
3. **Update docs/** if the change affects user-facing behavior (new config options go in `docs/config.md`)
4. **Update README.md** if adding significant features (add to Features list)

Only a change to the product gets a change file. A PR that changes `src/` or `docs/for-lemons.md` adds one; any other PR needs none. Merging a PR releases nothing; the release workflow cuts one daily or on demand (`docs/development.md`).

## Choosing the bump

- `# Patch` (0.1.x → 0.1.y): Bug fixes, minor tweaks
- `# Minor` (0.1.x → 0.2.0): New features, significant changes
- `# Major` (0.x → 1.0): Breaking changes, major milestones

## Project Structure

- `src/lemonaid/` - Main package
- `docs/` - User documentation (tmux.md, wezterm.md, etc.)
- `docs/for-lemons.md` - The programmatic surface, for automated callers
- `changes/` - One change file per PR; a release is the files added since the last tag
- `CHANGES.md` - Changelog through 0.115.3

## Lemonaid knows about directories and terminals

That's the whole model. It has no concept of a git worktree, and adding one is a
change to reject rather than implement.

Anything that creates or removes a directory is a shell command the user declares
per repo root — see `docs/places.md` and `src/lemonaid/places/`. So don't import a
git library, shell out to `git` or `wt`, or branch on whether a repo uses
worktrees. If a feature seems to need that, it needs a new optional hook instead,
and the hook protocol is lines of text rather than JSON so that any tool can
satisfy it.

The notification schema is also not the place to model this: an earlier design
added a `places` table and it was dropped as duplicating what the archive already
records (`cwd` per notification).

## Testing

```bash
uv run pytest
```

`requires-python` is `>=3.11`, but development usually runs on 3.14, whose
deferred annotations hide mistakes that crash older Pythons at import. Before
opening a PR, also run the oldest supported version:

```bash
uv run --isolated --python 3.11 --with pytest pytest -q
```

In a class body, an annotation can't refer to a module with the same name as a
field (`questions: tuple[questions.Item, ...] = ()`): below 3.14 it sees the
field's value instead. Quote the annotation or rename the field.

## Code Style

Handled by pre-commit hooks (ruff). Just commit and it'll auto-format.
