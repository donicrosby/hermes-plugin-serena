# Proposal: sidecar-bootstrap

## Why

Every Serena process runs in one sidecar container, but the plugin only attaches to a container
that already exists: someone builds it, mounts the right directories, picks the network and writes
the command by hand. A deployment that starts from nothing, or wants to move to the published
Serena image, has no path from `config.yaml` to a running sidecar — and a sidecar that forgets a
mount or the Serena home is found out only when an instance fails to start.

## What Changes

- Settings for the sidecar as an image: `image`, `network`, `serena_home` and `shared.project`.
- `hermes serena up`: pulls the image when the host lacks it, prepares the Serena home on the host
  from the image's own configuration template, and creates the sidecar with every configured
  repository mounted at the same path, the shared instance as its command and the dashboard turned
  on. `--yes` replaces a container that runs a different image.
- `hermes serena down`: removes the sidecar, with `--yes`.
- `setup` names the fix when the sidecar does not exist: run `up`.
- The sidecar's Serena configuration is read from the directory Serena itself resolves:
  `SERENA_HOME` when the image sets it, else the home directory's `.serena`.

## Impact

- New capability: `sidecar-bootstrap`. `dashboard-management` and `profile-wiring` each gain one
  requirement: the path resolution and the missing-sidecar hint.
- Operational: `up --yes` on a container running another image, and `down --yes`, interrupt every
  live instance.
- The shared project is seeded read-only when it has no local override, so the orchestrator's
  instance cannot edit the main checkout.

## Non-goals

- Building an image, composing several containers, or publishing ports (that stays `dashboard on`).
- Pinning a digest: the image reference is used as written.
