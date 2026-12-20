## Purpose

One requirement added to dashboard-management by the sidecar-bootstrap change: where the sidecar's Serena configuration lives.

## ADDED Requirements

### Requirement: The sidecar's Serena configuration is resolved as Serena resolves it
Every read and write of the sidecar's Serena configuration SHALL address `serena_config.yml` in the directory Serena itself uses: `SERENA_HOME` when the container's environment sets it, else the home directory's `.serena`.

#### Scenario: an image that sets SERENA_HOME
- **WHEN** the container's environment sets `SERENA_HOME`
- **THEN** the configuration is read from and written under that directory

#### Scenario: a container that uses the home directory
- **WHEN** the container's environment does not set `SERENA_HOME`
- **THEN** the configuration is read from and written under `$HOME/.serena`
