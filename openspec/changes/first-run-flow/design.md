# Design: first-run-flow

## Context

The plugin runs in two places: the gateway process, where `/serena` is a slash command with choice
prompts through `ctx.ask_choice(question, choices)` (values or `{value, label, description}`, free
text through the prompt's own row, None when nothing can ask), and the CLI, where `hermes serena
setup` has a terminal or has not. The gateway container's hostname is its container id, so from
inside it the docker socket answers which networks the gateway is on.

## Goals

- One flow, one set of questions, behind both surfaces.
- The written file is the settings the questions produced, nothing more.
- The flow ends in the ordinary `setup`, which brings the sidecar up before it wires anything.

## Decisions

### One asking seam with two implementations

The flow talks to an `Ask` with three operations — choose, text, confirm. The terminal
implementation prints the question with its default and reads a line; the chat implementation
maps each operation onto `ctx.ask_choice`, with the default as the first choice and the prompt's free
row for a typed value. A scripted `Ask` serves the tests.

Discarded: separate flows per surface. The questions would drift.

### The example file is the seed, so defaults live in one place

A missing `config.yaml` is created from `config.example.yaml`; the flow then rewrites it from the
answers. The example stays the documentation of every key, and a value the flow does not ask about
keeps the example's.

### The network suggestion is read from the gateway's own container

The first user-defined network the gateway's container is on is the suggested default for
`network`; `bridge`, `host` and `none` are never suggested. When the socket cannot answer, the
question has no default and says why the network matters: the gateway reaches the sidecar by name.

### The discovered executable path is written back

`up` learns where the image keeps Serena when `serena_bin` is a bare name the container cannot
resolve. The flow writes that path into `serena_bin` and wires the profiles again, so the first
worker session does not fail on it.

### Setup brings the sidecar up before it wires the profiles

With an image configured and no sidecar, `setup` offers to pull the image and create the sidecar
first; a profile is never pointed at a container that does not exist. It then writes the
executable path the image reveals back into `serena_bin`, wires the profiles, sets the sidecar's
dashboard keys, and offers to publish the ports. When no image is configured and the container is
missing, nothing is wired and the fix is named.

Discarded: wiring first and bringing the sidecar up afterwards. Between the two steps every new
session would hold a launcher aimed at nothing.

### `--publish` publishes at creation

On a first run the sidecar is being created anyway, so publishing the dashboard range then costs
nothing; `dashboard on` would otherwise recreate the container a minute later.

## Risks and trade-offs

- A flow that asks too much is abandoned. It asks only what differs per deployment and prefills
  every question; `config` re-runs it at any time.
- Free text in chat depends on the prompt's own row; a surface without it keeps the default.

## Migration plan

None. An installation with a `config.yaml` is never asked anything unless it runs `config`.

## Open questions

None.
