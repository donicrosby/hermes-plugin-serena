"""Deployment settings, read from ``config.yaml`` beside the manifest.

Every value that differs between deployments lives in that file; nothing in
the code names a host, path, container or profile. ``config.example.yaml``
documents the file.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

try:
    import yaml
except ImportError:  # pragma: no cover - the gateway ships PyYAML
    yaml = None  # type: ignore[assignment]

CONFIG_FILE = "config.yaml"
EXAMPLE_FILE = "config.example.yaml"
PLUGIN_NAME = "hermes-plugin-serena"  # the manifest's name; profiles enable the plugin under it
SERVER_NAME = "serena"  # the MCP server entry every profile gets
DEFAULT_PROFILE = "default"
DEFAULT_WORKTREES = ".worktrees"
DEFAULT_CONTEXT = "ide"
DEFAULT_FIRST_PORT = 24282
DEFAULT_LAST_PORT = 24331
DEFAULT_DASHBOARD_HOST = "127.0.0.1"


class SettingsError(Exception):
    """A settings problem the CLI prints before doing anything."""


@dataclass(frozen=True)
class Repo:
    """A repository whose tasks get a per-worktree instance."""

    name: str
    path: str
    worktrees: str
    project_config: str | None = None  # seeded into a worktree's .serena/project.yml when it has none

    @property
    def worktrees_path(self) -> Path:
        return Path(self.path) / self.worktrees


@dataclass(frozen=True)
class Settings:
    container: str
    shared_url: str
    repos: tuple[Repo, ...]
    orchestrator: str
    workers: tuple[str, ...]
    exclude: tuple[str, ...]
    context: str
    first_port: int
    last_port: int
    dashboard_host: str
    serena_bin: str = "serena"
    container_env: tuple[tuple[str, str], ...] = ()
    image: str | None = None  # set when `hermes serena up` creates the sidecar
    network: str | None = None  # the docker network the sidecar joins when created
    serena_home: str | None = None  # host directory mounted as the image's Serena home
    shared_project: str | None = None  # the checkout the shared instance indexes

    @property
    def ports(self) -> range:
        return range(self.first_port, self.last_port + 1)

    @property
    def shared_project_path(self) -> str | None:
        """The shared instance's project: the configured one, else the first repository."""
        return self.shared_project or (self.repos[0].path if self.repos else None)

    @property
    def port_binding(self) -> str:
        """The ``docker run -p`` form of the dashboard range."""
        return f"{self.dashboard_host}:{self.first_port}-{self.last_port}:{self.first_port}-{self.last_port}"

    @property
    def shared_port(self) -> int | None:
        """The TCP port of the shared instance's URL, when it names one."""
        netloc = urlsplit(self.shared_url).netloc
        if ":" in netloc:
            tail = netloc.rsplit(":", 1)[1]
            return int(tail) if tail.isdigit() else None
        return 443 if self.shared_url.startswith("https://") else 80


def hermes_home() -> Path:
    """The home of the profile the plugin runs in."""
    return Path(os.environ.get("HERMES_HOME") or "~/.hermes").expanduser()


def profile_home(home: Path, profile: str) -> Path:
    """The directory holding a profile's ``config.yaml``.

    The profile named ``default`` is the home itself; every other profile
    lives under ``profiles/<name>``.
    """
    return home if profile == DEFAULT_PROFILE else home / "profiles" / profile


def load(plugin_dir: Path, home: Path | None = None) -> Settings:
    """Read and validate the settings beside the manifest.

    Raises ``SettingsError`` with a message meant for the operator.
    """
    path = plugin_dir / CONFIG_FILE
    if not path.is_file():
        example = plugin_dir / EXAMPLE_FILE
        raise SettingsError(f"No settings file at {path}. Run `hermes serena setup` to create and configure one "
                            f"({example} documents every key).")
    if yaml is None:  # pragma: no cover - the gateway ships PyYAML
        raise SettingsError("PyYAML is not importable in this interpreter; cannot read " + str(path))
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise SettingsError(f"{path} is not valid YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise SettingsError(f"{path} must hold a mapping, not {type(raw).__name__}.")

    home = hermes_home() if home is None else home
    container = _string(raw, "container", path)
    shared = raw.get("shared") or {}
    shared_url = _string(shared, "url", path, where="shared")
    if urlsplit(shared_url).scheme not in ("http", "https"):
        raise SettingsError(f"{path}: shared.url must start with http:// or https://, got {shared_url!r}")

    repos: list[Repo] = []
    seen: set[str] = set()
    for index, item in enumerate(raw.get("repos") or []):
        where = f"repos[{index}]"
        if not isinstance(item, dict):
            raise SettingsError(f"{path}: {where} must be a mapping.")
        name = _string(item, "name", path, where=where)
        repo_path = _string(item, "path", path, where=where)
        if not repo_path.startswith("/"):
            raise SettingsError(f"{path}: {where}.path must be absolute, got {repo_path!r}")
        worktrees = str(item.get("worktrees") or DEFAULT_WORKTREES)
        project_config = item.get("project_config")
        if project_config is not None and not isinstance(project_config, str):
            raise SettingsError(f"{path}: {where}.project_config must be a string.")
        if name in seen:
            raise SettingsError(f"{path}: repository name {name!r} is listed twice.")
        seen.add(name)
        repos.append(Repo(name=name, path=repo_path, worktrees=worktrees, project_config=project_config))

    profiles = raw.get("profiles") or {}
    orchestrator = _string(profiles, "orchestrator", path, where="profiles", default=DEFAULT_PROFILE)
    workers = _strings(profiles, "workers", path)
    exclude = _strings(profiles, "exclude", path)
    if not workers and not repos:
        pass  # nothing to launch for; an orchestrator-only deployment is valid
    if workers and not repos:
        raise SettingsError(f"{path}: worker profiles are configured but repos is empty; each worker needs a repository to resolve its worktree.")

    for profile in (orchestrator, *workers):
        if profile in exclude:
            continue
        if not (profile_home(home, profile) / "config.yaml").is_file():
            raise SettingsError(f"{path}: profile {profile!r} has no config.yaml under {profile_home(home, profile)}.")

    dashboard = raw.get("dashboard") or {}
    first_port = _int(dashboard, "first_port", path, default=DEFAULT_FIRST_PORT)
    last_port = _int(dashboard, "last_port", path, default=DEFAULT_LAST_PORT)
    if not (0 < first_port <= last_port <= 65535):
        raise SettingsError(f"{path}: dashboard ports must satisfy 0 < first_port <= last_port <= 65535, got {first_port}-{last_port}.")

    image = _optional_string(raw, "image", path)
    network = _optional_string(raw, "network", path)
    serena_home = _optional_string(raw, "serena_home", path)
    shared_project = _optional_string(shared, "project", path, where="shared")
    for key, value in (("serena_home", serena_home), ("shared.project", shared_project)):
        if value is not None and not value.startswith("/"):
            raise SettingsError(f"{path}: {key} must be an absolute path, got {value!r}.")
    if image and not repos and not shared_project:
        raise SettingsError(f"{path}: image is set but there is no repository and no shared.project; "
                            "the shared instance needs a project to index.")

    return Settings(
        container=container,
        shared_url=shared_url,
        repos=tuple(repos),
        orchestrator=orchestrator,
        workers=tuple(workers),
        exclude=tuple(exclude),
        context=str(raw.get("context") or DEFAULT_CONTEXT),
        first_port=first_port,
        last_port=last_port,
        dashboard_host=str(dashboard.get("host") or DEFAULT_DASHBOARD_HOST),
        serena_bin=str(raw.get("serena_bin") or "serena"),
        container_env=_env_pairs(raw, path),
        image=image,
        network=network,
        serena_home=serena_home,
        shared_project=shared_project,
    )


def _optional_string(mapping: dict[str, Any], key: str, path: Path, *, where: str = "") -> str | None:
    value = mapping.get(key)
    if value is None or value == "":
        return None
    if not isinstance(value, str):
        location = f"{where}.{key}" if where else key
        raise SettingsError(f"{path}: {location} must be a string, got {type(value).__name__}.")
    return value


def _env_pairs(raw: dict[str, Any], path: Path) -> tuple[tuple[str, str], ...]:
    value = raw.get("container_env") or {}
    if not isinstance(value, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in value.items()):
        raise SettingsError(f"{path}: container_env must be a mapping of strings to strings.")
    return tuple((key, item) for key, item in value.items())


def _string(mapping: dict[str, Any], key: str, path: Path, *, where: str = "", default: str | None = None) -> str:
    value = mapping.get(key)
    if value is None or value == "":
        if default is not None:
            return default
        location = f"{where}.{key}" if where else key
        raise SettingsError(f"{path}: {location} is missing or empty.")
    if not isinstance(value, str):
        location = f"{where}.{key}" if where else key
        raise SettingsError(f"{path}: {location} must be a string, got {type(value).__name__}.")
    return value


def _strings(mapping: dict[str, Any], key: str, path: Path) -> list[str]:
    value = mapping.get(key) or []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise SettingsError(f"{path}: {key} must be a list of names.")
    return list(value)


def _int(mapping: dict[str, Any], key: str, path: Path, *, default: int) -> int:
    value = mapping.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise SettingsError(f"{path}: dashboard.{key} must be an integer, got {value!r}.")
    return value
