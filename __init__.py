"""Hermes plugin: Serena for every coding-agent profile, with dashboard management.

Registers ``/serena`` and ``hermes serena`` behind one handler and bundles the
usage skill. The repository is the plugin; see README.md.
"""

from __future__ import annotations

import logging
from pathlib import Path

from . import cli

log = logging.getLogger(__name__)

SKILL = "serena"
SKILL_MD = Path(__file__).parent / "skills" / SKILL / "SKILL.md"
SKILL_DESCRIPTION = (
    "Use when working with the Serena MCP tools in Hermes (find_symbol, find_referencing_symbols, "
    "rename_symbol, replace_symbol_body, get_symbols_overview) or when a Serena instance, its "
    "dashboard or the per-profile wiring needs setting up, checking or stopping."
)
ARGS_HINT = ("[setup [--dry-run] | status | up [--yes] | down [--yes] | dashboard [PROJECT [--port PORT] | on [--yes] "
             "| off [--yes]] | stop PROJECT [--port PORT]]")


def register(ctx) -> None:
    ctx.register_command(
        "serena", cli.make_slash_handler(),
        description="Serena: wire every coding profile (setup), bring the sidecar up from its image (up), list "
                    "live instances (status), print dashboard URLs or publish them (dashboard), stop a stale "
                    "instance (stop), remove the sidecar (down)",
        args_hint=ARGS_HINT,
    )
    ctx.register_cli_command(
        name="serena", help="Serena for every coding profile: setup, live instances, dashboards",
        setup_fn=cli.setup_parser, handler_fn=cli.handle,
        description="Register the serena MCP server in every configured coding-agent profile, list "
                    "the live instances on the sidecar with their dashboards, publish or withdraw "
                    "the dashboard ports, stop a stale instance. Settings live in config.yaml "
                    "beside the manifest.",
    )
    # Last, and guarded: a skill that fails to register must never take the commands down.
    try:
        ctx.register_skill(name=SKILL, path=SKILL_MD, description=SKILL_DESCRIPTION)
    except Exception as exc:  # pragma: no cover - depends on the host's skill registry
        log.warning("hermes-plugin-serena: could not register the %s skill (%s); the commands still work.",
                    SKILL, exc)
