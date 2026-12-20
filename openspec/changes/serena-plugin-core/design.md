# Design: serena-plugin-core

## Context

One sidecar container runs every Serena process: the shared read-only instance as its main process
and one edit-capable instance per worker session, started through `docker exec`. Every dashboard
therefore binds inside that container's network namespace, and the gateway reaches the dashboards
over the container network. The plugin runs inside the gateway. The launcher runs beside it as a
stdio MCP child under a stripped environment.

## Goals

- Every configured coding-agent profile has the right `serena` entry after one command.
- A worker session's instance is bound to the worker's worktree and ends with the session.
- Every live dashboard is reachable from the docker host and listed on demand.

## Non-goals

- Editing through the shared instance.
- An index page, authentication, or configuration of other MCP clients.

## Decisions

### Settings come from one file and reach the launcher as arguments

The plugin reads `config.yaml` beside its manifest; `config.example.yaml` documents it. `setup`
resolves the settings into each worker profile's MCP entry, so the launcher receives everything as
command-line arguments and needs neither file access nor a third-party module.

Discarded: the launcher reading the file itself. It would need a YAML parser in an interpreter the
stripped environment may not provide, and two readers of one file drift.

### Profile changes go through the platform's own writers

`setup` reads each profile's configuration to decide whether an entry already matches, then writes
the entry through the platform's configuration loader and saver, run with the profile's home, after
the platform's own entry validation (which refuses exfiltration-shaped stdio commands). That is
the write `mcp add` performs after its prompts. Plugin enablement goes through the platform's
`plugins enable`, run the same way, and is verified by reading the allow-list back.

Discarded: driving `mcp add` itself. It asks before overwriting an existing name and defaults to
cancel, and it connects to the server for tool discovery first, so it cannot run unattended.

Discarded: editing the YAML directly. It would skip the entry validation and re-implement the
platform's writer.

### The instance list is probed, never registered

Serena's dashboard answers its configuration overview on every instance's port. `status` walks the
configured port range and asks each port; a live instance reports its project name, path, context
and tools.

Discarded: a registry file updated by the launcher. It survives a crash badly and lies after a
kill, and the dashboard already knows the truth.

### Dashboards bind to every interface inside the container and are published on the host's loopback only

Serena binds its dashboard to loopback by default, which a published port cannot reach. The plugin
sets the listen address to every interface inside the container, reachable only through the
container network and through whatever the host publishes, and publishes the port range on the
configured host interface, loopback by default. Reaching it from another machine is the operator's
tunnel or reverse proxy.

Discarded: a reverse proxy with path prefixes. The dashboard's pages call their API at absolute
paths, so a prefix would have to be rewritten in the served scripts.

### The container is recreated from its own definition

Docker cannot add port bindings to a running container. `dashboard on|off` reads the running
container's definition (image, command, entrypoint, environment, mounts, network, user, working
directory, restart policy), removes it and runs it again with the port range added or withdrawn.
The step interrupts every live instance, so it requires `--yes`; without it the command prints the
binding it would add and stops.

### The launcher owns the stdin pump, through a raw descriptor read

The launcher reads its own stdin with `os.read` on the descriptor and writes it to
`docker exec -i` instead of letting the child inherit the descriptor. When the launcher dies the
pipe closes, the server sees end-of-file and exits. That is what keeps a killed session from
leaving an instance behind. The descriptor read matters for the other order of events: when the
instance dies first, the pump is still blocked on stdin while the main thread returns, and a
buffered reader blocked in a read holds its lock at interpreter shutdown, which aborts the
process. A raw read holds no lock; the launcher exits with the instance's code.

### The project is resolved from three sources, in order

The task in `HERMES_KANBAN_TASK` names a worktree of a configured repository; failing that, the
working directory is used when it already is such a worktree (or the checkout itself); failing
that, the parent process's command line names a task. The first source is explicit, the second is
what a dispatched session already provides, and the third covers a gateway that forwards neither.

Discarded: the task alone. A session that is not a dispatched task, or a gateway that does not
forward the variable, would never get an instance.

### The executable is checked before the instance starts

`docker exec` does not inherit an interactive shell's PATH, and a missing executable is reported
by the container runtime on the child's stdout, where an MCP client sees a protocol parse failure
instead of a reason. The launcher first runs `command -v` for the executable inside the container
under the instance's environment and exits with the setting to fix.

### The worktree's project configuration is seeded when it has none

Serena derives the tool set of an instance from the project's `.serena/project.yml`; a fresh
worktree is a clean checkout without one. When a repository carries a project configuration, the
launcher writes it into a project directory that has none and never changes an existing file.

Discarded: committing the file to each repository. Serena rewrites it on every load, which would
leave a tracked file modified after every session.

## Risks and trade-offs

- Recreating the container interrupts live instances. Accepted: the step is explicit and the
  instances come back with the container or the next session.
- Port assignment is first-free-first, so an instance's port changes across restarts. `status`
  always shows the present mapping, and `stop` and `dashboard` select by project name with an
  optional port.
- The dashboard has no authentication. Accepted for a loopback-bound range; widening the bind is
  the operator's explicit act.

## Migration plan

None. `setup` replaces existing `serena` entries of the same name with the role's shape.

## Open questions

None.
