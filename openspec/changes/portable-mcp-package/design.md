# Design

## Context

Hermes loads a portable package's root `mcp.json` and starts each stdio entry as a child of the process that owns MCP connections, for every new session while the package is enabled. The loader fixes the entry's working directory to the package root, expands `${PLUGIN_ROOT}` and `${PLUGIN_DATA}` in arguments, environment values and `cwd`, forwards a user's variable only as `"NAME": "${NAME}"` and drops it when unset, and refuses a non-loopback `http://` URL. The gateway's home directory is not guaranteed to survive a restart; the package's data directory is. See proposal.md — Why.

## Goals / Non-Goals

**Goals:**

- The package does one thing: declare the Serena server so that every session has its tools.
- Everything the declaration does not need to fix is left to Serena's own configuration.
- A user who has `uv` needs no other step after enabling the package.

**Non-Goals:**

- Installing or pinning `uv`, or publishing a gateway image.
- Running Serena in a container, once per session, or once per worktree.
- A shared server over HTTP.
- Choosing which Serena tools a user wants on; the host's switches do that.
- A Hermes-specific Serena context or mode.

## Decisions

### Launch through `uvx` from a version-pinned `serena-agent`

Mechanism: `command` is the executable token `uvx`; the arguments are `--from serena-agent==2.1.0 serena start-mcp-server --context ide --agent-interface tools --open-web-dashboard=false`.

Why: it needs only `uv` on the gateway's PATH and resolves the server package itself on first start, the way a server launched through `npx -y package@version` does. `uvx` reuses a cached environment, so only a pin bump rebuilds it. The pin is the newest `serena-agent` release on PyPI and is proven by the live tool-list probe.

Alternatives:

- `serena start-mcp-server` with the executable preinstalled through `uv tool install`: the simplest declaration, but the version becomes whatever a deployment installed and a second install step appears. Discarded.
- A `./bin/serena` launcher inside the package that downloads `uv` into `${PLUGIN_DATA}` when it is missing: no prerequisite at all, but it adds a download-and-execute script to the package and a second thing to trust. Discarded.
- Streamable HTTP to a separately running Serena: the loader rejects a non-loopback `http://` URL and the URL would have to name a host. Discarded.

### Startup context `ide`, no startup project

Mechanism: `--context ide` and no `--project` argument.

Why: the `ide` context leaves out `read_file`, `list_dir`, `find_file`, `execute_shell_command` and `create_text_file`, which duplicate the host's own tools, and keeps `activate_project`, because a project given at startup is what makes a single-project context drop it. The agent activates the project it is working on by absolute path: Serena's documented workflow for clients configured globally rather than per workspace. `--project-from-cwd` is not usable, since the loader fixes the working directory to the package root.

Alternatives:

- The default `desktop-app` context: ships the duplicate file and shell tools. Discarded.
- A Hermes-specific context: more surface to maintain than the five exclusions are worth. Discarded.
- Passing a project at startup: no single project is right for every session. Discarded.

### Agent interface `tools`

Mechanism: `--agent-interface tools` on the launch line.

Why: with the `tools` interface every operation is a tool the host lists, annotates and lets the user switch individually, which is the switching the package exists to leave to the host. Serena's default for a fresh configuration is the `repl` interface, a single tool that runs code against Serena's API: it hides every operation behind one call, so the host cannot annotate or switch them one by one.

Alternatives:

- Serena's default, the `repl` interface: fewer calls per task by Serena's own account, but one tool to switch and no per-operation visibility for the host. Discarded.

### Data and caches under `${PLUGIN_DATA}`

Mechanism: the entry's `env` sets `SERENA_HOME`, `UV_CACHE_DIR` and `UV_PYTHON_INSTALL_DIR`, each to a path under `${PLUGIN_DATA}`.

Why: the gateway's home directory may be lost on a restart; the package's data directory is kept across updates. The server package, the interpreter it needs and Serena's configuration and language-server files all land there, so a restart costs no download. Project data stays where Serena puts it by default, inside the project.

Alternatives:

- Serena's default `~/.serena`: lost with the home directory. Discarded.
- Forwarding `SERENA_HOME` as `${SERENA_HOME}` only: lost the same way whenever the variable is unset. Discarded.
- A user override: a same-name entry in the host's configuration replaces the whole entry. Documented in the README.

### No browser; the dashboard left to Serena's configuration

Mechanism: `--open-web-dashboard=false`; `--enable-web-dashboard` is not passed.

Why: a server started by a gateway must not try to open a browser. Whether the dashboard listens is a setting in `serena_config.yml` under `SERENA_HOME`, where a user can change it.

Alternatives:

- `--headless`: also disables the dashboard and anything GUI-related, a larger decision than the package needs to make. Discarded.

### Server name `serena`, package name `serena`

Mechanism: both names are `serena`; the skill loads as `serena:serena`.

Why: tools appear as `mcp__serena__<tool>` under the name Serena's own documentation uses, and a `serena` entry already present in the host's configuration replaces the package's entry cleanly instead of leaving two servers.

Alternatives:

- Keeping the previous plugin's name: a longer qualified skill name, and a second server named `serena` when the old entry is still present. Discarded.

### No trust narrowing

Mechanism: the `com.nousresearch.hermes` extension declares only the server's tool-call timeout.

Why: a package may narrow trust but never widen it, and `untrusted` would make every edit ask first and fail closed in unattended runs, unlike the host's own editing tools. A user who wants that sets `trust: untrusted` in a same-name entry.

Alternatives:

- `trust: untrusted` by default: discarded for the unattended-run failure.

## Risks / Trade-offs

- [One server process per gateway, so one active project across its sessions] → documented; the skill tells the agent to activate again when the active project is not the one being worked on, which costs a language-server restart.
- [The first start after a pin bump or with an empty data directory downloads the server package and possibly an interpreter] → once per data directory lifetime; the README says so.
- [`uv` missing on the gateway] → the host shows the server in an error state and the package's other components still load; the README names the prerequisite.
- [Per-tool switches are read-only on the connectors page for a package-provided server] → documented; `/mcp` and `hermes mcp configure serena` are the per-tool path.
- [The `ide` context is Serena's; a release could change its exclusions] → the live tool-list scenario fails and the pin does not move without that scenario passing.
- [Serena's memory and onboarding tools are on by default] → the user switches them off through the host; the package does not pre-decide, and the skill says the host's memory is the one to use.

## Migration Plan

- Remove the previous plugin with `hermes plugins remove`; its command surfaces disappear.
- Remove a `serena` entry from the host's `mcp_servers` configuration, or it replaces the package's server.
- `hermes plugins install <repository>` then `hermes plugins enable serena`; start a new session; `hermes mcp test serena` lists the tools.
- A sidecar container the previous plugin started is not touched by the package; stop and remove it by hand.
- Rollback: disable the package and reinstall the previous plugin from its last commit.

## Open Questions

None that change the specs, the approach or the tasks.
