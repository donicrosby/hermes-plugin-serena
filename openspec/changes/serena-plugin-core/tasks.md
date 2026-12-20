## 1. Command surface and settings

- [x] 1.1 Write `__init__.py` registering `/serena` and `hermes serena` behind one handler, and `cli.py` parsing the four subcommands — gate: `python3 -m hermes_cli.main serena --help` lists them; a unit test proves an unknown subcommand prints usage and exits 2 — met: the parser's help lists all four under the gateway's interpreter, with every `register` call bound against the real `PluginContext` signatures; `tests/test_cli.py` (5 tests)
- [x] 1.2 Write `config.py` loading `config.yaml` with defaults and validating it — gate: unit tests cover defaults, a missing file, an unknown profile, a worker profile with no repository — met: `tests/test_config.py` (10 tests)

## 2. Profile wiring

- [x] 2.1 Write `setup.py`: the per-profile plan, the comparison with the existing entry, the write through the Hermes CLI, the report — gate: unit tests with a fake runner cover the orchestrator entry, a worker entry, an excluded profile, a second run writing nothing, `--dry-run` writing nothing, each validation failure — met: `tests/test_setup.py` (7 tests); the write goes through the platform's loader and saver with the profile's home, as design.md records
- [x] 2.2 Run `setup --dry-run` on the deployment and read the plan — gate: every configured profile is named with the expected entry and nothing is written — met: the dry run named the orchestrator (entry already matching, plugin to enable) and all five workers (launcher entry to write, plugin to enable), and wrote nothing

## 3. Worktree launcher

- [x] 3.1 Write `launcher.py`: arguments, task resolution with the parent-process fallback, the decision line, `docker exec -i` with the stdin pump — gate: unit tests with a fake runner cover resolution, a task without a worktree, a missing argument, end-of-file on stdin closing the child's stdin — met: `tests/test_launcher.py` (16 tests), including the working-directory and parent-process sources, the executable preflight and project-config seeding
- [x] 3.2 Prove the lifecycle against the sidecar with a real worktree — gate: after stdin closes no Serena process for the worktree remains in the container; after SIGKILL none remains within five seconds — met: with the repository itself as the project: end-of-file → exit 0 after 4 s with no process left; SIGKILL → none within 5 s; the instance killed first → exit 143 with no interpreter error

## 4. Dashboard management

- [x] 4.1 Write `serena_config.py` setting the dashboard keys in the sidecar's Serena configuration through `docker exec`, preserving every other line — gate: a unit test on a sample file shows the two lines as the only change; already-set keys leave the bytes unchanged — met: `tests/test_serena_config.py` (8 tests); applied live to the sidecar, which changed on the two lines only
- [x] 4.2 Write `dashboard.py`: the probe, the list, the selection and the shutdown — gate: unit tests with a fake fetcher cover two instances, none, an ambiguous project name, a shutdown that succeeds and one that is refused — met: `tests/test_dashboard.py` (12 tests); the gateway listed a live instance through its dashboard with project, port, URL, context and tool count
- [x] 4.3 Write `publish.py`: read the container definition, recreate it with or without the port range, verify the endpoint — gate: a unit test with a fake docker runner checks the run arguments carry the definition and the binding; `on` without `--yes` prints the plan and touches nothing — met: `tests/test_publish.py` (11 tests); live, `dashboard on` without `--yes` printed the binding and left the container untouched
- [ ] 4.4 Turn the dashboards on for the deployment: `dashboard on`, then `dashboard on --yes`, then `status` — gate: `status` lists the shared instance with its dashboard URL, and the URL answers from the docker host

## 5. Close

- [x] 5.1 Write the bundled skill with the usage rules for the Serena tools and register it — gate: the skill loads through `skill_view` under the plugin's namespace after install — met: `hermes-plugin-serena:serena` is listed among the session's skills after the install
- [x] 5.2 Run `scripts/openspec-validate.sh` and `uvx --from pre-commit pre-commit run --all-files`, then commit — gate: `openspec: OK` and every hook `Passed` — met: `openspec: OK` at the pinned release; both hooks `Passed` on the whole tracked tree
