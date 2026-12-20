# Proposal: serena-plugin-core

## Why

Serena's symbol-level tools reach only the Hermes profiles whose configuration was written by
hand, one role at a time, and a new profile starts without them. Serena's dashboard is per
instance, loopback-only by default and unindexed on a headless host, so the web interface is
neither reachable nor findable. Both gaps are wiring and discovery, which a plugin should own once
for every profile.

## What Changes

- A `/serena` slash command and a `hermes serena` CLI group behind one handler, with the
  subcommands `setup`, `status`, `dashboard` and `stop`.
- `setup` registers the `serena` MCP server in every configured coding-agent profile with the
  shape its role needs, enables the plugin there, and sets the dashboard keys in the sidecar's
  Serena configuration. Idempotent, with `--dry-run`.
- `launcher.py`, the stdio MCP command worker profiles run: it resolves the session's project (the
  kanban task's worktree, or the working directory when it already is one) across the configured
  repositories and serves an edit-capable Serena instance for it from the sidecar container for
  exactly as long as the session lives.
- `dashboard on` and `dashboard off` publish or withdraw the dashboard port range on the docker
  host, loopback only, by recreating the sidecar container from its own definition.
- `status` lists every live instance by probing the dashboards, `dashboard [PROJECT]` prints
  URLs, and `stop PROJECT` shuts one down through its dashboard.
- A bundled skill with the usage rules for the Serena tools.

## Impact

- New repository. The plugin is the repository root.
- New capabilities: `command-surface`, `profile-wiring`, `worktree-launcher`,
  `dashboard-management`.
- Operational: `dashboard on --yes` and `dashboard off --yes` recreate the sidecar container,
  which interrupts every live instance; the shared instance comes back with the container and a
  worker's instance comes back with its next session.
- `setup` replaces any existing `serena` entry in a configured profile with the role's shape.

## Non-goals

- Editing through the orchestrator's shared instance; it stays read-only.
- An index page of the plugin's own; the instance list is command output.
- Authentication on Serena's dashboard; exposure is limited by binding, not by login.
- Configuring MCP clients other than Hermes.
