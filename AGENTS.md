# Agent rules for this repository

These rules bind every session and every dispatched worker here. Read them before touching
anything.

## Before any change

- This repository is spec-first. Every change is an OpenSpec change under `openspec/changes/<id>/`,
  validated with `scripts/openspec-validate.sh` before any code is written. No validated change,
  no code.
- If `openspec/` is missing, or `git ls-files openspec | head -1` prints nothing, stop: the store
  must be present and committed before work starts.
- Run `openspec list` first. An active change that already covers the work is resumed, never
  proposed again.
- Load the `spec-team-openspec` skill before authoring or applying a change. It outranks the
  upstream openspec skills.

## Where work happens

- Dispatched work happens in the task's worktree under `wt/`, never in the main checkout.
- Only the orchestrator lands: fast-forward merge, then remove the worktree and the caches it
  created.
- Investigation artifacts live outside the repository: probe output, scratch scripts, logs and
  session residue are never committed.

## Package

- This repository is a portable Agent Plugins v1 package: `plugin.json`, `mcp.json` and
  `skills/*/SKILL.md` at the root. There is no Python, no `plugin.yaml` and no `config.yaml`.
  A new component is one of those three or a document.
- `mcp.json` declares the server as a stdio entry. `command` is one executable token resolved
  on the gateway's PATH; the package documents that prerequisite and never installs it. Every
  path in `args` and `env` begins with `${PLUGIN_ROOT}` or `${PLUGIN_DATA}`; the gateway's
  home directory is not assumed to persist.
- The server package is pinned by version in `mcp.json`. A pin moves together with a re-run of
  the live tool-list probe, and the launch-line scenario of the spec moves with it.
- No credential, and no host, path, container, user or profile that exists only on one machine,
  appears in any file. A user's variable is forwarded only as `"NAME": "${NAME}"`.
- A change to the launch line, the environment or the manifest is a spec change first: the
  scenarios of `serena-mcp-declaration` name the exact arguments.

## Commits

- Commit identity is `Doni Crosby <doni@crosby.email>` for both author and committer. Set
  `user.name` and `user.email` in the repository; never rely on a global setting or a
  `noreply` address.
- Subject in the imperative, 72 characters or fewer; the body says why.
- Run `scripts/openspec-validate.sh`, `scripts/validate-plugin.sh` and
  `uvx --from pre-commit pre-commit run --all-files` before every commit. Warnings count as
  failures.

## Hygiene

- No hostnames, user names, addresses, container names or paths that exist only on one machine in
  any committed file. Examples read as examples.
- No dated comments, session narration, task identifiers, board names, numbered decision labels or
  review history in committed documents.
- A script is committed only when a person would run it on their own system to build, test or
  regenerate part of the repository.
