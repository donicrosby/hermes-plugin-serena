---
name: serena
description: Use when reading, navigating or editing code by symbol in a repository through Serena's MCP tools — outline a file, find a symbol's definition, declaration, implementations or references, rename across the codebase, replace a symbol's body, insert beside a symbol, delete an unreferenced symbol, read a file's diagnostics — before falling back to text search and line-based edits in code its language server covers. Activate the project by absolute path first.
metadata:
  version: "1"
---

# Serena from Hermes

Serena gives this session an IDE's view of a project over MCP: symbols and their
relationships, through the project's language server. Its tools are
`mcp__serena__<name>` and carry the server's own names below. The server runs with
Serena's `ide` context, so it has no file, directory or shell tools: use the host's
`read_file`, `search_files`, `patch` and `terminal` for those, and Serena for what
they cannot do — every reference of a symbol, a rename everywhere, one definition
edited in place.

## Activate the project before any symbol tool

1. Call `initial_instructions` once per chat. Its manual ends with a session id; keep it.
2. The project is the repository root: the outermost directory holding a `.git`. In a
   git worktree that is the worktree's own root. Pass an absolute path.
3. Call `activate_project` with that path and the session id; it is the only tool that
   takes one. The first activation creates the project (a `.serena/project.yml`
   appears inside it) and starts its language servers; later activations reuse it.
4. Every session of this gateway shares one Serena process, and the active project
   belongs to the process, not to the session id: another chat can switch it. When
   `get_current_config` shows another project active, or a symbol tool answers that
   none is, activate again. Re-activation restarts the language servers; the first
   query afterwards is slow.

## Read by symbol

- `get_symbols_overview` — a file's outline at a chosen depth. Read it before a file
  you do not know.
- `find_symbol` — definitions by name path (`Class.method`), with the body on request;
  `include_kinds` separates a definition from a reference.
- `find_referencing_symbols` — every use of a symbol. Run it before changing or
  deleting anything.
- `find_declaration`, `find_implementations` — where a symbol is declared; what
  implements an interface.
- `get_diagnostics_for_file` — the language server's view of a file after an edit.
- `search_for_pattern` — Serena's project-scoped search when the symbol index does not
  fit the question. The host's search is fine for everything else.

## Edit by symbol

- `replace_symbol_body` — swap a whole definition's body.
- `insert_after_symbol`, `insert_before_symbol` — add a member or a sibling
  definition at the right place.
- `rename_symbol` — rename across the codebase; every reference moves with it.
- `safe_delete_symbol` — remove a definition that nothing references.
- `replace_content`, `replace_in_files` — pattern replacement in one file or across
  many when no symbol fits. Prefer the host's `patch` for one known location.

## What to leave alone

- `onboarding`, `initial_instructions` and the memory tools are Serena's own
  onboarding and memory. The host's memory and skills are the ones to use; skip
  Serena's onboarding unless the user asks for it.
- A tool missing from the list was switched off by the user through the host. Use
  the host's tools for that step instead of asking for it back.
- A symbol tool needs the file's language server; the first use of a language
  downloads it under Serena's data directory. When a tool reports an unknown
  language, check `get_current_config` before retrying.
