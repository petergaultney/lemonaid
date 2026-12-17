# Start with two lemons

lemonaid helps you run several Claude Code sessions at once without losing track of them. We call a session a **lemon**.

In the next minute you'll have two:

- **HQ** keeps track of all the others. When you want something done, you tell HQ, and it starts a lemon to do it.
- **Setup** finishes setting lemonaid up with you, one question at a time.

## Before you start

You need three things:

- **Claude Code, signed in.** Run `claude` once to check.
- **tmux**, which keeps terminal sessions running and lets lemons open new ones. On a Mac: `brew install tmux`.
- **uv**, which installs lemonaid. On a Mac: `brew install uv`.

We recommend tmux even if you already like your terminal's tabs. A lemon can't open a tab and start another lemon in it, but it can do that in tmux. You don't need to know tmux to begin.

## Start

```sh
uv tool install lemonaid-inbox && lemonaid bootstrap
```

You only run this once. It lists what it will change and asks before it does anything. Say `y`, and you'll see your lemons listed on the left and the setup lemon on the right.

## Switch between them

**Click HQ in the list.** Then click Setup. That's the main thing to learn.

To use the keyboard, press `Ctrl-b`, let go, and press `l`. Then use the arrows and Enter.

If you already use tmux, your keys may differ, so `bootstrap` prints the right ones before it opens tmux. If `l` was taken, it keeps your use of it, and `Ctrl-b` then `s` opens tmux's own list of sessions.

The list also says which lemon needs you, so you don't have to go and check.

## Get back in

Write this down. If your lemons seem to be gone, open a terminal and type:

```sh
lemonaid attach
```

- **If you closed the terminal, or left tmux by accident,** your lemons kept working, and this takes you back to them.
- **If you restarted the computer,** your lemons stopped, but their conversations are saved. It says how many stopped and asks whether to start them again where they left off, which takes a few seconds. The list of lemons and its key come back with tmux, and the mouse once those two lemons run again.

## The tmux you need to know

tmux is a program that runs inside your terminal and keeps your lemons going when the terminal closes. If you can see the list of lemons, you're in it.

- **Each lemon has its own screen,** and the list on the left switches between them.
- **To leave without stopping anything,** press `Ctrl-b`, let go, then press `d`. Or just close the terminal window.
- **To scroll back,** use the mouse wheel. Press `q` to return to the bottom.
- **For anything else, ask the setup lemon.** "How do I put two lemons side by side?" is a fine question.

## Answer the setup lemon

It asks which keys you'd like, and offers our [recommended setup](setup.md) one piece at a time, such as each lemon's name on its tab at the bottom of the screen. Then it finds the Claude sessions you already have open, and offers to bring them in. It shows you any change to your files first, and you can say no to any of it. You can leave it waiting and talk to HQ.

## Give HQ some work

Click HQ and describe something you want done, in your own words:

> Start a lemon in ~/code/shop to find out why the checkout test is flaky.

HQ writes a **brief**, a short file that says what that lemon is doing and what counts as finished. Then it starts the lemon, which appears in your list. The lemon keeps its brief up to date, so you can read that instead of the whole conversation.

## From here on

- **Ask for lemons instead of starting them.** Tell HQ what you want, and each lemon gets a brief.
- **Ask for changes instead of editing config.** "Make the list narrower" is a fine thing to tell the setup lemon.
- **After an upgrade, ask any lemon to "check my lemonaid setup".** It brings up only what is new or has gone missing, and remembers what you said no to.
- **Correct HQ when it does something you don't like,** and ask it to write that in its brief, so it remembers.
- **You don't have to keep anything in `~/lemons`.** HQ and Setup start there only to have somewhere to start, and a lemon working on a project belongs in that project's folder. To move one, ask the setup lemon, or do it yourself: run `claude` once in the new folder and accept its trust question, then run `lemonaid lemon move <lemon> <folder>`.

## Undo

`lemonaid bootstrap --undo` stops both lemons and puts back the settings `bootstrap` changed. Hooks you had before stay, and so do your briefs, folders and tmux sessions. To start both lemons again, with the same briefs, run `lemonaid bootstrap`.
