# Proposal

## Why

The plugin exists so that every Hermes session has Serena's symbol-level code tools. It currently does that through a native plugin that runs Serena in a sidecar container, wires it into orchestrator and worker profiles, launches per-worktree instances and manages dashboards: a shape tied to one deployment that every other user has to unwind before the plugin is useful. The Serena MCP server needs none of it. A portable Agent Plugins package declares the server, and the host starts it, lists its tools and lets the user switch them.

## What Changes

- **BREAKING**: removes every Python module, `plugin.yaml`, `config.yaml`, `config.example.yaml` and the tests. The `/serena` slash command and the `hermes serena` command group disappear with them.
- **BREAKING**: removes the sidecar bootstrap, the profile wiring, the per-worktree launcher and the dashboard management. The package starts no container and writes no profile.
- Adds a portable Agent Plugins v1 package at the repository root: `plugin.json`, `mcp.json` and `skills/serena/SKILL.md`.
- Declares the Serena MCP server as a stdio entry started through `uvx` from a version-pinned `serena-agent`, with the `ide` context, no startup project, no browser opened, and its data and caches under `${PLUGIN_DATA}`.
- Rewrites the README: what the package provides, install, the `uv` prerequisite, how the host switches the server and its tools, the one-project property, where Serena's configuration lives, and migration from a same-name configuration entry.
- Rewrites the repository rules and the store context for a package with no code; adds the catalog check as a committed gate.

## Capabilities

### New Capabilities

- `serena-mcp-declaration`: the manifest, the stdio server declaration, where the server writes at runtime, and what the README must tell a user about prerequisites, tool switching and migration.
- `serena-agent-skill`: the bundled skill that teaches the host's agent to activate a project and then navigate and edit by symbol.

### Modified Capabilities

None. The store has no main specs.

## Impact

- User-visible surface: the package `serena`; the MCP server `serena`, whose tools appear as `mcp__serena__<tool>`; the skill `serena:serena`. The `/serena` slash command and the `hermes serena` command group are gone.
- Prerequisite the package documents but does not satisfy: `uv` on the PATH of the process that starts MCP servers (the gateway). Without it the server shows an error in the host's MCP listing and the rest of the package loads unchanged.
- A `serena` entry already present in the host's `mcp_servers` configuration replaces the package's server. The README's migration section says to remove it.
- Tool switching: the server as a whole from the host's connectors page; individual tools through `/mcp` or `hermes mcp configure serena`. The connectors page lists a package-provided server's tools read-only.
- One server process serves every session of a gateway, so one project is active at a time. Documented as a property of the server.
- Code: eleven modules and their tests deleted. `AGENTS.md`, `.gitignore` and `.pre-commit-config.yaml` adapted; `scripts/openspec-validate.sh` kept; `scripts/validate-plugin.sh` added.
- Operations that interrupt running work: none from the package. A sidecar container the previous plugin started is not touched; stopping it is a deployment action.
