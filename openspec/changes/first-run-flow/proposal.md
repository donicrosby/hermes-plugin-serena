# Proposal: first-run-flow

## Why

`setup` refuses to run without `config.yaml`, and a new installation has none: the example file is
the only starting point, and its values — the sidecar, the repositories, the profiles — are exactly
what differ per deployment. Every operator re-derives them by reading the example and editing it by
hand before the plugin does anything.

## What Changes

- `hermes serena setup` with no `config.yaml` seeds the file from `config.example.yaml` and runs a
  question flow: how Serena runs (an image the plugin brings up, or an existing container), the
  repositories, the shared instance, which profiles get the tools, and the dashboards. It writes
  the file, shows it, and then continues with the ordinary setup.
- `hermes serena config` runs the same flow on an existing file, every question prefilled with the
  current value.
- Questions follow the surface: terminal prompts with defaults for the CLI, choice prompts for
  `/serena` in a chat; the CLI without a terminal prints how to proceed and exits 1.
- The network question suggests the network the gateway itself is on, read through the docker
  socket.
- `up` takes `--publish` to publish the dashboard range when it creates the sidecar, and the
  executable path it discovers is written back to `serena_bin` before the profiles are wired.

## Impact

- New capability: `first-run-flow`. `sidecar-bootstrap` gains the `--publish` requirement and the
  write-back; `profile-wiring` gains the missing-file behaviour in place of its refusal.
- The README's install path becomes: install, `hermes serena setup`, restart the gateway.

## Non-goals

- Editing single keys (`hermes config set serena.*` style); the flow edits the whole file or
  nothing.
- Language-server setup inside the image.
- Proving the running sidecar end to end inside the flow; `status` does that afterwards.
