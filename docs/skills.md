# Skills

Lemonaid ships skills that teach a lemon to use its commands: `brief` (keep an attached
brief current, choose its status, record waiters, and start a reviewer), `watch-doc` (wait for Relay
Comments on a document, then reply in the thread) and `watch-pr` (wait for pushes, review
activity, conflicts and failed CI on a GitHub PR), `watch-briefs` (wait for direct
children's Status or Needs asks to change), and `triage-notifications` (keep your
[GitHub notifications](github-notifications.md) triaged, with a doc you approve by
checkbox; your dismiss rules and priorities go in its overlay). `lemonaid skills install` puts them
where Claude Code, Codex and OpenClaw look for skills.

```bash
lemonaid skills install                        # every packaged skill, for every harness found
lemonaid skills install watch-pr --harness codex
lemonaid skills install --json
lemonaid skills install --print brief --harness codex   # one harness's text (default claude)
```

## Adding your own conventions

The packaged text names no particular user, repo or folder. To add yours, write one file
per skill in `~/.lemons/skills/<name>/`:

- `overlay.md` is appended after the packaged text. Use it for your own procedures, paths
  and review policy. It may not set `name` or `description` in frontmatter, so the
  packaged ones always apply, and it keeps following packaged updates. Any other
  frontmatter, such as a doc's [packages and triggers](doc-delivery.md), is dropped from
  the installed skill.
- `SKILL.md` replaces the packaged text entirely, frontmatter included. Use it only to
  change a packaged paragraph; it stops following packaged updates.

Having both is an error. Rerun `lemonaid skills install` after editing either; install
reports which source each skill came from.

An overlay is read when a lemon loads the skill, often long before the situation it covers.
To add a reminder to the watcher event where it applies, such as a child going `done`, use
an [event note](event-notes.md) as well.

## Skills from other sources

Other tools can ship skills that `lemonaid skills install` installs the same way, overlays and harness sections included. A source is a directory of `<name>/SKILL.md`, written like lemonaid's packaged skills, named under `[[skills.sources]]` in one of three ways:

```toml
[[skills.sources]]
name = "my-plugin"
command = "my-plugin skills-dir"     # prints the directory: a plugin says where its own skills are

[[skills.sources]]
name = "team"
path = "~/src/team-skills"

[[skills.sources]]
name = "from-a-repo"
fetch = "git clone --depth 1 https://example.com/skills.git {dir}"
update = "git -C {dir} pull --ff-only"
```

- `fetch` runs once, when lemonaid's directory for the source (`<state dir>/skill-sources/<name>`) doesn't exist yet; `skills install --update` runs `update` first. lemonaid runs these commands without a shell and knows nothing about git; any command that fills `{dir}` works.
- A source's `skills.toml` may list `optional = ["review-guide"]`: those install only when named (`lemonaid skills install review-guide`), so adding a source doesn't start a workflow nobody chose.
- Skill names are shared by every harness. A name lemonaid or an earlier source already has is refused, with a warning, rather than replaced.
- `lemonaid skills list` shows each skill, its source, and whether it is optional or installed.

## After an upgrade

Run `lemonaid skills install` after installing or upgrading lemonaid. If you forget, `lma`
does the part it can when it starts: it checks whether the packaged skills changed since
it last looked, by comparing each packaged SKILL.md's mtime and size against a stamp in the
rendered directory. If they did, it re-renders the skills you installed, overlay included,
and shows one line saying which. If a refresh fails, the line says so and points at
`lemonaid skills install`. No other command or hook checks.

It checks each configured source the same way, with its own stamp, running a `command` source's command but never fetching or updating one. That refresh only rewrites skills already installed, and never creates or changes a
harness entry, so a skill newly packaged by an upgrade needs `lemonaid skills install`. So
does an overlay edit, which the stamp doesn't cover.

## Text for one harness

A packaged skill, overlay or replacement can address one harness. Lines between
`<!-- harness: claude -->` and `<!-- /harness -->` (or `codex`, or `openclaw`) appear only in that
harness's copy, and the marker lines are removed. Text outside any marker is in every copy. The
packaged skills use this for how each harness is watched: a Claude lemon is told about the
push scout, a Codex lemon about `--codex-thread`, and an OpenClaw lemon that nothing inside
a turn can wait.

## Where it writes

Each skill is rendered once per harness, to
`~/.local/state/lemonaid/skills/<harness>/<name>/SKILL.md` (`LEMONAID_STATE_DIR` moves
it). Each harness's entry is a symlink to its own directory:

- Claude: `~/.claude/skills/<name>` (`$CLAUDE_CONFIG_DIR/skills` when that is set).
- Codex: `~/.codex/skills/<name>` (`$CODEX_HOME/skills` when that is set).
- OpenClaw: no entry. OpenClaw loads the skills in each folder its
  `skills.load.extraDirs` setting lists, so list
  `~/.local/state/lemonaid/skills/openclaw` there once. Its home is `~/.openclaw`
  (`$OPENCLAW_STATE_DIR` when that is set).

By default install covers each harness whose home directory exists; `--harness` picks
harnesses and creates their skills directory. An entry counts as lemonaid's when it is a
symlink resolving anywhere under the rendered directory, directly or through another link, such as a Codex
entry that links to Claude's; install repoints it to the harness's own copy. Anything else already at an entry (a directory, a file, or a
link elsewhere) is left alone and reported as refused, and install exits 1. Move it aside
yourself if you want lemonaid's version. The same goes for the rendered directory: one
lemonaid didn't create (it has no `.lemonaid-skill` marker) is never written to. After linking, install reads each entry's
`SKILL.md` back and refuses it unless it matches.

`LEMONAID_CLAUDE_SKILLS_DIR` and `LEMONAID_CODEX_SKILLS_DIR` replace the two skills
directories outright, for tests and `scripts/sandbox`.
