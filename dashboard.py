"""The live Serena instances on the sidecar, found by probing their dashboards.

Every instance's dashboard answers its configuration overview on its own
port. The instance list is whatever answers right now; no registry is kept.
"""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Callable

from . import config, publish, serena_config

PROBE_TIMEOUT = 1.0
SHUTDOWN_TIMEOUT = 15.0
STOP_POLL = 0.5

Fetcher = Callable[[str, int, str, str, float], dict | None]
"""(host, port, path, method, timeout) -> the decoded JSON body, or None when nothing answered."""


@dataclass(frozen=True)
class Instance:
    project: str
    path: str
    port: int
    context: str
    tools: int
    language: str

    def url(self, host: str) -> str:
        return f"http://{host}:{self.port}/dashboard/"


def http_fetch(host: str, port: int, path: str, method: str = "GET", timeout: float = PROBE_TIMEOUT) -> dict | None:
    """One request to the dashboard on ``host:port``; None on any failure.

    The ``Host`` header names localhost so a dashboard with the default
    trusted-hosts list accepts the request whatever address reached it.
    """
    request = urllib.request.Request(
        f"http://{host}:{port}{path}",
        method=method,
        headers={"Host": f"localhost:{port}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read()
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        return None
    try:
        return json.loads(body) if body else {}
    except ValueError:
        return None


def parse_overview(port: int, data: dict) -> Instance | None:
    """The instance a configuration overview describes, or None when it names no active project.

    The dashboard answers ``active_project`` and ``active_tools`` (Serena 2.1); the earlier
    ``project`` / ``tools`` spellings are accepted as fallbacks.
    """
    project = data.get("active_project") or data.get("project") or {}
    name = project.get("name")
    if not isinstance(name, str) or not name:
        return None
    context = data.get("context") or data.get("active_context") or {}
    if isinstance(context, str):
        context = {"name": context}
    tools = data.get("active_tools")
    if tools is None:
        tools = data.get("tools") or {}
        if isinstance(tools, dict):
            tools = tools.get("active") or []
    return Instance(
        project=name,
        path=str(project.get("path") or ""),
        port=port,
        context=str(context.get("name") or ""),
        tools=len(tools) if isinstance(tools, list) else 0,
        language=str(project.get("language") or ""),
    )


def probe(settings: config.Settings, fetch: Fetcher = http_fetch, timeout: float = PROBE_TIMEOUT) -> list[Instance]:
    """Every instance answering on the configured port range, ordered by project then port."""
    found: list[Instance] = []
    for port in settings.ports:
        data = fetch(settings.container, port, "/get_config_overview", "GET", timeout)
        if isinstance(data, dict):
            instance = parse_overview(port, data)
            if instance is not None:
                found.append(instance)
    return sorted(found, key=lambda item: (item.project, item.port))


def select(instances: list[Instance], project: str | None, port: int | None) -> tuple[list[Instance], str | None]:
    """Narrow ``instances`` by project name and port; return the matches and a reason when it is not exactly one."""
    matches = list(instances)
    if project is not None:
        matches = [item for item in matches if item.project == project]
    if port is not None:
        matches = [item for item in matches if item.port == port]
    if not matches:
        if not instances:
            return matches, "no live instance is answering"
        names = ", ".join(sorted({item.project for item in instances}))
        return matches, f"no live instance matches; live projects: {names}"
    if len(matches) > 1:
        listing = ", ".join(f"{item.project}:{item.port}" for item in matches)
        return matches, f"more than one instance matches ({listing}); name one with --port"
    return matches, None


def _row(item: Instance, host: str) -> str:
    return f"{item.project:<24} {item.port:<6} {item.context:<10} {item.tools:>3}  {item.url(host)}  {item.path}"


def status(
    settings: config.Settings,
    out: Callable[[str], None],
    err: Callable[[str], None],
    fetch: Fetcher = http_fetch,
    runner: serena_config.Runner | None = None,
) -> int:
    instances = probe(settings, fetch)
    if not instances:
        out(f"No live Serena instance answered on ports {settings.first_port}-{settings.last_port} of {settings.container}.")
        if runner is not None:
            _explain_empty(settings, out, runner)
        return 0
    out(f"{'project':<24} {'port':<6} {'context':<10} {'tools':>3}  dashboard  path")
    for item in instances:
        out(_row(item, settings.dashboard_host))
    return 0


def _explain_empty(settings: config.Settings, out: Callable[[str], None], runner: serena_config.Runner) -> None:
    enabled = serena_config.dashboard_enabled(runner, settings.container)
    if enabled is None:
        out("Could not read the sidecar's Serena configuration to check whether the dashboard is on.")
    else:
        out("The dashboard is " + ("enabled" if enabled else "DISABLED in the sidecar's Serena configuration "
                                     "(turn it on: hermes serena dashboard on)") + ".")
    published = publish.range_published(publish.inspect_or_none(runner, settings.container), settings)
    out("The port range is " + ("published on the docker host." if published else
                                "not published on the docker host; a dashboard opens in a browser only after "
                                "`hermes serena dashboard on --yes` (this list does not need it)."))


def print_urls(
    settings: config.Settings,
    project: str | None,
    port: int | None,
    out: Callable[[str], None],
    err: Callable[[str], None],
    fetch: Fetcher = http_fetch,
) -> int:
    instances = probe(settings, fetch)
    if project is None and port is None:
        for item in instances:
            out(f"{item.project:<24} {item.url(settings.dashboard_host)}")
        return 0
    matches, reason = select(instances, project, port)
    if reason is not None:
        err(f"error: {reason}")
        for item in matches:
            err(f"error:   {item.project}:{item.port}  {item.url(settings.dashboard_host)}")
        return 1
    out(matches[0].url(settings.dashboard_host))
    return 0


def stop(
    settings: config.Settings,
    project: str | None,
    port: int | None,
    out: Callable[[str], None],
    err: Callable[[str], None],
    fetch: Fetcher = http_fetch,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
    timeout: float = SHUTDOWN_TIMEOUT,
) -> int:
    if not project:
        err("error: stop needs a project name")
        return 1
    matches, reason = select(probe(settings, fetch), project, port)
    if reason is not None:
        err(f"error: {reason}")
        return 1
    item = matches[0]
    out(f"Stopping {item.project} on port {item.port} ...")
    if fetch(settings.container, item.port, "/shutdown", "PUT", PROBE_TIMEOUT) is None:
        err(f"error: the dashboard on port {item.port} did not accept the shutdown request")
        return 1
    deadline = clock() + timeout
    while clock() < deadline:
        if fetch(settings.container, item.port, "/heartbeat", "GET", PROBE_TIMEOUT) is None:
            out(f"{item.project} on port {item.port} has stopped.")
            return 0
        sleep(STOP_POLL)
    err(f"error: the instance on port {item.port} is still answering after the shutdown request")
    return 1
