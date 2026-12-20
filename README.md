# Serena for Hermes Agent

A portable [Agent Plugins v1](https://agent-plugins.org) package. Install it, enable
it, and every new Hermes session has [Serena](https://oraios.github.io/serena)'s
symbol-level code tools: what an IDE gives a developer, over MCP.

- `mcp.json`: the Serena MCP server (`serena`), started over stdio for every new
  session while the package is enabled:
  `uvx --from serena-agent==2.1.0 serena start-mcp-server --context ide --agent-interface tools --open-web-dashboard=false`.
  No `mcp_servers` edit in `config.yaml`.
- `skills/serena/`: when to reach for Serena and how to drive it from Hermes —
  activate the project first, then read and edit by symbol.

What Serena adds over text search and line-based edits: a file's outline, a symbol's
definition, declaration, implementations and every reference, renames across the
codebase, a definition's body replaced in place, diagnostics from the project's
language server. It supports [over forty languages](https://oraios.github.io/serena/01-about/020_programming-languages.html)
through their language servers.

## Install

```bash
hermes plugins install donicrosby/hermes-plugin-serena
hermes plugins enable serena
```

Start a new session and ask, for example, "Use Serena to outline
`agent/agent.py` and list every caller of `run_tool`."

## Requirements

- `uv` on the PATH of the process that starts MCP servers — the gateway. `uvx`
  fetches `serena-agent` from PyPI on first start and reuses it afterwards. **The
  package does not install `uv`.** Where the gateway runs in a container, `uv` must
  be in that image or on a directory mounted onto its PATH; without it the server
  shows an error in the MCP listing, and the skill is all that loads. Hermes hands
  every MCP server a small environment; `uvx` resolves from the PATH it is given.
- No Python to install. `uvx` uses a Python it finds (3.11 to 3.14) or downloads a
  managed one into the package's data directory on first start.
- First start downloads Serena and its dependencies into the package's data
  directory; later starts are warm. A pin bump is the only thing that downloads again.
- Language servers are downloaded on first use, per language, under Serena's data
  directory. The JetBrains backend is not configured by this package.

## What the host does with the server

- Tools appear as `mcp__serena__<tool>`; the skill loads as `serena:serena`.
- **Switch the server on or off:** the Connectors page of the Desktop or Webapp
  (`MCP · Plugin serena`), or `hermes mcp disable serena` / `hermes mcp enable serena`.
- **Switch individual tools:** `/mcp` in the CLI (`View tools`, then the checklist) or
  `hermes mcp configure serena`. The Connectors page lists a package-provided server's
  tools read-only; the host reserves per-tool changes on plugin servers to the CLI
  pickers. Both the server switch and the tool selection persist in your Hermes
  `config.yaml` under `plugins.mcp_tools.serena`.
- **One project per gateway.** The gateway starts one Serena process and every session
  shares it, so one project is active at a time. The skill tells the agent to activate
  again when the active project is not the one being worked on; that restarts the
  language servers and nothing else.
- **Tool calls wait up to 300 seconds**, as the package's manifest declares — enough
  for a cold language server on a large project.

## Configuration

Serena's own settings live in `serena_config.yml` under `SERENA_HOME`, which the
package places at `<Hermes home>/plugin-data/agent-plugin-serena-*/serena/`: the
language backend, trusted project paths, default modes and the dashboard. The package
forwards nothing else and sets nothing of its own there. Project data (`.serena/`)
stays inside each project, where Serena puts it.

To launch the server differently — another pin, another context, a `SERENA_HOME` of
your own — add a `serena` entry to `mcp_servers` in your Hermes `config.yaml`. A
same-name entry replaces the package's server entirely, command and environment
included; the package then contributes only its skill.

## Migration from the native plugin

- The previous release of this repository was a native plugin with a
  `hermes serena` command group and a `/serena` slash command. Both are gone. Remove it
  with `hermes plugins remove hermes-plugin-serena`.
- If your `config.yaml` already has a `serena` entry under `mcp_servers`, for example
  pointing at a separately running Serena, that entry **wins over the package's**:
  Hermes keeps the configured one and skips the package's with a warning. Remove it to
  use the package's server, or keep it and the package provides only its skill.
- A container the native plugin started is not touched by this package; stop and
  remove it by hand.

## What this package is not

- It runs no container, starts one instance per session or per worktree, and publishes
  no port. Whether the dashboard listens is a Serena setting.
- It does not choose which tools you want on; the host's switches do that.
- It does not trust-narrow the server: edits through Serena do not ask first, like the
  host's own editing tools. A same-name `config.yaml` entry with `trust: untrusted`
  changes that.
