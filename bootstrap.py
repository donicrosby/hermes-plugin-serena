"""Bringing the sidecar up from an image reference in the settings, and down again.

The definition is derived from the settings: name, image, network, restart
policy, mounts, environment and command. Once the container exists, that
definition is the truth ``dashboard on`` recreates from.
"""

from __future__ import annotations

import dataclasses
import json
import shlex
import time
from pathlib import Path
from typing import Callable

import yaml

from . import config, publish, serena_config

RESTART_POLICY = "unless-stopped"
ROOT_HOME = "/root"
LOCAL_OVERRIDE = ".serena/project.local.yml"
READ_ONLY_OVERRIDE = "read_only: true\n"


def image_env(runner: publish.Runner, image: str) -> dict[str, str]:
    """The image's environment, read with ``docker image inspect``; empty when it cannot be read."""
    code, out, _ = runner(["docker", "image", "inspect", image, "--format", "{{json .Config.Env}}"], None)
    if code != 0:
        return {}
    try:
        pairs = json.loads(out)
    except ValueError:
        return {}
    env: dict[str, str] = {}
    for item in pairs if isinstance(pairs, list) else []:
        key, separator, value = str(item).partition("=")
        if separator:
            env[key] = value
    return env


def image_serena_home(runner: publish.Runner, image: str) -> str:
    """Where the image keeps Serena's global configuration: its ``SERENA_HOME``, else root's ``.serena``."""
    env = image_env(runner, image)
    if env.get("SERENA_HOME"):
        return env["SERENA_HOME"]
    return f"{env.get('HOME') or ROOT_HOME}/.serena"


def image_present(runner: publish.Runner, image: str) -> bool:
    code, _, _ = runner(["docker", "image", "inspect", image], None)
    return code == 0


def pull(runner: publish.Runner, image: str) -> tuple[bool, str]:
    """Pull the image; return whether it succeeded and the output's tail."""
    code, out, err = runner(["docker", "pull", image], None)
    tail = "\n".join((err or out).strip().splitlines()[-5:])
    return code == 0, tail


def template(runner: publish.Runner, image: str, home: str) -> str | None:
    """The image's own ``serena_config.yml``, read through a one-off container with no mount."""
    code, out, _ = runner(["docker", "run", "--rm", image, "cat", f"{home}/serena_config.yml"], None)
    if code != 0 or "web_dashboard" not in out:
        return None
    return out


def shared_command(settings: config.Settings) -> list[str]:
    """The sidecar's command: the shared instance over streamable HTTP."""
    return [
        settings.serena_bin, "start-mcp-server",
        "--transport", "streamable-http",
        "--host", "0.0.0.0",
        "--port", str(settings.shared_port),
        "--project", str(settings.shared_project_path),
        "--context", settings.context,
        "--open-web-dashboard", "false",
        "--log-level", "ERROR",
    ]


def mounted_paths(settings: config.Settings) -> list[str]:
    """Every path the container must see where the host has it: the repositories and the shared project."""
    paths = [repo.path for repo in settings.repos]
    if settings.shared_project_path and settings.shared_project_path not in paths:
        paths.append(settings.shared_project_path)
    return paths


def run_arguments(settings: config.Settings, home: str, publish_range: bool = False) -> list[str]:
    """The ``docker run`` arguments (after ``run -d``) that create the sidecar."""
    args: list[str] = ["--name", settings.container, "--restart", RESTART_POLICY]
    if settings.network:
        args += ["--network", settings.network]
    if publish_range:
        args += ["--publish", f"{settings.dashboard_host}:{settings.first_port}-{settings.last_port}:{settings.first_port}-{settings.last_port}/tcp"]
    args += ["--volume", f"{settings.serena_home}:{home}"]
    for path in mounted_paths(settings):
        args += ["--volume", f"{path}:{path}"]
    for key, value in settings.container_env:
        args += ["--env", f"{key}={value}"]
    args += ["--env", "SERENA_DOCKER=1"]
    args.append(str(settings.image))
    args += shared_command(settings)
    return args


def _host(path: str, host_root: Path) -> Path:
    return host_root / path.lstrip("/")


def prepare_home(
    runner: publish.Runner,
    settings: config.Settings,
    home: str,
    out: Callable[[str], None],
    err: Callable[[str], None],
    host_root: Path = Path("/"),
) -> Path | None:
    """Make the host's Serena home hold a configuration with the dashboard on; None on failure."""
    host_dir = _host(str(settings.serena_home), host_root)
    try:
        host_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        err(f"error: cannot create the Serena home {host_dir}: {exc}")
        return None
    config_file = host_dir / "serena_config.yml"
    if not config_file.is_file():
        text = template(runner, str(settings.image), home)
        if text is None:
            err(f"error: could not read the configuration template from {settings.image}; "
                f"write a serena_config.yml into {host_dir} and re-run")
            return None
        try:
            config_file.write_text(text, encoding="utf-8")
        except OSError as exc:
            err(f"error: cannot write {config_file}: {exc}")
            return None
        out(f"wrote {config_file} from the image's template")
    try:
        text = config_file.read_text(encoding="utf-8")
        new_text, changed = serena_config.reconcile(text, True, settings)
        if changed:
            config_file.write_text(new_text, encoding="utf-8")
            out(f"Serena configuration keys set in {config_file} ({', '.join(changed)})")
    except OSError as exc:
        err(f"error: cannot update {config_file}: {exc}")
        return None
    return host_dir


def seed_read_only(project: str | None, out: Callable[[str], None], host_root: Path = Path("/")) -> bool:
    """Give the shared project a read-only local override when it has none; True when written."""
    if not project:
        return False
    target = _host(project, host_root) / LOCAL_OVERRIDE
    if target.exists():
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(READ_ONLY_OVERRIDE, encoding="utf-8")
    except OSError:
        out(f"could not write {target}; create it with `read_only: true` so the shared instance cannot edit the project")
        return False
    out(f"wrote {target}: the shared instance is read-only on {project}")
    return True


def resolve_executable(runner: publish.Runner, settings: config.Settings) -> tuple[config.Settings, str | None]:
    """The settings to build the sidecar with, and the executable path to write back when it was located.

    The configured executable is probed inside the image first; when the image does not have it,
    `serena` is located through the image's entrypoint and used instead.
    """
    code, _, _ = runner(["docker", "run", "--rm", str(settings.image), "sh", "-c",
                         f"command -v {shlex.quote(settings.serena_bin)} >/dev/null 2>&1"], None)
    if code == 0:
        return settings, None
    code, out, _ = runner(["docker", "run", "--rm", str(settings.image), "bash", "-c", "command -v serena"], None)
    lines = [line.strip() for line in out.splitlines() if line.strip().startswith("/")]
    if code != 0 or not lines:
        return settings, None
    located = lines[-1]
    return dataclasses.replace(settings, serena_bin=located), located


def write_serena_bin(plugin_dir: Path | None, located: str) -> bool:
    """Record the located executable in the plugin's settings file; False when there is none to write."""
    if plugin_dir is None:
        return False
    path = plugin_dir / config.CONFIG_FILE
    try:
        mapping = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        mapping["serena_bin"] = located
        path.write_text(yaml.safe_dump(mapping, sort_keys=False, width=1000), encoding="utf-8")
    except (OSError, yaml.YAMLError):
        return False
    return True


def executable_hint(runner: publish.Runner, settings: config.Settings) -> str | None:
    """The executable's path inside the image when the configured one does not resolve in the sidecar."""
    code, _, _ = runner(["docker", "exec", settings.container, "sh", "-c",
                         f"command -v {shlex.quote(settings.serena_bin)} >/dev/null 2>&1"], None)
    if code == 0:
        return None
    code, out, _ = runner(["docker", "run", "--rm", str(settings.image), "bash", "-c", "command -v serena"], None)
    if code != 0:
        return None
    lines = [line.strip() for line in out.splitlines() if line.strip().startswith("/")]
    return lines[-1] if lines else None


def up(
    settings: config.Settings,
    assume_yes: bool,
    out: Callable[[str], None],
    err: Callable[[str], None],
    runner: publish.Runner = publish.real_runner,
    answers: Callable[[str, int, str, float], bool] = publish.endpoint_answers,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    host_root: Path = Path("/"),
    publish_range: bool = False,
    plugin_dir: Path | None = None,
) -> int:
    if not settings.image:
        err("error: image is not set in config.yaml; `hermes serena up` creates the sidecar from it "
            "(or keep attaching to an existing container)")
        return 1
    if not settings.serena_home:
        err("error: serena_home is not set in config.yaml; `up` mounts it as the image's Serena home")
        return 1
    existing = publish.inspect_or_none(runner, settings.container)
    if existing is not None:
        current = str((existing.get("Config") or {}).get("Image") or "")
        if current == settings.image:
            state = existing.get("State") or {}
            if state.get("Running"):
                out(f"{settings.container}: already runs {settings.image} ({state.get('Status', 'running')}); nothing to do.")
                return 0
            if not assume_yes:
                out(f"{settings.container} runs {settings.image} but is {state.get('Status', 'not running')}; re-run with --yes "
                    "to remove it and create it again.")
                return 1
            out(f"{settings.container} runs {settings.image} but is {state.get('Status', 'not running')}; recreating it.")
        if not assume_yes:
            out(f"{settings.container} runs {current}, not {settings.image}; re-run with --yes to recreate it "
                f"from {settings.image}. Every live instance is interrupted by the recreation.")
            return 0
        code, _, stderr = runner(["docker", "rm", "-f", settings.container], None)
        if code != 0:
            err(f"error: could not remove {settings.container}: {stderr.strip()}")
            return 1

    if not image_present(runner, settings.image):
        out(f"pulling {settings.image} ...")
        ok, tail = pull(runner, settings.image)
        if not ok:
            err(f"error: docker pull {settings.image} failed:\n{tail}")
            return 1
        out(f"pulled {settings.image}")

    home = image_serena_home(runner, settings.image)
    settings, located = resolve_executable(runner, settings)
    if located is not None:
        written = write_serena_bin(plugin_dir, located)
        out(f"{settings.serena_bin}: the configured executable is not in {settings.image}; using {located} for the sidecar"
            + (f" and writing it to serena_bin in {plugin_dir / config.CONFIG_FILE}" if written else "") + ".")
    if prepare_home(runner, settings, home, out, err, host_root=host_root) is None:
        return 1
    seed_read_only(settings.shared_project_path, out, host_root=host_root)

    command = ["docker", "run", "-d", *run_arguments(settings, home, publish_range=publish_range)]
    out(f"{settings.container}: creating from {settings.image} ...")
    code, _, stderr = runner(command, None)
    if code != 0:
        err(f"error: could not run the new container: {stderr.strip()}")
        err("To bring it up by hand:")
        err("  " + shlex.join(command))
        return 1
    return 0 if publish.verify(runner, answers, settings, out, err, sleep=sleep, clock=clock) else 1


def down(
    settings: config.Settings,
    assume_yes: bool,
    out: Callable[[str], None],
    err: Callable[[str], None],
    runner: publish.Runner = publish.real_runner,
) -> int:
    existing = publish.inspect_or_none(runner, settings.container)
    if existing is None:
        out(f"{settings.container}: no container of that name; nothing to remove.")
        return 0
    image = (existing.get("Config") or {}).get("Image")
    status = (existing.get("State") or {}).get("Status", "unknown")
    if not assume_yes:
        out(f"would remove {settings.container} (image {image}, {status}); every live instance ends with it. "
            "Re-run with --yes.")
        return 0
    code, _, stderr = runner(["docker", "rm", "-f", settings.container], None)
    if code != 0:
        err(f"error: could not remove {settings.container}: {stderr.strip()}")
        return 1
    out(f"{settings.container}: removed.")
    return 0
