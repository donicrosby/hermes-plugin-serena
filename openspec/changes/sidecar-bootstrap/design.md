# Design: sidecar-bootstrap

## Context

The published Serena image (`ghcr.io/oraios/serena`, about 0.6 GB compressed; the `-maximal`
variant adds many language servers at several gigabytes) runs as root with
`WORKDIR /workspaces/serena` and sets `SERENA_HOME=/workspaces/serena/config` for its global
configuration. Its entrypoint activates its virtual environment and then runs its arguments, but
its `PATH` does not include that environment's bin directory: `docker run <image> serena …` works
through the entrypoint, while `docker exec` into the running container cannot run `serena` by
name. Its environment already carries what its language servers need (rustup, cargo, node), so a
sidecar built from it needs little beyond the mounts and a command. Serena resolves its home
directory from `SERENA_HOME` when it is set and from the home directory's `.serena` otherwise; the
plugin resolves the same way.

## Goals

- One command takes a deployment from `config.yaml` to a running shared instance.
- The definition the plugin writes for a bootstrapped sidecar is the same one `dashboard on`
  recreates from, so both paths agree.
- The orchestrator's shared instance stays read-only on a fresh deployment.

## Non-goals

- Image building, compose files, port publishing, digest pinning.

## Decisions

### The sidecar's definition is derived from the settings, never copied from a file

`up` derives name, image, network, restart policy, mounts, environment and command from
`config.yaml`. `dashboard on` later reads the running container's own definition and recreates it,
so the derived definition becomes the truth the moment the container exists.

Discarded: a compose file. It is a second artifact to keep in step with the settings, and the
plugin would still have to parse it to learn the mounts.

### Repositories are mounted at identical paths

The launcher passes the configured repository paths to `--project` inside the container, so the
container has to see each repository where the host has it. Every configured repository and the
shared project are bind-mounted read-write at the same path.

### The Serena home is prepared on the host before the mount exists

The image's configuration directory is the mount target, so once the home is mounted the image's
own template is hidden behind it. `up` reads the template through a one-off container with no
mount, writes it into the host directory when that holds no `serena_config.yml`, then sets the
dashboard keys there. An existing file is changed on those two keys only.

### The image's Serena home is read from the image's environment

`SERENA_HOME` from the image's environment is the mount target; without it, root's `.serena` is
used, which is Serena's own fallback for an image that runs as root.

### The shared instance is the container's command

The published image's default command is a shell, so the sidecar passes the full Serena command:
the MCP server over streamable HTTP on every interface at the shared URL's port, the shared
project, the configured context, no dashboard window, the configured log level.

### The main checkout stays read-only

A fresh deployment has no local override on the main checkout, and an instance without one edits
freely. When the shared project has no `.serena/project.local.yml`, `up` seeds `read_only: true`
there; an existing file is never changed. Where the project path is not writable from the process
that runs `up`, the file's content is printed for the operator to create.

### The pull is explicit and reported

`docker image inspect` decides whether the host has the image; `docker pull` runs otherwise, and
its tail is printed on failure so a registry refusal or an auth wall is visible.

### Up resolves the executable before it builds the sidecar's command

The published image's `PATH` omits its virtual environment, so a `serena_bin` carried over from
another image names a path the image does not have: the sidecar's own command would exit at once
and the endpoint it is verified by could never answer. `up` therefore probes the image for the
configured executable before it builds the command, locates `serena` through the image's
entrypoint when the probe fails, uses that path in the command and writes it back to `serena_bin`.

Discarded: discovering the path after the sidecar ran. A sidecar built on a wrong path never
reaches that step; it restarts in a loop while the plugin waits for an endpoint that cannot come.

### A sidecar that is not running is recreated, not reported as present

A container on the configured image that is restarting or has exited serves nothing, so `up`
treats it like a container on another image: it names the state and exits 1, or with `--yes`
removes it and creates it again. The endpoint check prints the container's last log lines on
failure, which is where a wrong command shows itself.

## Risks and trade-offs

- The maximal image is large (several gigabytes on disk); the choice of image is the operator's,
  and the settings accept the smaller image as readily.
- A container recreated from a different image loses whatever was written inside the old one
  outside the mounts. Accepted: the Serena home and the repositories are the only state that
  matters, and both are mounted.

## Migration plan

None. An existing sidecar built by hand keeps working; `up` only acts when its image differs from
the configured one, and asks before replacing it.

## Open questions

None.
