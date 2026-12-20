## Purpose

The first-run question flow: `setup` seeds the settings file from the example when none exists and asks for the deployment's values, on the terminal or through choice prompts, then hands over to the ordinary setup.

## ADDED Requirements

### Requirement: Setup seeds a missing settings file and runs the flow
When `config.yaml` is absent beside the manifest, `setup` SHALL copy `config.example.yaml` to `config.yaml`, run the configuration flow, write the answers to the file, show the file, and then continue with the ordinary setup.

#### Scenario: first run
- **WHEN** `setup` runs with no `config.yaml` and the surface can ask
- **THEN** the file is seeded from the example, the flow's answers replace its values, the file is printed, and the profiles are wired as the ordinary setup does

#### Scenario: dry run with no file
- **WHEN** `setup --dry-run` runs with no `config.yaml`
- **THEN** it writes nothing, says that `setup` without `--dry-run` creates and configures the file, and exits 1

### Requirement: Questions follow the surface
On the CLI the flow SHALL prompt on the terminal with the default shown, an empty answer keeping it; through `/serena` it SHALL ask with a choice prompt, the default first; the CLI without a terminal SHALL print that it needs one and how to proceed by hand, and exit 1.

#### Scenario: terminal keeps the defaults on empty answers
- **WHEN** every answer on the terminal is empty
- **THEN** every question took its default and the written file holds them

#### Scenario: no terminal
- **WHEN** `setup` runs on the CLI without a terminal and no `config.yaml`
- **THEN** it prints the example file to copy and exits 1 without writing anything

#### Scenario: the chat cannot answer
- **WHEN** the choice prompt returns nothing
- **THEN** the flow stops, writes nothing and exits 1

### Requirement: The flow asks what differs per deployment
The flow SHALL ask how Serena runs — an image the plugin brings up, or an existing container — and for the image the image, the network and the Serena home; then at least one repository's path, name and worktrees directory; the shared URL and project; which profiles run the launcher; and the dashboard host and port range. Every question SHALL carry the current value or the example's as its default.

#### Scenario: image mode
- **WHEN** the operator chooses the image
- **THEN** the questions cover the image, the network, the home and the container name, and the written file sets `image`, `network`, `serena_home` and `container`

#### Scenario: existing container
- **WHEN** the operator chooses an existing container
- **THEN** only the container name is asked of the sidecar, and the written file leaves `image`, `network` and `serena_home` unset

#### Scenario: repositories
- **WHEN** the operator names a repository path
- **THEN** its name defaults to the directory's name, its worktrees directory to the example's, and the flow offers to add another until declined

#### Scenario: profiles
- **WHEN** the profile question is reached
- **THEN** the default lists every profile found under the home besides the orchestrator, and an answer names the workers

### Requirement: The network suggestion is the gateway's own network
The flow SHALL suggest, as the default for `network`, the first user-defined network the gateway's container is on, read through the docker socket; `bridge`, `host` and `none` SHALL never be suggested, and when the socket cannot answer the default SHALL be empty and the question SHALL say the gateway reaches the sidecar by name.

#### Scenario: the gateway sits on one user-defined network
- **WHEN** the gateway's container is on `bridge` and one user-defined network
- **THEN** the suggested default is that user-defined network

#### Scenario: the socket cannot answer
- **WHEN** the gateway's container cannot be inspected
- **THEN** the default is empty and the question explains why the network matters

### Requirement: The written file loads back as the settings asked
The flow SHALL write `config.yaml` so that loading it yields exactly the settings the questions produced, keeping the example's values for every key it did not ask about.

#### Scenario: round trip
- **WHEN** the flow writes the file after the answers
- **THEN** loading the file gives those answers, and a key the flow does not ask about holds the example's value

### Requirement: Config reruns the flow prefilled
`hermes serena config` SHALL run the same flow with every question's default taken from the current `config.yaml`, write the file, and wire the profiles.

#### Scenario: current values are the defaults
- **WHEN** `config` runs on an existing file
- **THEN** every question's default is the file's current value and empty answers leave the file's values unchanged
