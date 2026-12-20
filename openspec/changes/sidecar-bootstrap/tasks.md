## 1. Settings and the configuration path

- [x] 1.1 Add `image`, `network`, `serena_home` and `shared.project` to the settings and the example file — gate: unit tests cover the defaults (all optional, the shared project falling back to the first repository) and the validation of each — met: `tests/test_config.py` (`test_example_file_loads_with_its_profiles_present`, `test_image_settings_are_optional_and_validated`)
- [x] 1.2 Resolve the sidecar's Serena configuration as Serena does: `SERENA_HOME` when the image sets it, else the home directory's `.serena` — gate: the read and write commands carry both spellings; a live read succeeds against the existing sidecar and against a one-off container of the published image — met: `tests/test_serena_config.py`; live reads succeeded against the sandbox-image sidecar and, through `setup`, against the published image's sidecar
- [x] 1.2a The read and write commands carry both spellings, and a live read succeeds against the existing sidecar — met: `tests/test_serena_config.py` checks the command text; `docker exec colcheia-serena sh -c 'cat "${SERENA_HOME:-$HOME/.serena}/serena_config.yml"'` answered with the dashboard keys

## 2. Bootstrap

- [x] 2.1 Write `bootstrap.py`: the derived definition, the command, the home preparation, the read-only seed — gate: unit tests with a fake runner check the run arguments (name, network, restart policy, mounts at identical paths, environment, image, command), the template read through a one-off container, the seeding rules — met: `tests/test_bootstrap.py` (definition, command, home resolution, home preparation, read-only seed)
- [x] 2.2 Write `up` and `down`: the image check and pull, the existing-container cases, the verification — gate: unit tests with a fake runner cover a first run, an image already present, a container on the configured image, a container on another image with and without `--yes`, a pull failure, an endpoint that never answers, and `down` with and without `--yes` — met: `tests/test_bootstrap.py` (16 tests); the endpoint wait is `publish.verify`, shared with `dashboard on`
- [x] 2.3 Wire `up` and `down` into the command group and make `setup` bring the sidecar up before it wires any profile — gate: the parser lists both; unit tests prove nothing is wired without a sidecar and that a dry run prints the plan — met: `tests/test_cli.py` lists the subcommands; `tests/test_setup.py` proves nothing is wired and the dry run's plan; `tests/test_flow.py` covers the offers (`bring_up`)

- [x] 2.4 Make the sidecar's configuration select the classic tool interface and trust the configured repositories — gate: unit tests on a template-shaped file show `agent_interface: tools` and the trust list, and a second run changes nothing — met: `tests/test_serena_config.py` (`test_reconcile_selects_the_classic_interface_and_trusts_the_repositories`, the list block in every spelling)
- [x] 2.5 Resolve the executable before the sidecar's command is built, write it back, recreate a same-image sidecar that is not running, and print the log tail when the endpoint never answers — gate: unit tests with a fake runner cover each — met: `tests/test_bootstrap.py` (located before the build, written back, recreated only with `--yes`, log tail on failure), `tests/test_flow.py` (`bring_up` asks before recreating)

## 3. Live

- [x] 3.1 Run `up` against the published image on the deployment after the operator's go — gate: the container runs the configured image, the shared endpoint answers, `status` lists the shared instance with its dashboard URL — met: `colcheia-serena` runs `ghcr.io/oraios/serena:latest`, the endpoint answered, `status` lists the shared instance (11 classic tools, trusted) and two live worker instances (23 tools) with dashboard URLs on the published range; the first attempt crash-looped on a stale `serena_bin`, which is what 2.5 fixes

## 4. Close

- [x] 4.1 Document the settings and the two commands in the README and the skill — gate: every setting in `config.example.yaml` has its line in the README — met: the README's Configuration section covers the four groups, and its command table and the skill's Management section carry `up` and `down`
- [x] 4.2 Run `scripts/openspec-validate.sh` and `uvx --from pre-commit pre-commit run --all-files`, commit, push — gate: `openspec: OK`, every hook `Passed`, the push scan clean, and `hermes plugins update` on the installed copy lands the new head — met: pushed at `a759013`; the installed copy is on it
