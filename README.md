# hermes-plugin-serena

The Serena plugin for Hermes Agent. Every coding-agent profile gets Serena's symbol-level code
tools, and Serena's web dashboards — one per running instance — become easy to turn on, find and
manage.

## The problem

[Serena](https://github.com/oraios/serena) is a language-server-backed toolkit over MCP: find
symbols and their references, rename across a codebase, replace a symbol's body, read diagnostics.
These are the IDE operations a coding agent otherwise imitates with text search. A Hermes stack
that wants them everywhere hits two gaps.

**Per-profile wiring.** Each Hermes profile needs its own `mcp_servers.serena` entry, and the right
entry depends on the role. An orchestrator reads a shared, read-only index of the main checkout. A
dispatched worker needs an edit-capable instance bound to its own worktree that lives exactly as
long as its session. Hand-writing that per profile drifts, and a new profile starts without it.

**No way to find the web interface.** Serena's dashboard is per instance: a small web app on the
first free port from 24282, loopback-only by default, showing tool-call history, live logs, the
configuration and the project's memories. Serena keeps no index of running instances outside a
desktop tray menu, so on a headless host nothing answers "which instance is on which port", and the
dashboards are unreachable by default.

## What the plugin does

| Command | Effect |
| --- | --- |
| `hermes serena setup` · `/serena setup` | With no settings file: creates it from the example and asks for the deployment's values. Then brings the sidecar up when an image is configured (pulling it when the host lacks it) so no profile is ever pointed at nothing, and, idempotently: registers the `serena` MCP server in every coding-agent profile with the shape its role needs, enables the plugin in each, sets the dashboard keys in the sidecar's Serena configuration, and offers to publish the ports. Prints what changed and what already matched. `--dry-run` prints the plan and changes nothing. |
| `hermes serena config` · `/serena config` | Reruns the questions with every answer prefilled from `config.yaml`, writes the file, wires the profiles again. |
| `hermes serena up [--yes] [--publish]` | Creates the sidecar from the configured image: pulls it when the host lacks it, prepares the Serena home on the host from the image's own template, mounts every repository at the same path, and runs the shared instance as the container's command. The executable is resolved inside the image before the command is built and written back to `serena_bin` when the setting names a path the image lacks. `--publish` publishes the dashboard range at creation; `--yes` replaces a container that runs another image or is not running. |
| `hermes serena down [--yes]` | Removes the sidecar. |
| `hermes serena status` · `/serena status` | Lists every live Serena instance on the sidecar: project, port, dashboard URL, active context, tool count. |
| `hermes serena dashboard [PROJECT]` · `/serena dashboard` | Prints the dashboard URL of one instance, or of all of them. `dashboard on` and `dashboard off` publish or withdraw the dashboard port range on the docker host. |
| `hermes serena stop PROJECT` | Shuts down a stale instance through its own dashboard. |

`launcher.py` is the stdio MCP command that worker profiles run. It resolves the session's project
— the kanban task's worktree, or the working directory when it already is one — across the
configured repositories, checks the sidecar, and starts an edit-capable Serena instance for it
inside the sidecar container. The instance dies with the session: no ports, no registry, no reaper.

## How it fits together

```text
Hermes gateway
 ├─ orchestrator profile ──HTTP──▶ shared read-only instance ──▶ main checkout
 └─ worker profile ──stdio──▶ launcher.py ──docker exec──▶ sidecar ──▶ Serena ──▶ the task's worktree
                                                              └─ dashboard :2428x, one per instance
```

Every Serena process runs in one sidecar container, so every dashboard binds inside that
container's network namespace. The plugin turns the dashboard on, binds it to every interface
inside the container, and publishes the port range on the docker host's loopback interface only.
The gateway reaches the dashboards over the container network to build the instance list.

## Configuration

Copy `config.example.yaml` to `config.yaml` beside `plugin.yaml` and edit it. Every deployment
value lives there; nothing in the code names a host, path, container or profile. Run
`hermes serena setup` again after changing it, so the profiles pick the new values up.

The settings fall into four groups:

- **The sidecar.** `container` names it. With `image`, `network` and `serena_home` set,
  `hermes serena up` creates it: the image is pulled when the host lacks it, the Serena home on the
  host is seeded from the image's own configuration template, and every repository is mounted at
  the same path inside. `serena_bin` is Serena's executable as `docker exec` sees it — an absolute
  path, because `docker exec` runs neither the image's entrypoint nor a login shell. `container_env`
  is a free string map passed to every per-worktree instance; set what the image does not already
  provide. Without `image`, the plugin attaches to a container that already exists.
- **The shared instance.** `shared.url` is where the orchestrator profile reaches it;
  `shared.project` is the checkout it indexes (the first repository by default).
- **Repositories.** Each entry names a checkout path as the container sees it, the directory that
  holds its worktrees, and optionally the project's Serena configuration, seeded into a worktree
  that has none.
- **What the plugin owns in the sidecar's Serena configuration.** `setup` and `up` set three things
  there and leave the rest of the file alone: the dashboard on and listening on every interface
  inside the container, `agent_interface: tools` (the classic one-tool-per-operation interface this
  plugin's skill is written for; newer Serena releases default to a single `serena_repl` tool), and
  `trusted_project_path_patterns` listing every configured repository and its worktrees, without
  which Serena serves an untrusted project almost no tools.
- **Profiles and dashboards.** `profiles.orchestrator`, `profiles.workers`, `profiles.exclude`;
  the dashboard port range and the host interface it is published on.

## Install

```bash
hermes plugins install <owner>/hermes-plugin-serena --enable
hermes serena setup
```

With no settings file, `setup` creates `config.yaml` from the example and asks for the deployment's
values — how Serena runs (an image it pulls and brings up, or a container that already exists), the
repositories, which profiles get the tools, the dashboards — then brings the sidecar up when an
image is configured (pulling it when the host lacks it), wires every configured profile, and offers
to publish the dashboard ports. `/serena setup` asks the same questions through choice prompts.
`hermes serena config` reruns the questions later, every one prefilled with the current value.

The plugin is written against the plugin API verified on Hermes 1.0.6 (`register_command`,
`register_cli_command`, `register_skill`, `ask_choice`).

## Development

Spec-first: every change is an OpenSpec change under `openspec/`, validated before any code is
written. The one spec gate is `scripts/openspec-validate.sh`. Commit checks run through the real
pre-commit tool:

```bash
uvx --from pre-commit pre-commit run --all-files
```

## Design decisions

- The plugin carries the repository's name (`hermes-plugin-serena`); the slash command is
  `/serena`, the CLI group is `hermes serena`, and the MCP server entry is `serena`.
- The orchestrator's shared instance stays read-only. Workers get edit-capable instances bound to
  their own worktrees.
- Dashboard ports are published on the docker host's loopback interface only. Reaching them from
  another machine is the operator's tunnel or reverse proxy.
- The instance list is built by probing the dashboards themselves, never from a registry the plugin
  would have to keep in step with Serena.

## License

MIT. See [LICENSE](LICENSE).
