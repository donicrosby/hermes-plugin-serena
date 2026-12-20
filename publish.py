"""Publishing the dashboard port range by recreating the sidecar from its own definition.

Docker cannot add a port binding to a running container. ``dashboard on|off
--yes`` reads the running container's definition, removes the container and
runs it again with the range added or withdrawn. The step interrupts every
live instance, so it is explicit.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import time
import urllib.error
import urllib.request
from typing import Callable, Mapping

from . import config, serena_config

Runner = Callable[[list[str], str | None], tuple[int, str, str]]
RUNNING_TIMEOUT = 60.0
ENDPOINT_TIMEOUT = 120.0
POLL = 1.0


class PublishError(Exception):
    """The container could not be inspected, removed or run."""


def real_runner(command: list[str], stdin_text: str | None, timeout: float | None = None) -> tuple[int, str, str]:
    """Run a command with the real subprocess module."""
    try:
        done = subprocess.run(command, input=stdin_text, capture_output=True, text=True, timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)
    return done.returncode, done.stdout, done.stderr


def inspect_or_none(runner: Runner, container: str) -> dict | None:
    code, out, _ = runner(["docker", "inspect", container], None)
    if code != 0:
        return None
    try:
        parsed = json.loads(out)
    except ValueError:
        return None
    return parsed[0] if isinstance(parsed, list) and parsed else None


def inspect(runner: Runner, container: str) -> dict:
    definition = inspect_or_none(runner, container)
    if definition is None:
        raise PublishError(f"no container named {container!r} answers to docker inspect")
    return definition


def bindings(definition: Mapping) -> list[tuple[str, int | None, int, str]]:
    """The container's port bindings as (host ip, host port, container port, protocol)."""
    found: list[tuple[str, int | None, int, str]] = []
    for spec, published in ((definition.get("HostConfig") or {}).get("PortBindings") or {}).items():
        container_port, _, protocol = spec.partition("/")
        if not container_port.isdigit():
            continue
        for item in published or [{}]:
            host_port_text = str((item or {}).get("HostPort") or "")
            host_port = int(host_port_text) if host_port_text.isdigit() else None
            found.append((str((item or {}).get("HostIp") or ""), host_port, int(container_port), protocol or "tcp"))
    return found


def range_published(definition: Mapping | None, settings: config.Settings) -> bool:
    """Whether every port of the dashboard range is bound to itself on the configured host interface."""
    if definition is None:
        return False
    bound = {(ip, host_port, container_port) for ip, host_port, container_port, protocol in bindings(definition)
             if protocol == "tcp"}
    return all(
        any(host_port == port and container_port == port and ip in ("", "0.0.0.0", settings.dashboard_host)
            for ip, host_port, container_port in bound)
        for port in settings.ports
    )


def run_arguments(definition: Mapping, settings: config.Settings, publish_range: bool) -> list[str]:
    """The ``docker run`` arguments (after ``run -d``) that recreate the definition, with or without the range."""
    host = definition.get("HostConfig") or {}
    cfg = definition.get("Config") or {}
    args: list[str] = ["--name", str(definition.get("Name") or "").lstrip("/") or settings.container]
    for item in cfg.get("Env") or []:
        if item:
            args += ["--env", item]
    network = str(host.get("NetworkMode") or "")
    if network and network not in ("bridge", "default"):
        args += ["--network", network]
    for mount in definition.get("Mounts") or []:
        destination = mount.get("Destination")
        if not destination:
            continue
        if mount.get("Type") == "bind":
            source = mount.get("Source")
            if not source:
                continue
            spec = f"{source}:{destination}"
        else:
            spec = f"{mount.get('Name')}:{destination}"
        if mount.get("RW") is False:
            spec += ":ro"
        args += ["--volume", spec]
    if cfg.get("WorkingDir"):
        args += ["--workdir", cfg["WorkingDir"]]
    if cfg.get("User"):
        args += ["--user", cfg["User"]]
    restart = (host.get("RestartPolicy") or {}).get("Name") or ""
    if restart and restart != "no":
        args += ["--restart", restart]
    for key, value in (cfg.get("Labels") or {}).items():
        args += ["--label", f"{key}={value}"]
    entrypoint = cfg.get("Entrypoint")
    if entrypoint:
        args += ["--entrypoint", entrypoint[0] if isinstance(entrypoint, list) and len(entrypoint) == 1 else json.dumps(entrypoint)]
    for ip, host_port, container_port, protocol in bindings(definition):
        # A binding inside the range is never carried over: with the range it is covered by the
        # single range binding below; without it the operator withdrew it.
        if settings.first_port <= container_port <= settings.last_port and protocol == "tcp":
            continue
        spec = f"{container_port}/{protocol}"
        if host_port is not None:
            spec = f"{host_port}:{spec}"
        if ip:
            spec = f"{ip}:{spec}"
        args += ["--publish", spec]
    if publish_range:
        args += ["--publish", f"{settings.dashboard_host}:{settings.first_port}-{settings.last_port}:{settings.first_port}-{settings.last_port}/tcp"]
    args.append(str(cfg.get("Image") or ""))
    args += [str(item) for item in (cfg.get("Cmd") or [])]
    return args


def endpoint_answers(host: str, port: int, path: str, timeout: float = 2.0) -> bool:
    """Whether something serves HTTP on ``host:port``; any status code counts as serving."""
    request = urllib.request.Request(f"http://{host}:{port}{path}", method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            response.read(1)
    except urllib.error.HTTPError:
        return True
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return False
    return True


def _shared_path(settings: config.Settings) -> str:
    from urllib.parse import urlsplit
    split = urlsplit(settings.shared_url)
    return split.path or "/"


def run(
    settings: config.Settings,
    enable: bool,
    assume_yes: bool,
    out: Callable[[str], None],
    err: Callable[[str], None],
    runner: Runner = real_runner,
    answers: Callable[[str, int, str, float], bool] = endpoint_answers,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    try:
        definition = inspect(runner, settings.container)
    except PublishError as exc:
        err(f"error: {exc}")
        return 1
    already = range_published(definition, settings)

    try:
        changed, keys = serena_config.apply(runner, settings.container, enable, settings)
    except serena_config.SerenaConfigError as exc:
        err(f"error: {exc}")
        return 1
    out(f"{settings.container}: dashboard configuration " + (f"changed ({', '.join(keys)})" if changed else "already matching"))

    if enable and already:
        out(f"{settings.container}: the port range {settings.first_port}-{settings.last_port} is already published on {settings.dashboard_host}; nothing to recreate.")
        return 0
    if not enable and not already:
        out(f"{settings.container}: the port range is not published; nothing to withdraw.")
        return 0

    verb = "publish" if enable else "withdraw"
    binding = settings.port_binding
    if not assume_yes:
        out(f"{settings.container}: would recreate it to {verb} {binding} ({definition.get('Config', {}).get('Image', 'image')}).")
        out("Every live instance is interrupted by the recreation: the shared instance returns with the container, "
            "a worker's with its next session. Re-run with --yes to do it now.")
        return 0

    command = ["docker", "run", "-d", *run_arguments(definition, settings, publish_range=enable)]
    out(f"{settings.container}: recreating to {verb} {binding} ...")
    code, _, stderr = runner(["docker", "rm", "-f", settings.container], None)
    if code != 0:
        err(f"error: could not remove {settings.container}: {stderr.strip()}")
        return 1
    code, _, stderr = runner(command, None)
    if code != 0:
        err(f"error: could not run the new container: {stderr.strip()}")
        err("The old container is gone. To bring it back by hand:")
        err("  " + shlex.join(command))
        return 1

    port = settings.shared_port
    if port is None:
        out("No port in the shared URL to probe; the container is running.")
        return 0
    return 0 if verify(runner, answers, settings, out, err, sleep=sleep, clock=clock) else 1


def verify(
    runner: Runner,
    answers: Callable[[str, int, str, float], bool],
    settings: config.Settings,
    out: Callable[[str], None],
    err: Callable[[str], None],
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> bool:
    """Wait for the container to run and for the shared MCP endpoint to answer; report on failure."""
    deadline = clock() + RUNNING_TIMEOUT
    while True:
        state = inspect_or_none(runner, settings.container)
        if state is not None and (state.get("State") or {}).get("Running"):
            break
        if clock() >= deadline:
            err(f"error: the new {settings.container} is not running after {RUNNING_TIMEOUT:.0f}s "
                f"(state: {(state or {}).get('State', {}).get('Status', 'unknown')})")
            return False
        sleep(POLL)

    port = settings.shared_port
    if port is None:
        out("No port in the shared URL to probe; the container is running.")
        return True
    target = f"http://{settings.container}:{port}{_shared_path(settings)}"
    deadline = clock() + ENDPOINT_TIMEOUT
    while clock() < deadline:
        if answers(settings.container, port, _shared_path(settings)):
            out(f"{settings.container}: running; the MCP endpoint answers at {target}.")
            return True
        sleep(POLL)
    err(f"error: the new {settings.container} is running but {target} did not answer within {ENDPOINT_TIMEOUT:.0f}s")
    _, logs, _ = runner(["docker", "logs", "--tail", "8", settings.container], None)
    for line in (logs or "").strip().splitlines()[-8:]:
        err(f"{settings.container} log: {line.rstrip()}")
    return False
