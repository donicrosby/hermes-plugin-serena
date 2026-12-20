## 1. The flow

- [x] 1.1 Write `flow.py`: the `Ask` seam with the terminal and chat implementations — gate: unit tests with a scripted `Ask` run the flow to a written file and check every question was asked with its default — met: `tests/test_flow.py` (the scripted asker records every question and default; the chat asker's prompts and its stop are tested)
- [x] 1.2 Write the questions and the file writer: sidecar mode, container, image, network, home, repositories, shared instance, profiles, dashboards — gate: unit tests cover both modes, the detected-profile default, and that the written file loads back as the settings asked — met: `tests/test_flow.py` (image mode, existing container, repositories, detected profiles, round trip through the settings loader)
- [x] 1.3 Suggest the gateway's network from the docker socket — gate: a unit test with a fake runner checks the first user-defined network is suggested and the defaults never are — met: `test_gateway_network_is_the_first_user_defined_one`

## 2. Entry points

- [x] 2.1 `setup` seeds a missing file and runs the flow, then continues; `--dry-run` with no file writes nothing and says how to proceed; the CLI without a terminal says so and exits 1 — gate: unit tests cover the three cases — met: `tests/test_flow.py` (`FirstRunTests`: no terminal, dry run, first run configuring then wiring)
- [x] 2.2 Add `hermes serena config` for the prefilled flow — gate: the parser lists it; a unit test proves current values are the defaults — met: `tests/test_cli.py` lists seven subcommands; `test_config_reruns_the_flow_prefilled`

## 3. Bootstrap follow-through

- [x] 3.1 `up --publish` publishes the range at creation — gate: a unit test checks the binding in the run arguments — met: `tests/test_bootstrap.py` (`run_arguments` with the range) and the `--publish` flag on the command
- [x] 3.2 Setup writes the discovered executable path back before it wires the profiles — gate: a unit test with a fake runner checks the written value and that the sidecar is created first — met: `test_bring_up_pulls_first_and_writes_the_executable_path_back`, and the first-run test checks the creation precedes the wiring

## 4. Close

- [x] 4.1 Rewrite the README's install path around the flow and add `config` and `--publish` to the README and the skill — gate: the README's install steps name no manual file copy — met: the Install section is two commands, `setup` first; the command table and the skill carry `config` and `--publish`
- [x] 4.2 Run `scripts/openspec-validate.sh` and `uvx --from pre-commit pre-commit run --all-files`, commit, push — gate: `openspec: OK`, every hook `Passed`, the push scan clean — met: in the landing commit
