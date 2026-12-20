"""The ``hermes serena`` command group and the ``/serena`` slash command.

Both surfaces share one handler: the CLI wires it through argparse's
``func`` default, the slash command calls it with the raw arguments split and
returns the text it printed. The first-run flow asks through whichever
surface is calling: terminal prompts, or the gateway's choice prompts.
"""

from __future__ import annotations

import argparse
import io
import shlex
import sys
import time
from pathlib import Path
from typing import Callable

from . import bootstrap, config, dashboard, flow, publish, serena_config, setup

PROG = "hermes serena"
USAGE = (
    f"usage: {PROG} setup [--dry-run] | config [--dry-run] | status | up [--yes] [--publish] | down [--yes] | "
    "dashboard [PROJECT [--port PORT] | on [--yes] | off [--yes]] | stop PROJECT [--port PORT]"
)
Printer = Callable[[str], None]


class UsageError(Exception):
    """The arguments did not name a known subcommand."""


class _Parser(argparse.ArgumentParser):
    """An argparse parser that raises instead of exiting, so the slash command can report."""

    def error(self, message: str):  # type: ignore[override]
        raise UsageError(f"{message}\n{USAGE}")


def plugin_root() -> Path:
    """The directory holding the manifest: the plugin is the repository."""
    return Path(__file__).resolve().parent


def setup_parser(parser: argparse.ArgumentParser) -> None:
    """Wire the subcommands onto the parser the platform built (``setup_fn``)."""
    sub = parser.add_subparsers(dest="serena_command", metavar="<command>")
    s = sub.add_parser("setup", help="Wire every configured profile; create and configure the settings file first",
                       description="With no config.yaml, create it from the example and ask for the deployment's "
                                   "values. Then register the serena MCP server in every configured coding-agent "
                                   "profile with the shape its role needs, enable the plugin there, and set the "
                                   "dashboard keys in the sidecar's Serena configuration. Idempotent.")
    s.add_argument("--dry-run", action="store_true", help="Print the plan and change nothing")
    c = sub.add_parser("config", help="Configure the plugin: the question flow, prefilled from config.yaml",
                       description="Run the configuration flow with every question prefilled from the current "
                                   "config.yaml, write the file, and wire the profiles again.")
    c.add_argument("--dry-run", action="store_true", help="Write the file but print the wiring plan instead of applying it")
    sub.add_parser("status", help="List every live Serena instance on the sidecar",
                   description="List every live Serena instance on the sidecar: project, port, dashboard URL, "
                               "context and tool count.")
    up = sub.add_parser("up", help="Create the sidecar from the configured image",
                        description="Pull the configured image when the host lacks it, prepare the Serena home, "
                                    "and create the sidecar with the shared instance as its command. "
                                    "`--yes` replaces a container that runs another image.")
    up.add_argument("--yes", action="store_true", help="Replace a container that runs another image")
    up.add_argument("--publish", action="store_true",
                    help="Publish the dashboard port range on the configured host interface at creation")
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


def _has_terminal() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _first_run(
    root: Path,
    ask: flow.Ask,
    out: Printer,
    err: Printer,
    dry_run: bool,
    runner: publish.Runner,
) -> int:
    """Create and configure the settings file when none exists; return the exit code, or -1 to continue."""
    if (root / config.CONFIG_FILE).is_file():
        return -1
    if dry_run:
        err(f"error: no {root / config.CONFIG_FILE}; `hermes serena setup` without --dry-run creates and configures it")
        return 1
    if isinstance(ask, flow.TerminalAsk) and not _has_terminal():
        err(f"error: no {root / config.CONFIG_FILE} and no terminal to configure it. Copy "
            f"{root / config.EXAMPLE_FILE} to {root / config.CONFIG_FILE}, edit it, and run setup again.")
        return 1
    out(f"No {root / config.CONFIG_FILE}: starting from {root / config.EXAMPLE_FILE} and asking for this "
        "deployment's values. Enter keeps the default.")
    home = config.hermes_home()
    if flow.run(flow.example_mapping(root), ask, home, root, out, runner=runner) is None:
        return 1
    return -1


def handle(
    args,
    out: Printer = print,
    err: Printer = lambda line: print(line, file=sys.stderr),
    plugin_dir: Path | None = None,
    ask: flow.Ask | None = None,
    runner: publish.Runner = publish.real_runner,
    host_root: Path = Path("/"),
    answers: Callable[[str, int, str, float], bool] = publish.endpoint_answers,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """The CLI entry: dispatch one parsed invocation, return its exit code."""
    command = getattr(args, "serena_command", None)
    if command is None:
        err(USAGE)
        return 2
    root = plugin_root() if plugin_dir is None else plugin_dir
    ask = flow.TerminalAsk() if ask is None else ask
    dry_run = bool(getattr(args, "dry_run", False))
    home = config.hermes_home()

    if command in ("setup", "config"):
        if command == "setup":
            first = _first_run(root, ask, out, err, dry_run, runner)
            if first >= 0:
                return first
        elif not (root / config.CONFIG_FILE).is_file():
            err(f"error: no {root / config.CONFIG_FILE} to configure; `hermes serena setup` creates one")
            return 1
        try:
            settings = config.load(root, home=home)
        except config.SettingsError as exc:
            err(f"error: {exc}")
            return 1
        if command == "config":
            if flow.run(flow.current_mapping(root), ask, home, root, out, runner=runner) is None:
                return 1
            try:
                settings = config.load(root, home=home)
            except config.SettingsError as exc:
                err(f"error: {exc}")
                return 1
        code = None
        if not dry_run:
            code, settings = flow.bring_up(settings, root, ask, home, out, err, runner=runner, host_root=host_root,
                                           answers=answers, sleep=sleep, clock=clock)
            if code != 0 or settings is None:
                return code
        code = setup.run(settings, root, dry_run, out, err, runner=runner, home=home)
        if code != 0 or dry_run:
            return code
        return flow.offer_publish(settings, ask, out, err, runner=runner, answers=answers, sleep=sleep, clock=clock)

    try:
        settings = config.load(root, home=home)
    except config.SettingsError as exc:
        err(f"error: {exc}")
        return 1
    if command == "status":
        return dashboard.status(settings, out=out, err=err, runner=runner)
    if command == "up":
        return bootstrap.up(settings, assume_yes=getattr(args, "yes", False), out=out, err=err, runner=runner,
                            publish_range=getattr(args, "publish", False), host_root=host_root, answers=answers,
                            sleep=sleep, clock=clock, plugin_dir=root)
    if command == "down":
        return bootstrap.down(settings, assume_yes=getattr(args, "yes", False), out=out, err=err, runner=runner)
    if command == "dashboard":
        target = getattr(args, "target", None)
        if target in ("on", "off"):
            return publish.run(settings, enable=target == "on", assume_yes=getattr(args, "yes", False),
                               out=out, err=err, runner=runner)
        return dashboard.print_urls(settings, target, port=getattr(args, "port", None), out=out, err=err)
    if command == "stop":
        return dashboard.stop(settings, getattr(args, "project", None), port=getattr(args, "port", None),
                              out=out, err=err)
    err(USAGE)
    return 2


def run_text(argv: list[str], plugin_dir: Path | None = None, ask: flow.Ask | None = None) -> str:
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
    handle(args, out=out, err=err, plugin_dir=plugin_dir, ask=ask)
    return buf.getvalue().rstrip("\n")


def make_slash_handler(ctx) -> Callable[..., str]:
    """The handler registered as ``/serena``; its questions go through the gateway's choice prompts."""
    ask = flow.ChatAsk(ctx)

    def serena_command(raw_args: str = "", **_: object) -> str:
        return run_text(shlex.split(raw_args), ask=ask)
    return serena_command
