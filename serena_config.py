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


def apply(runner: Runner, container: str, enable: bool) -> tuple[bool, tuple[str, ...]]:
    """Make the file hold the keys for ``enable``; return whether it changed and which keys."""
    text = read(runner, container)
    new_text, changed = apply_keys(text, desired(enable))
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
