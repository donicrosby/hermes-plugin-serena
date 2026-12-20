"""The ``hermes serena`` command group and the ``/serena`` slash command.

Both surfaces share one handler: the CLI wires it through argparse's
``func`` default, the slash command calls it with the raw arguments split and
returns the text it printed.
"""

from __future__ import annotations

import argparse
import io
import shlex
import sys
from pathlib import Path
from typing import Callable

from . import bootstrap, config, dashboard, publish, serena_config, setup

PROG = "hermes serena"
USAGE = (
    f"usage: {PROG} setup [--dry-run] | status | up [--yes] | down [--yes] | "
    "dashboard [PROJECT [--port PORT] | on [--yes] | off [--yes]] | stop PROJECT [--port PORT]"
)
Printer = Callable[[str], None]


class UsageError(Exception):
    """The arguments did not name a known subcommand."""


class _Parser(argparse.ArgumentParser):
    """An argparse parser that raises instead of exiting, so the slash command can report."""

    def error(self, message: str):  # type: ignore[override]
        raise UsageError(f"{message}\n{USAGE}")


def plugin_dir() -> Path:
    return Path(__file__).resolve().parent


def setup_parser(parser: argparse.ArgumentParser) -> None:
    """Wire the subcommands onto the parser the platform built (``setup_fn``)."""
    sub = parser.add_subparsers(dest="serena_command", metavar="<command>")
    s = sub.add_parser("setup", help="Register the serena MCP server in every configured profile",
                       description="Register the serena MCP server in every configured coding-agent profile "
                                   "with the shape its role needs, enable the plugin there, and set the "
                                   "dashboard keys in the sidecar's Serena configuration. Idempotent.")
    s.add_argument("--dry-run", action="store_true", help="Print the plan and change nothing")
    sub.add_parser("status", help="List every live Serena instance on the sidecar",
                   description="List every live Serena instance on the sidecar: project, port, dashboard URL, "
                               "context and tool count.")
    up = sub.add_parser("up", help="Create the sidecar from the configured image",
                        description="Pull the configured image when the host lacks it, prepare the Serena home, "
                                    "and create the sidecar with the shared instance as its command. "
                                    "`--yes` replaces a container that runs another image.")
    up.add_argument("--yes", action="store_true", help="Replace a container that runs another image")
    down = sub.add_parser("down", help="Remove the sidecar",
                          description="Remove the sidecar. Every live instance ends with it.")
    down.add_argument("--yes", action="store_true", help="Remove it now")
    d = sub.add_parser("dashboard", help="Print dashboard URLs, or publish or withdraw the port range",
                       description="Print the dashboard URL of one live instance or of all of them; "
                                   "`on` and `off` publish or withdraw the dashboard port range on the docker host.")
    d.add_argument("target", nargs="?", metavar="PROJECT", default=None,
                   help="A live instance's project name, or `on` / `off`")
    d.add_argument("--port", type=int, default=None, help="Disambiguate a project name by port")
    d.add_argument("--yes", action="store_true", help="Recreate the sidecar container now (interrupts live instances)")
    st = sub.add_parser("stop", help="Shut down a live instance through its dashboard",
                        description="Shut down a live instance through its dashboard. Use it for a stale instance.")
    st.add_argument("project", metavar="PROJECT", help="A live instance's project name")
    st.add_argument("--port", type=int, default=None, help="Disambiguate a project name by port")
    parser.set_defaults(func=handle)


def handle(args, out: Printer = print, err: Printer = lambda line: print(line, file=sys.stderr),
           plugin_dir: Path | None = None) -> int:
    """The CLI entry: dispatch one parsed invocation, return its exit code."""
    command = getattr(args, "serena_command", None)
    if command is None:
        err(USAGE)
        return 2
    try:
        settings = config.load(plugin_dir or globals()["plugin_dir"]())
    except config.SettingsError as exc:
        err(f"error: {exc}")
        return 1
    root = plugin_dir or globals()["plugin_dir"]()
    if command == "setup":
        return setup.run(settings, root, dry_run=getattr(args, "dry_run", False), out=out, err=err)
    if command == "status":
        return dashboard.status(settings, out=out, err=err)
    if command == "up":
        return bootstrap.up(settings, assume_yes=getattr(args, "yes", False), out=out, err=err)
    if command == "down":
        return bootstrap.down(settings, assume_yes=getattr(args, "yes", False), out=out, err=err)
    if command == "dashboard":
        target = getattr(args, "target", None)
        if target in ("on", "off"):
            return publish.run(settings, enable=target == "on", assume_yes=getattr(args, "yes", False),
                               out=out, err=err)
        return dashboard.print_urls(settings, target, port=getattr(args, "port", None), out=out, err=err)
    if command == "stop":
        return dashboard.stop(settings, getattr(args, "project", None), port=getattr(args, "port", None),
                              out=out, err=err)
    err(USAGE)
    return 2


def run_text(argv: list[str], plugin_dir: Path | None = None) -> str:
    """Run the handler with ``argv`` and return everything it printed.

    Errors print as ``error:`` lines so a nonzero exit is visible in the text.
    """
    buf = io.StringIO()

    def out(line: str) -> None:
        buf.write(line + "\n")

    def err(line: str) -> None:
        buf.write(("error: " if not line.startswith("error") else "") + line + "\n")

    parser = _Parser(prog=PROG)
    setup_parser(parser)
    try:
        args = parser.parse_args(list(argv))
    except UsageError as exc:
        return str(exc)
    handle(args, out=out, err=err, plugin_dir=plugin_dir)
    return buf.getvalue().rstrip("\n")


def make_slash_handler() -> Callable[..., str]:
    """The handler registered as ``/serena``."""
    def serena_command(raw_args: str = "", **_: object) -> str:
        return run_text(shlex.split(raw_args))
    return serena_command
