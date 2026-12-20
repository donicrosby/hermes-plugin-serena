## Purpose

Two requirements added to dashboard-management by the sidecar-bootstrap change: where the sidecar's Serena configuration lives, and which of its keys the plugin owns so the classic tools appear for the configured repositories.

## ADDED Requirements

### Requirement: The sidecar's Serena configuration is resolved as Serena resolves it
Every read and write of the sidecar's Serena configuration SHALL address `serena_config.yml` in the directory Serena itself uses: `SERENA_HOME` when the container's environment sets it, else the home directory's `.serena`.

#### Scenario: an image that sets SERENA_HOME
- **WHEN** the container's environment sets `SERENA_HOME`
- **THEN** the configuration is read from and written under that directory

#### Scenario: a container that uses the home directory
- **WHEN** the container's environment does not set `SERENA_HOME`
- **THEN** the configuration is read from and written under `$HOME/.serena`

### Requirement: The sidecar's configuration selects the classic tools and trusts the repositories
`setup` and `up` SHALL set `agent_interface` to `tools` in the sidecar's Serena configuration and SHALL make `trusted_project_path_patterns` list every configured repository's checkout and its worktrees directory, leaving every other line of the file as it is; when both already hold those values nothing is written for them.

#### Scenario: a configuration from the image's template
- **WHEN** the file holds `agent_interface: REPL` and an empty trust list
- **THEN** afterwards it holds `agent_interface: tools`, the trust list names each repository's checkout and its worktrees directory under `/**`, and no other line changed

#### Scenario: already set
- **WHEN** both keys already hold those values
- **THEN** the file's bytes are unchanged

#### Scenario: the running shared instance
- **WHEN** the shared instance starts with that configuration
- **THEN** its dashboard reports the project as trusted and the classic tool set, not `serena_repl`
