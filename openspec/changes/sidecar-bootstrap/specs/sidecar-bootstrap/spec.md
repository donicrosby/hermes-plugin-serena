## Purpose

Bringing the sidecar up from an image reference in the settings, so a deployment needs nothing but `config.yaml` to go from no container to a running shared instance.

## ADDED Requirements

### Requirement: Up creates the sidecar from the configured image
`hermes serena up` SHALL pull the configured image when the host lacks it, prepare the configured Serena home on the host, and run the sidecar: the configured name and network, a restart policy of unless-stopped, every configured repository and the shared project mounted at the same path, the configured environment, the Serena home mounted at the image's own home directory, and the shared instance as the command.

#### Scenario: first run
- **WHEN** no container of the configured name exists and the host lacks the image
- **THEN** the image is pulled, the container is created with that definition, and the output names the image and the endpoint

#### Scenario: image already present
- **WHEN** the host already has the image
- **THEN** nothing is pulled and the container is created

#### Scenario: a container of that name already runs the configured image
- **WHEN** the container exists and runs the configured image
- **THEN** `up` reports it, pulls nothing, creates nothing, and exits 0

#### Scenario: a container of that name runs another image
- **WHEN** the container exists and runs another image
- **THEN** without `--yes` `up` names both images and exits 0 without touching the container; with `--yes` it removes the container and creates it from the configured image

#### Scenario: a container of that name on the configured image is not running
- **WHEN** the container exists, runs the configured image and is not running
- **THEN** without `--yes` `up` names its state and exits 1 without touching it; with `--yes` it removes the container and creates it again

#### Scenario: no image configured
- **WHEN** `image` is not set
- **THEN** `up` says the setting is needed and exits 1

### Requirement: The Serena home is prepared on the host before the mount
`up` SHALL create the configured Serena home on the host when missing and, when it holds no `serena_config.yml`, write one from the image's own template with the dashboard enabled and listening on every interface; an existing file is changed on those two keys only.

#### Scenario: a fresh home directory
- **WHEN** the configured home directory holds no `serena_config.yml`
- **THEN** the template is read through a one-off container with no mount, the file is written with the dashboard keys set, and only then is the sidecar created

### Requirement: The sidecar's command is the shared instance
The sidecar's command SHALL be Serena's MCP server over streamable HTTP on every interface at the shared URL's port, with the shared project — the configured one, else the first repository — as the project, the configured context, the dashboard window not opened and the configured log level.

#### Scenario: command shape
- **WHEN** the container is created
- **THEN** its command is `serena start-mcp-server --transport streamable-http --host 0.0.0.0 --port <shared port> --project <shared project> --context <context> --open-web-dashboard false --log-level ERROR`

### Requirement: Up succeeds only when the new sidecar serves
`up` SHALL exit 0 only when the container is running and the shared MCP endpoint answers within the timeout; otherwise it SHALL exit 1, print the container's state and the endpoint it tried, and print the container's last log lines.

#### Scenario: endpoint never answers
- **WHEN** the endpoint does not answer within the timeout
- **THEN** `up` exits 1, names the state and the endpoint, and prints the container's last log lines

### Requirement: Up resolves the executable before it builds the sidecar's command
Before it creates the sidecar, `up` SHALL check that the configured executable resolves inside the image; when it does not, it SHALL locate the executable through the image's own entrypoint, use that path in the sidecar's command, write it to `serena_bin`, and report both.

#### Scenario: the executable is not on the image's path
- **WHEN** `serena_bin` names a path the image does not have and the image's entrypoint locates `serena`
- **THEN** the sidecar's command uses the located path, `serena_bin` holds it after `up`, and the output says so

### Requirement: The shared project cannot be edited through the shared instance
When the shared project has no `.serena/project.local.yml`, `up` SHALL write one with `read_only: true` before the container is created and SHALL never change an existing one; when the project path is not writable from where `up` runs, it SHALL print the file to create instead.

#### Scenario: fresh checkout
- **WHEN** the shared project has no local override
- **THEN** `.serena/project.local.yml` exists with `read_only: true` after `up`

#### Scenario: existing override
- **WHEN** the shared project already has a local override
- **THEN** `up` leaves it as it is

### Requirement: Down removes the sidecar on confirmation
`hermes serena down --yes` SHALL remove the configured container; without `--yes` it SHALL print what it would remove and exit 0.

#### Scenario: plan without --yes
- **WHEN** `down` runs without `--yes`
- **THEN** it names the container and exits 0 without removing it
