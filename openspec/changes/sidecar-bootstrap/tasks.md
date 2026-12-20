## 1. Settings and the configuration path

- [ ] 1.1 Add `image`, `network`, `serena_home` and `shared.project` to the settings and the example file — gate: unit tests cover the defaults (all optional, the shared project falling back to the first repository) and the validation of each
- [ ] 1.2 Resolve the sidecar's Serena configuration as Serena does: `SERENA_HOME` when the image sets it, else the home directory's `.serena` — gate: the read and write commands carry both spellings; a live read succeeds against the existing sidecar and against a one-off container of the published image

## 2. Bootstrap

- [ ] 2.1 Write `bootstrap.py`: the derived definition, the command, the home preparation, the read-only seed — gate: unit tests with a fake runner check the run arguments (name, network, restart policy, mounts at identical paths, environment, image, command), the template read through a one-off container, the seeding rules
- [ ] 2.2 Write `up` and `down`: the image check and pull, the existing-container cases, the verification — gate: unit tests with a fake runner cover a first run, an image already present, a container on the configured image, a container on another image with and without `--yes`, a pull failure, an endpoint that never answers, and `down` with and without `--yes`
- [ ] 2.3 Wire `up` and `down` into the command group and make `setup` name `up` when the sidecar is missing — gate: the parser lists both; a unit test proves the hint

## 3. Live

- [ ] 3.1 Run `up` against the published image on the deployment after the operator's go — gate: the container runs the configured image, the shared endpoint answers, `status` lists the shared instance with its dashboard URL

## 4. Close

- [ ] 4.1 Document the settings and the two commands in the README and the skill — gate: every setting in `config.example.yaml` has its line in the README
- [ ] 4.2 Run `scripts/openspec-validate.sh` and `uvx --from pre-commit pre-commit run --all-files`, commit, push — gate: `openspec: OK`, every hook `Passed`, the push scan clean, and `hermes plugins update` on the installed copy lands the new head
