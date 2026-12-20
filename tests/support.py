"""Load the plugin under an importable name for the tests.

The repository directory carries a hyphen, so it is loaded as a package under
an alias with ``importlib``; the launcher is loaded on its own, as the gateway
loads it.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_PACKAGE = "serena_plugin_under_test"
_LAUNCHER = "serena_launcher_under_test"


def plugin():
    if _PACKAGE not in sys.modules:
        spec = importlib.util.spec_from_file_location(_PACKAGE, ROOT / "__init__.py", submodule_search_locations=[str(ROOT)])
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[_PACKAGE] = module
        spec.loader.exec_module(module)
    return sys.modules[_PACKAGE]


def launcher():
    if _LAUNCHER not in sys.modules:
        spec = importlib.util.spec_from_file_location(_LAUNCHER, ROOT / "launcher.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        sys.modules[_LAUNCHER] = module
        spec.loader.exec_module(module)
    return sys.modules[_LAUNCHER]


def settings(**overrides):
    """A valid Settings for tests; any field can be overridden."""
    config = plugin().config
    fields = dict(
        container="serena-test",
        shared_url="http://serena-test:9121/mcp",
        repos=(config.Repo(name="example", path="/srv/example", worktrees=".worktrees"),),
        orchestrator="default",
        workers=("coder",),
        exclude=(),
        context="ide",
        first_port=24282,
        last_port=24283,
        dashboard_host="127.0.0.1",
    )
    fields.update(overrides)
    return config.Settings(**fields)


def overview(project: str, path: str, context: str = "ide", tools: int = 10) -> dict:
    """The shape of a dashboard's configuration overview on the wire (Serena 2.1)."""
    return {
        "active_project": {"name": project, "path": path, "language": "rust-analyzer", "is_trusted": True},
        "active_tools": [f"tool{i}" for i in range(tools)],
        "context": {"name": context, "description": "", "path": ""},
        "modes": [],
        "serena_version": "2.1.0",
    }


def definition(**overrides) -> dict:
    """The shape of ``docker inspect`` for the sidecar."""
    base = {
        "Name": "/serena-test",
        "Config": {
            "Image": "example/sidecar:1",
            "Env": ["HOME=/home/serena", "PATH=/usr/bin"],
            "Cmd": ["serena", "start-mcp-server", "--transport", "streamable-http", "--port", "9121"],
            "Entrypoint": None,
            "WorkingDir": "/workspace",
            "User": "1000:1000",
            "Labels": {},
        },
        "HostConfig": {
            "NetworkMode": "hermes_net",
            "RestartPolicy": {"Name": "unless-stopped"},
            "PortBindings": {"9121/tcp": [{"HostIp": "", "HostPort": "9121"}]},
        },
        "Mounts": [{"Type": "bind", "Source": "/srv/data", "Destination": "/srv/data", "RW": True}],
        "State": {"Running": True, "Status": "running"},
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            base[key].update(value)
        else:
            base[key] = value
    return base


def inspect_json(definition_dict: dict) -> str:
    return json.dumps([definition_dict])


SAMPLE_SERENA_CONFIG = (
    "# Serena global configuration\n"
    "web_dashboard: false\n"
    "web_dashboard_listen_address: 127.0.0.1   # loopback\n"
    "web_dashboard_trusted_hosts:\n"
    "  - localhost\n"
    "  - 127.0.0.1\n"
    "log_level: 20\n"
)
