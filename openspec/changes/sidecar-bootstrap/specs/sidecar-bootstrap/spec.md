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
`up` SHALL exit 0 only when the container is running and the shared MCP endpoint answers within the timeout; otherwise it SHALL exit 1 and print the container's state and the endpoint it tried.

#### Scenario: endpoint never answers
- **WHEN** the endpoint does not answer within the timeout
- **THEN** `up` exits 1 and names the state and the endpoint

### Requirement: Up reports where the image keeps Serena's executable
After the sidecar runs, `up` SHALL check that the configured executable resolves inside it; when it does not, `up` SHALL locate the executable through the image's own entrypoint and print the `serena_bin` setting that makes per-worktree instances start.

#### Scenario: the executable is not on the container's path
- **WHEN** `serena_bin` names a bare command the container cannot resolve and the image's entrypoint can
- **THEN** the output prints the absolute path to set as `serena_bin`, and the exit code stays that of the shared instance's check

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
