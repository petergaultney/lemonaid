# 🍋🥤 lemonaid

lemonaid lets many lemons (say "LLMs" three times fast) work side by side while you stay in charge.

<img width="900" alt="The lemonaid inbox as a left sidebar, a card per session, beside a Claude Code session" src="https://raw.githubusercontent.com/petergaultney/lemonaid/main/docs/images/inbox-left.png" />

It works with Claude Code, Codex CLI, OpenCode and OpenClaw. You follow and talk
to your lemons from tmux, WezTerm or cmux, or from any browser, your phone included. The `lma` inbox shows which lemons need you and jumps you to each one.
Briefs say what each lemon is doing and whose move it is. Lemons message each
other with `lemonaid tell`, and watches wake them when a PR, a document, a Slack
thread or another lemon changes, without spending tokens while they wait.

## The grove

Press `Space` in `lma` and your lemons become a map. Each group is a block of
ground, each terminal session a tree, and each lemon a dot hanging on its tree,
colored by brief status. Nothing moves once it is placed, so you find a lemon by
where it lives. The grove is in beta.

<img width="900" alt="The grove: four blocks of trees around a packhouse, each tree tagged with its session and a status color" src="https://raw.githubusercontent.com/petergaultney/lemonaid/main/docs/images/grove-overview.png" />

## Install

```bash
uv tool install lemonaid-inbox
```

The package is `lemonaid-inbox`, because `lemonaid` on PyPI is an unrelated
project. The commands are still `lemonaid` and `lma`.

An install made before the rename is a uv tool named `lemonaid`. Remove it
once with `uv tool uninstall lemonaid` before installing `lemonaid-inbox`.

## Documentation

The full README, with setup for each harness and terminal, is on
[GitHub](https://github.com/petergaultney/lemonaid#readme).

- [Docs](https://github.com/petergaultney/lemonaid/tree/main/docs)
- [Changelog](https://github.com/petergaultney/lemonaid/tree/main/changes)
- [Issues](https://github.com/petergaultney/lemonaid/issues)
