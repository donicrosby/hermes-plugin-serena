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

## Code

- `launcher.py` runs as a stdio MCP child of the gateway under a stripped environment. It uses the
  standard library only and takes its settings as arguments. The other modules run inside the
  gateway and may use what it ships.
- Every deployment value comes from the plugin's `config.yaml`; `config.example.yaml` documents it.
  Code never names a host, path, container, user or profile.
- Expected failures return a reason; the CLI prints it and exits nonzero. Nothing panics.
- Python 3.11 syntax. No runtime dependency beyond what the gateway already ships.

## Commits

- Commit identity is `Doni Crosby <doni@crosby.email>` for both author and committer. Set
  `user.name` and `user.email` in the repository; never rely on a global setting or a
  `noreply` address.
- Subject in the imperative, 72 characters or fewer; the body says why.
- Run `scripts/openspec-validate.sh` and `uvx --from pre-commit pre-commit run --all-files` before
  every commit. Warnings count as failures.

## Hygiene

- No hostnames, user names, addresses, container names or paths that exist only on one machine in
  any committed file. Examples read as examples.
- No dated comments, session narration, task identifiers, board names, numbered decision labels or
  review history in committed documents.
- A script is committed only when a person would run it on their own system to build, test or
  regenerate part of the repository.
