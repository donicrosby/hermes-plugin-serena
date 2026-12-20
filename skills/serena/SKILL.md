---
name: serena
description: Use when coding with Serena's MCP tools or managing its instances. Symbol-level navigation and edits before text search.
---

# Serena in Hermes

Serena gives the agent an IDE's view of a codebase over MCP: symbols and their
references instead of lines and text matches. Every coding profile carries the
`serena` MCP server. This skill says how to use the tools well and how to
manage the instances.

## Instances

- The orchestrator profile shares one read-only instance over HTTP that
  indexes the main checkout.
- Each worker session runs its own edit-capable instance bound to its
  worktree; it ends with the session.
- `hermes serena status` (or `/serena status`) lists every live instance with
  its project path, port, dashboard URL and tool count.

## Tool rules

1. Navigate by symbol first: `get_symbols_overview` for a file's outline,
   `find_symbol` for a definition with its body, `find_referencing_symbols`
   for the callers. Text search comes after, for what is not a symbol.
2. Edit by symbol: `replace_symbol_body` for a body, `rename_symbol` for a
   name (it updates every reference in one call). Fall back to file edits for
   prose, configuration and generated code.
3. `search_for_pattern` is for text that is not a symbol: strings, config
   keys, comments.
4. The shared instance refuses edits by design. A worker's instance edits its
   own worktree freely.
5. The first call on a fresh index waits for the language server: tens of
   seconds on a large repository, fast afterwards. That first wait is not a
   hang; do not start a second instance to avoid it.
6. After an edit, `get_diagnostics` reports what the language server sees,
   which is more than a linter does.

## Management

- `hermes serena setup [--dry-run]` creates and configures the settings on
  first run, brings the sidecar up when an image is configured (pulling it
  when the host lacks it), then wires every configured profile. It is
  idempotent; run it again after the plugin's `config.yaml` changes.
  `hermes serena config` reruns the questions prefilled.
- `hermes serena up [--yes] [--publish]` creates the sidecar from the
  configured image (pulling it when the host lacks it; `--publish` publishes
  the dashboard range at creation) and reports the shared endpoint; it prints
  the `serena_bin` to set when the image keeps Serena off `docker exec`'s
  path. `hermes serena down [--yes]` removes the sidecar.
- `hermes serena dashboard [PROJECT [--port PORT]] | on [--yes] | off [--yes]`
  prints dashboard URLs, or publishes or withdraws the port range on the
  docker host. The recreation interrupts live instances, so it needs `--yes`.
- `hermes serena stop PROJECT [--port PORT]` shuts down a stale instance
  through its dashboard.
