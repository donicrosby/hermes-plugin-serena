# Tasks

## 1. Package files

- [x] 1.1 Write `plugin.json`: name `serena`, Agent Plugins 1.0.0 schema, and a `com.nousresearch.hermes` extension that names the server with a tool-call timeout and nothing else — gate: `hermes plugins validate` on the repository root reports no error.
- [x] 1.2 Write `mcp.json`: one stdio entry named `serena` with the command, the pinned arguments and the three `${PLUGIN_DATA}` environment entries — gate: a JSON parse shows exactly the type, command, args and env the spec names, and `hermes plugins validate` still reports no error.
- [x] 1.3 Probe the declared launch live: run the entry's command with the entry's environment from `mcp.json` against a scratch data directory, send `initialize` and `tools/list` over stdio, and keep the transcript outside the repository — gate: `activate_project` and `find_symbol` are listed and the five `ide` exclusions are not.
- [x] 1.4 Probe the data-directory persistence: run the same launch a second time with an empty home directory and the same data directory — gate: the second run answers `tools/list` and the launcher's output shows no package or interpreter download.
- [x] 1.5 Rewrite `README.md`: what the package provides, install, the `uv` prerequisite, tool switching (connectors page read-only; `/mcp`; `hermes mcp configure serena`), the one-project property, configuration under `SERENA_HOME`, migration — gate: every claim about the host is checked against the host's documentation or the probes above, and the README scenarios of `serena-mcp-declaration` hold.

## 2. Skill and repository

- [x] 2.1 Rewrite `skills/serena/SKILL.md`: when to use Serena, activate first by absolute path, activate again when the active project differs, navigate and edit by symbol, name tools by their server names, no instance management — gate: every tool name in the skill is in the probe's tool list, and a case-insensitive search for `sidecar`, `dashboard` and `launcher` finds nothing.
- [x] 2.2 Delete every Python module, `plugin.yaml`, `config.yaml`, `config.example.yaml` and `tests/`; trim `.gitignore` — gate: `git ls-files '*.py' plugin.yaml 'config*.yaml'` prints nothing.
- [x] 2.3 Rewrite `AGENTS.md` for a package with no code: the manifest and declaration invariants, the committed gates, the hygiene rules — gate: no sentence names a module or file the package no longer has.
- [x] 2.4 Add `scripts/validate-plugin.sh` running `hermes plugins validate` on the repository root, failing with a reason when `hermes` is not on PATH, and hook it into `.pre-commit-config.yaml` beside the spec gate and file hygiene — gate: `pre-commit run --all-files` reports `Passed` for every hook and `Skipped` for none.
- [x] 2.5 Run `scripts/openspec-validate.sh` and `pre-commit run --all-files`, then commit — gate: both exit 0 with no warning line.

## Workflow follow-up

- Open the pull request. After it is approved and merged, archive this change through the CLI with `--yes`, then run the spec gate over the store.
