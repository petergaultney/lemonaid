"""`lemonaid slack` (this plugin's own commands): sign in to Slack for your lemons, and see or
remove that sign-in. With no arguments, the plugin serves lemonaid instead (`serve`)."""

import argparse
import subprocess
import sys
import time

from . import (
    bundle,
    config,
    events_cli,
    gateway_socket,
    handoff,
    host,
    serve,
    session,
    signed_out,
    signin,
    wakes,
)

_EXTRA = "uv tool install 'lemonaid-inbox[slack]'"


def _cmd_signin(args: argparse.Namespace) -> None:
    if args.print and sys.stdout.isatty():
        sys.exit(
            "Pipe the session on: lemonaid slack signin --print | ssh <host> lemonaid slack import"
        )

    if sys.platform != "darwin":
        sys.exit(
            "Slack sign-in runs on macOS only, for now. On a Mac that can SSH here, run:"
            " lemonaid slack signin --print | ssh <this host> lemonaid slack import"
        )

    saved = session.load()
    workspace = (
        args.workspace or config.parse(host.table()).workspace or (saved.api_url if saved else "")
    )
    if not workspace:
        sys.exit(
            "Name your Slack workspace: lemonaid slack signin https://<name>.slack.com/"
            " (or set workspace under [slack] in the config)"
        )
    executable = bundle.ensure(wakes.state_dir(), sys.executable)
    if not args.print:
        sys.exit(subprocess.run([str(executable), workspace]).returncode)

    if not (found := handoff.sign_in(executable, workspace)):
        sys.exit(1)

    print(found)


def _cmd_window(args: argparse.Namespace) -> None:
    try:
        # Optional: pywebview and PyObjC come with the `slack` extra, not with lemonaid itself.
        from . import window
    except ImportError as error:
        sys.exit(f"Slack sign-in needs the slack extra ({error.name} is missing): {_EXTRA}")
    if args.hand_off is None:
        sys.exit(window.run(args.workspace, signin.keep, in_memory=False))

    sys.exit(window.run(args.workspace, handoff.keep(args.hand_off), in_memory=True))


def _cmd_status(_args: argparse.Namespace) -> None:
    current = session.load()
    if current is None:
        sys.exit(f"Not signed in to Slack; {signed_out.SIGN_IN}")

    age = (time.time() - current.captured_at) / 86400
    print(
        f"Signed in to Slack as {current.user} ({current.user_id}) on {current.team},"
        f" {age:.0f} days ago; the session's cookie expires {current.cookie_expires or '(unknown)'}"
    )
    if problem := signed_out.problem(current):
        print(problem)
    settings = config.parse(host.table())
    socket = (
        f"off ([slack] push = false); each is fetched every {settings.fetch_every:g}s"
        if not settings.push
        else f"not installed ({_EXTRA}); each is fetched every {settings.fetch_every:g}s"
        if not gateway_socket.available()
        else "up"
        if wakes.gateway_up()
        else "down"
    )
    print(f"Socket: {socket}; {len(wakes.followed(time.time()))} thread(s) or channel(s) followed")


def _cmd_signout(_args: argparse.Namespace) -> None:
    if not session.delete():
        print("lemonaid had no Slack session")
        return

    print(
        "Removed lemonaid's Slack session. Slack still lists it among your"
        " sessions until it expires; sign it out there to end it now."
    )


def _cmd_export(_args: argparse.Namespace) -> None:
    try:
        print(session.export())
    except session.KeychainError as error:
        sys.exit(str(error))


def _cmd_import(_args: argparse.Namespace) -> None:
    if sys.stdin.isatty():
        sys.exit("Pipe the session in: lemonaid slack export | ssh <host> lemonaid slack import")

    try:
        imported = session.import_(sys.stdin.read())
    except session.KeychainError as error:
        sys.exit(str(error))

    print(f"Saved the Slack session for {imported.user} on {imported.team}")


def main() -> None:
    if len(sys.argv) == 1:
        sys.exit(serve.main())

    parser = argparse.ArgumentParser(
        prog="lemonaid slack",
        description="Sign in to Slack so lemons can follow threads, and read its events",
    )
    commands = parser.add_subparsers(
        dest="slack_command",
        required=True,
        metavar="{signin,status,signout,export,import,events,message,filter}",
    )
    signin = commands.add_parser(
        "signin",
        help="Open lemonaid's sign-in window and keep the session in the Keychain (macOS)",
    )
    signin.add_argument(
        "workspace",
        nargs="?",
        default="",
        help="Your workspace's URL, such as https://acme.slack.com/",
    )
    signin.add_argument(
        "--print",
        action="store_true",
        help="Sign in afresh and print the session to pipe to another host's `import`, saving nothing",
    )
    signin.set_defaults(func=_cmd_signin)
    window = commands.add_parser("window")  # run by the Lemonaid.app bundle; unlisted in --help
    window.add_argument("workspace")
    window.add_argument("--hand-off", type=int, metavar="FD")
    window.set_defaults(func=_cmd_window)
    commands.add_parser("status", help="Who lemonaid reads Slack as, and its socket").set_defaults(
        func=_cmd_status
    )
    commands.add_parser("signout", help="Remove lemonaid's Slack session").set_defaults(
        func=_cmd_signout
    )
    commands.add_parser(
        "export", help="Print the session as JSON, to pipe into `import` on another host"
    ).set_defaults(func=_cmd_export)
    commands.add_parser(
        "import", help="Save a session piped in from `export` on another host"
    ).set_defaults(func=_cmd_import)
    events_cli.add_parsers(commands)
    args = parser.parse_args()
    args.func(args)
