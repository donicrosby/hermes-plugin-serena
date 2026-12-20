"""The dashboard keys in the sidecar's global Serena configuration.

The file lives inside the container at ``$HOME/.serena/serena_config.yml``;
every read and write goes through ``docker exec`` so the gateway needs no
share of that mount. Edits are line-level: the two keys change, every other
line — comments included — stays as it is, and the write lands through a
rename.
"""

from __future__ import annotations

import re
from typing import Callable, Mapping

from . import config

Runner = Callable[[list[str], str | None], tuple[int, str, str]]
"""Runs a command (with optional stdin) and returns (exit code, stdout, stderr)."""

LISTEN_ALL_INTERFACES = "0.0.0.0"
ON_KEYS: Mapping[str, str] = {
    "web_dashboard": "true",
    "web_dashboard_listen_address": f'"{LISTEN_ALL_INTERFACES}"',
}
OFF_KEYS: Mapping[str, str] = {"web_dashboard": "false"}

_CONFIG_DIR = '${SERENA_HOME:-$HOME/.serena}'  # Serena's own resolution: SERENA_HOME, else ~/.serena
_READ = ["sh", "-c", f'cat "{_CONFIG_DIR}/serena_config.yml"']
_WRITE = ["sh", "-c", f'f="{_CONFIG_DIR}/serena_config.yml"; cat > "$f.new" && mv "$f.new" "$f"']


class SerenaConfigError(Exception):
    """The configuration could not be read or written."""


def desired(enable: bool) -> Mapping[str, str]:
    return ON_KEYS if enable else OFF_KEYS


INTERFACE_KEY = "agent_interface"
INTERFACE_CLASSIC = "tools"  # one MCP tool per operation; REPL exposes a single serena_repl tool instead
TRUST_KEY = "trusted_project_path_patterns"


def trust_patterns(settings: "config.Settings") -> list[str]:
    """The paths Serena should trust: every repository's checkout, its worktrees, and the shared project."""
    patterns: list[str] = []
    for path in [repo.path for repo in settings.repos] + [settings.shared_project_path]:
        if path and path not in patterns:
            patterns.append(path)
    for repo in settings.repos:
        pattern = f"{repo.worktrees_path}/**"
        if pattern not in patterns:
            patterns.append(pattern)
    return patterns


def managed_keys(enable: bool) -> dict[str, str]:
    """The scalar keys the plugin owns in the sidecar's configuration."""
    return {**desired(enable), INTERFACE_KEY: INTERFACE_CLASSIC}


def reconcile(text: str, enable: bool, settings: "config.Settings | None") -> tuple[str, tuple[str, ...]]:
    """Bring the file to the plugin's keys: dashboard on or off, the classic interface, the trusted paths.

    Returns the new text and the keys that changed; nothing else in the file moves.
    """
    new_text, changed = apply_keys(text, managed_keys(enable))
    changed_keys = list(changed)
    if settings is not None:
        new_text, block_changed = apply_list_block(new_text, TRUST_KEY, trust_patterns(settings))
        if block_changed:
            changed_keys.append(TRUST_KEY)
    return new_text, tuple(changed_keys)


def apply_list_block(text: str, key: str, items: list[str]) -> tuple[str, bool]:
    """Set a top-level list key to exactly ``items``, as a block; return the text and whether it changed."""
    lines = text.splitlines(keepends=True)
    pattern = re.compile(rf"^{re.escape(key)}\s*:\s*(.*?)\s*$")
    block = [f"{key}:\n", *(f"  - {item}\n" for item in items)]
    for start, line in enumerate(lines):
        match = pattern.match(line.rstrip("\r\n"))
        if match is None:
            continue
        inline = match.group(1).strip()
        end = start + 1
        if inline == "":
            while end < len(lines) and lines[end].lstrip().startswith("- "):
                end += 1
            current = [entry.lstrip()[2:].strip() for entry in lines[start + 1:end]]
        else:
            current = [] if inline == "[]" else [item.strip().strip("'\"") for item in inline.strip("[]").split(",") if item.strip()]
        if current == items:
            return text, False
        lines[start:end] = block
        return "".join(lines), True
    prefix = "" if not lines or lines[-1].endswith("\n") else "\n"
    return text + prefix + "".join(block), True


def apply_keys(text: str, keys: Mapping[str, str]) -> tuple[str, tuple[str, ...]]:
    """Set each top-level ``key`` in ``text``; return the new text and the keys that changed.

    An existing line for the key is replaced when its value differs (quoted or
    not, any capitalisation); a missing key is appended. Every other line is
    carried through byte for byte.
    """
    lines = text.splitlines(keepends=True)
    changed: list[str] = []
    for key, value in keys.items():
        pattern = re.compile(rf"^{re.escape(key)}\s*:\s*(.*?)\s*$")
        found = False
        for index, line in enumerate(lines):
            match = pattern.match(line.rstrip("\r\n"))
            if match is None:
                continue
            found = True
            current = _plain(match.group(1))
            if current != _plain(value):
                eol = line[len(line.rstrip("\r\n")):]
                lines[index] = f"{key}: {value}{eol}"
                changed.append(key)
            break
        if not found:
            prefix = "" if not lines or lines[-1].endswith("\n") else "\n"
            lines.append(f"{prefix}{key}: {value}\n")
            changed.append(key)
    return "".join(lines), tuple(changed)


def _plain(value: str) -> str:
    return value.strip().strip('"').strip("'").lower()


def read(runner: Runner, container: str) -> str:
    code, out, err = runner(["docker", "exec", container, *_READ], None)
    if code != 0:
        raise SerenaConfigError(f"cannot read the Serena configuration in {container}: {(err or out).strip()}")
    return out


def write(runner: Runner, container: str, text: str) -> None:
    code, out, err = runner(["docker", "exec", "-i", container, *_WRITE], text)
    if code != 0:
        raise SerenaConfigError(f"cannot write the Serena configuration in {container}: {(err or out).strip()}")


def apply(runner: Runner, container: str, enable: bool, settings: "config.Settings | None" = None) -> tuple[bool, tuple[str, ...]]:
    """Make the file hold the plugin's keys for ``enable``; return whether it changed and which keys."""
    text = read(runner, container)
    new_text, changed = reconcile(text, enable, settings)
    if changed:
        write(runner, container, new_text)
    return bool(changed), changed


def dashboard_enabled(runner: Runner, container: str) -> bool | None:
    """Whether the sidecar's configuration enables the dashboard; None when the file cannot be read."""
    try:
        text = read(runner, container)
    except SerenaConfigError:
        return None
    new_text, _ = apply_keys(text, desired(True))
    return new_text == text
