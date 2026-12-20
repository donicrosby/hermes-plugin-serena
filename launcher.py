#!/usr/bin/env python3
"""The stdio MCP command a worker profile runs.

Resolves the session's project — a kanban task's worktree, or the working
directory when it already is one — across the configured repositories, then
serves an edit-capable Serena instance for it from the sidecar container for
exactly as long as this process lives.

Standard library only: the gateway starts it as an MCP child under a
stripped environment. stdout belongs to the MCP protocol; every diagnostic
goes to stderr. Settings arrive as arguments, written by ``hermes serena
setup``.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

LOG_PREFIX = "[serena-launcher]"
TASK_ENV = "HERMES_KANBAN_TASK"
TASK_ID_PATTERN = re.compile(r"(?<![A-Za-z0-9])(t_[0-9a-f]{6,40})(?![A-Za-z0-9])")
PROJECT_CONFIG = ".serena/project.yml"
DEFAULT_LOG_LEVEL = "ERROR"

USAGE = (
    "usage: launcher.py --container NAME --repos JSON [--serena-bin PATH] [--env KEY=VALUE ...] "
    "[--context NAME] [--log-level LEVEL] [--decision-log PATH]\n"
    '       --repos JSON   [{"name": ..., "path": ..., "worktrees": ".worktrees", "project_config": ...}, ...] '
    "as one argument"
)

Runner = Callable[[list[str]], tuple[int, str, str]]


class UsageError(Exception):
    """The arguments are missing or unknown."""


@dataclass(frozen=True)
class Repo:
    name: str
    path: Path
    worktrees: str
    project_config: str | None = None

    @property
    def worktrees_path(self) -> Path:
        return self.path / self.worktrees


@dataclass(frozen=True)
class Options:
    container: str
    repos: tuple[Repo, ...]
    context: str
    serena_bin: str
    env: tuple[tuple[str, str], ...]
    log_level: str
    decision_log: Path | None


class _Parser(argparse.ArgumentParser):
    """An argparse parser that raises instead of printing and exiting."""

    def error(self, message: str):  # type: ignore[override]
        raise UsageError(message)


def log(message: str) -> None:
    print(f"{LOG_PREFIX} {message}", file=sys.stderr, flush=True)


def parse_args(argv: Sequence[str]) -> Options:
    parser = _Parser(prog="launcher.py", add_help=True)
    parser.add_argument("--container", required=True, help="The sidecar container that runs Serena")
    parser.add_argument("--repos", required=True,
                        help='A JSON list of {"name", "path", "worktrees", "project_config"} objects, as one argument')
    parser.add_argument("--serena-bin", default="serena",
                        help="Serena's executable inside the container: an absolute path when it is not on the container's PATH")
    parser.add_argument("--env", action="append", default=[], metavar="KEY=VALUE",
                        help="An environment variable for the instance inside the container (repeatable)")
    parser.add_argument("--context", default="ide", help="The Serena context of the instance (default: ide)")
    parser.add_argument("--log-level", default=DEFAULT_LOG_LEVEL, help="Serena's log level (default: ERROR)")
    parser.add_argument("--decision-log", default=None,
                        help="Append the worktree decision to this file (default: $HERMES_HOME/logs/serena-launcher.log)")
    try:
        args = parser.parse_args(list(argv))
    except UsageError:
        raise
    except SystemExit as exc:  # --help
        raise UsageError(f"exit {exc.code}") from exc
    try:
        raw = json.loads(args.repos)
    except json.JSONDecodeError as exc:
        raise UsageError(f"--repos is not valid JSON: {exc}") from exc
    if not isinstance(raw, list) or not raw:
        raise UsageError("--repos must be a JSON list with at least one repository")
    repos: list[Repo] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict) or not isinstance(item.get("name"), str) or not isinstance(item.get("path"), str):
            raise UsageError(f"--repos[{index}] must be an object with string fields name and path")
        project_config = item.get("project_config")
        if project_config is not None and not isinstance(project_config, str):
            raise UsageError(f"--repos[{index}].project_config must be a string")
        repos.append(Repo(name=item["name"], path=Path(item["path"]), worktrees=str(item.get("worktrees") or ".worktrees"),
                          project_config=project_config))
    env: list[tuple[str, str]] = []
    for index, assignment in enumerate(args.env):
        key, separator, value = assignment.partition("=")
        if not separator or not key:
            raise UsageError(f"--env[{index}] must be KEY=VALUE, got {assignment!r}")
        env.append((key, value))
    decision_log = Path(args.decision_log) if args.decision_log else _default_decision_log()
    return Options(container=args.container, repos=tuple(repos), context=args.context, serena_bin=args.serena_bin,
                   env=tuple(env), log_level=args.log_level, decision_log=decision_log)


def _default_decision_log() -> Path | None:
    home = os.environ.get("HERMES_HOME")
    if not home:
        return None
    logs = Path(home) / "logs"
    return logs / "serena-launcher.log" if logs.is_dir() else None


def task_id(env: dict[str, str] | None = None) -> str | None:
    """The session's task identifier from the environment, else None."""
    env = os.environ if env is None else env
    value = env.get(TASK_ENV, "").strip()
    return value or None


def parent_card() -> str | None:
    """The task the parent process names on its command line, if any."""
    try:
        raw = Path(f"/proc/{os.getppid()}/cmdline").read_bytes()
    except OSError:
        return None
    match = TASK_ID_PATTERN.search(raw.replace(b"\0", b" ").decode("utf-8", "replace"))
    return match.group(1) if match else None


def _worktree_for(task: str, repos: tuple[Repo, ...]) -> tuple[Repo, Path] | None:
    for repo in repos:
        candidate = repo.worktrees_path / task
        if candidate.is_dir():
            return repo, candidate
    return None


def _worktree_of_cwd(cwd: Path, repos: tuple[Repo, ...]) -> tuple[Repo, Path] | None:
    """The repository whose worktrees directory holds ``cwd``, or whose checkout ``cwd`` is."""
    for repo in repos:
        root = repo.worktrees_path.resolve()
        checkout = repo.path.resolve()
        if cwd == root or root in cwd.parents or cwd == checkout:
            return repo, cwd
    return None


def resolve_project(repos: tuple[Repo, ...], task: str | None, cwd: Path) -> tuple[Repo, Path] | None:
    """Where the instance points: the task's worktree, else the working directory when it is one, else the parent's task."""
    if task:
        match = _worktree_for(task, repos)
        if match is not None:
            return match
    match = _worktree_of_cwd(cwd, repos)
    if match is not None:
        return match
    inherited = parent_card()
    if inherited and inherited != task:
        return _worktree_for(inherited, repos)
    return None


def _docker_exec_env(options: Options) -> list[str]:
    args: list[str] = []
    for key, value in options.env:
        args += ["--env", f"{key}={value}"]
    return args


def executable_found(runner: Runner, options: Options) -> bool:
    """Whether Serena's executable resolves inside the container under the instance's environment."""
    code, _, _ = runner(["docker", "exec", *_docker_exec_env(options), options.container,
                         "sh", "-c", f"command -v {shlex.quote(options.serena_bin)} >/dev/null 2>&1"])
    return code == 0


def seed_project_config(worktree: Path, text: str | None) -> bool:
    """Write the project's Serena configuration into a worktree that has none; True when written."""
    if not text:
        return False
    target = worktree / PROJECT_CONFIG
    if target.exists():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return True


def instance_command(options: Options, worktree: Path) -> list[str]:
    return [
        "docker", "exec", "-i", *_docker_exec_env(options), options.container,
        options.serena_bin, "start-mcp-server",
        "--transport", "stdio",
        "--project", str(worktree),
        "--context", options.context,
        "--open-web-dashboard", "false",
        "--log-level", options.log_level,
    ]


def append_decision_log(path: Path | None, line: str) -> None:
    if path is None:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(f"{int(time.time())} {line}\n")
    except OSError as exc:
        log(f"decision log not written to {path}: {exc}")


def pump_stdin(source, sink) -> None:
    """Copy ``source`` into ``sink`` and close ``sink`` at end-of-file.

    ``source`` is a file descriptor or a file object. The descriptor form reads
    with ``os.read`` so a pump still waiting on stdin at interpreter shutdown
    holds no buffered-reader lock: the process exits cleanly instead of
    aborting. The launcher owns the pump so that its own death closes the
    child's stdin; the instance then reads end-of-file and exits instead of
    outliving the session that started it.
    """
    try:
        while True:
            chunk = os.read(source, 4096) if isinstance(source, int) else source.read(4096)
            if not chunk:
                break
            sink.write(chunk)
            sink.flush()
    except (BrokenPipeError, ValueError, OSError):
        pass
    finally:
        try:
            sink.close()
        except (BrokenPipeError, OSError, ValueError):
            pass


def _subprocess_runner(command: list[str]) -> tuple[int, str, str]:
    try:
        done = subprocess.run(command, capture_output=True, text=True, check=False, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)
    return done.returncode, done.stdout, done.stderr


def main(
    argv: Sequence[str] | None = None,
    stdin=None,
    spawn: Callable[..., subprocess.Popen] = subprocess.Popen,
    runner: Runner = _subprocess_runner,
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> int:
    try:
        options = parse_args(sys.argv[1:] if argv is None else argv)
    except UsageError as exc:
        print(f"{USAGE}\nlauncher: {exc}", file=sys.stderr)
        return 2

    task = task_id(env)
    project = resolve_project(options.repos, task, (cwd or Path.cwd()).resolve())
    if project is None:
        searched = ", ".join(str(repo.worktrees_path) for repo in options.repos)
        what = f"task {task}" if task else "the working directory and the parent process"
        log(f"{what} name no worktree of this session under {searched}; not starting an instance")
        return 1
    repo, worktree = project
    if not executable_found(runner, options):
        log(f"{options.serena_bin!r} does not resolve inside {options.container} under the instance's environment; "
            "set serena_bin to the executable's absolute path inside the container")
        return 1
    if seed_project_config(worktree, repo.project_config):
        log(f"seeded {PROJECT_CONFIG} into {worktree}")
    decision = f"task={task or '-'} repo={repo.name} worktree={worktree}"
    log(decision)
    append_decision_log(options.decision_log, decision)

    command = instance_command(options, worktree)
    try:
        child = spawn(command, stdin=subprocess.PIPE)
    except OSError as exc:
        log(f"cannot start the instance: {exc}")
        return 1
    source = 0 if stdin is None else stdin
    pump = threading.Thread(target=pump_stdin, args=(source, child.stdin), daemon=True)
    pump.start()
    code = child.wait()
    pump.join(timeout=2)
    return code if isinstance(code, int) and 0 <= code <= 255 else 1


if __name__ == "__main__":
    sys.exit(main())
