"""``hermes serena setup``: wire every configured profile, idempotently.

The orchestrator profile gets the shared read-only instance over HTTP; each
worker profile gets the launcher with the resolved settings as arguments.
Writes go through the platform's own configuration loader and saver, run
with the profile's home, which is the write ``hermes mcp add`` performs after
its prompts (the command itself is interactive: it asks before overwriting
and runs tool discovery). Plugin enablement goes through the platform's own
``plugins enable``.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import yaml

from . import config, publish, serena_config

SERVER_NAME = "serena"
TASK_ENV = "HERMES_KANBAN_TASK"
TASK_FORWARD = "${HERMES_KANBAN_TASK}"
LAUNCHER = "launcher.py"

WRITE_ENTRY_CODE = """
import json, sys
from hermes_cli.config import load_config, save_config
from hermes_cli.mcp_config import validate_mcp_server_entry
name, entry = sys.argv[1], json.loads(sys.argv[2])
validate_mcp_server_entry(name, entry)
config = load_config()
config.setdefault("mcp_servers", {})[name] = entry
save_config(config)
"""


@dataclass(frozen=True)
class ProfilePlan:
    name: str
    home: Path
    entry: dict | None  # None when the profile is excluded
    entry_changes: bool
    plugin_enabled: bool

    @property
    def plugin_changes(self) -> bool:
        return self.entry is not None and not self.plugin_enabled

    @property
    def changes(self) -> bool:
        return self.entry_changes or self.plugin_changes


def mcp_entry(settings: config.Settings, role: str, launcher_path: Path) -> dict:
    """The ``mcp_servers.serena`` entry for a role: ``orchestrator`` or ``worker``."""
    if role == "orchestrator":
        return {"url": settings.shared_url}
    repos = [{"name": repo.name, "path": repo.path, "worktrees": repo.worktrees,
              **({"project_config": repo.project_config} if repo.project_config else {})} for repo in settings.repos]
    return {
        "command": "python3",
        "args": [str(launcher_path), "--container", settings.container, "--repos", json.dumps(repos),
                 "--context", settings.context, "--serena-bin", settings.serena_bin,
                 *(part for key, value in settings.container_env for part in ("--env", f"{key}={value}"))],
        "env": {TASK_ENV: TASK_FORWARD},
    }


def read_profile_config(home: Path) -> dict:
    path = home / "config.yaml"
    try:
        loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def plan(settings: config.Settings, home: Path, plugin_name: str, launcher_path: Path) -> list[ProfilePlan]:
    """What setup would do to every profile, compared with what is there now."""
    roles: list[tuple[str, str]] = [(settings.orchestrator, "orchestrator"), *((name, "worker") for name in settings.workers)]
    seen: set[str] = set()
    plans: list[ProfilePlan] = []
    for name, role in roles:
        if name in seen:
            continue
        seen.add(name)
        profile_home = config.profile_home(home, name)
        if name in settings.exclude:
            plans.append(ProfilePlan(name, profile_home, None, False, False))
            continue
        entry = mcp_entry(settings, role, launcher_path)
        current = read_profile_config(profile_home)
        existing = (current.get("mcp_servers") or {}).get(SERVER_NAME)
        enabled = (current.get("plugins") or {}).get("enabled") or []
        plans.append(ProfilePlan(
            name=name,
            home=profile_home,
            entry=entry,
            entry_changes=existing != entry,
            plugin_enabled=isinstance(enabled, list) and plugin_name in enabled,
        ))
    return plans


def _describe_entry(entry: dict | None) -> str:
    if entry is None:
        return "excluded"
    if "url" in entry:
        return f"http {entry['url']}"
    return "python3 " + " ".join(str(item) for item in entry.get("args", [])[:1]) + f" ({len(entry.get('args', []))} args)"


def _write_entry(profile_home: Path, entry: dict) -> tuple[bool, str]:
    """Write the entry through the platform's own loader and saver, run with the profile's home."""
    env = {**os.environ, "HERMES_HOME": str(profile_home)}
    try:
        done = subprocess.run([sys.executable, "-c", WRITE_ENTRY_CODE, SERVER_NAME, json.dumps(entry)],
                              capture_output=True, text=True, env=env, check=False, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if done.returncode != 0:
        return False, (done.stderr or done.stdout).strip()
    return True, ""


def _hermes_command() -> list[str]:
    found = shutil.which("hermes")
    if found:
        return [found]
    return [sys.executable, "-m", "hermes_cli.main"]


def _enable_plugin(profile_home: Path, plugin_name: str) -> tuple[bool, str]:
    env = {**os.environ, "HERMES_HOME": str(profile_home)}
    try:
        done = subprocess.run([*_hermes_command(), "plugins", "enable", plugin_name],
                              capture_output=True, text=True, env=env, check=False, timeout=120,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if done.returncode != 0:
        return False, (done.stderr or done.stdout).strip()
    if plugin_name not in ((read_profile_config(profile_home).get("plugins") or {}).get("enabled") or []):
        return False, "the plugin is still not in plugins.enabled after `plugins enable`"
    return True, ""


def run(
    settings: config.Settings,
    plugin_dir: Path,
    dry_run: bool,
    out: Callable[[str], None],
    err: Callable[[str], None],
    runner: publish.Runner = publish.real_runner,
    home: Path | None = None,
    plugin_name: str = config.PLUGIN_NAME,
    write_entry: Callable[[Path, dict], tuple[bool, str]] | None = None,
    enable_plugin: Callable[[Path, str], tuple[bool, str]] | None = None,
) -> int:
    home = config.hermes_home() if home is None else home
    launcher_path = plugin_dir / LAUNCHER
    write_entry = _write_entry if write_entry is None else write_entry
    enable_plugin = _enable_plugin if enable_plugin is None else enable_plugin

    plans = plan(settings, home, plugin_name, launcher_path)
    missing_sidecar = publish.inspect_or_none(runner, settings.container) is None
    for item in plans:
        if item.entry is None:
            out(f"{item.name}: excluded")
            continue
        if not item.changes:
            out(f"{item.name}: mcp entry unchanged ({_describe_entry(item.entry)}); plugin already enabled")
            continue
        if dry_run or missing_sidecar:
            if item.entry_changes:
                out(f"{item.name}: would write mcp entry -> {_describe_entry(item.entry)}")
            if item.plugin_changes:
                out(f"{item.name}: would enable plugin {plugin_name}")
            continue
        if item.entry_changes:
            ok, reason = write_entry(item.home, item.entry)
            if not ok:
                err(f"error: {item.name}: could not write the mcp entry: {reason}")
                return 1
            out(f"{item.name}: wrote mcp entry ({_describe_entry(item.entry)})")
        if item.plugin_changes:
            ok, reason = enable_plugin(item.home, plugin_name)
            if not ok:
                err(f"error: {item.name}: could not enable plugin {plugin_name}: {reason}")
                return 1
            out(f"{item.name}: enabled plugin {plugin_name}")
    if dry_run:
        out("Dry run: nothing written to any profile.")
    if missing_sidecar:
        if dry_run:
            how = (f"setup would bring it up from {settings.image}" if settings.image
                   else "create a container of that name, or set `image` so setup can create it")
            out(f"{settings.container}: no container of that name; {how} before wiring any profile.")
            return 0
        out(f"{settings.container}: no container of that name, so no profile was wired and the Serena "
            "configuration was not touched. " + ("Run `setup` again and accept bringing it up from "
                                               f"{settings.image}." if settings.image else
                                               "Set `image` so `setup` can create it, or create a container of that name."))
        return 1

    try:
        if dry_run:
            text = serena_config.read(runner, settings.container)
            _, keys = serena_config.apply_keys(text, serena_config.desired(True))
            out(f"{settings.container}: dashboard configuration " + (f"would change ({', '.join(keys)})" if keys else "already matching"))
        else:
            changed, keys = serena_config.apply(runner, settings.container, True)
            out(f"{settings.container}: dashboard configuration " + (f"changed ({', '.join(keys)})" if changed else "already matching"))
            if changed:
                out("Running instances keep their dashboard state until they restart: the shared instance with the "
                    "container, a worker's with its next session.")
    except serena_config.SerenaConfigError as exc:
        err(f"error: {exc}")
        return 1
    return 0
