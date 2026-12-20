## Purpose

One requirement added to profile-wiring by the sidecar-bootstrap change: what `setup` says when the sidecar does not exist.

## ADDED Requirements

### Requirement: Setup names the fix when the sidecar is missing
When the configured container does not exist, `setup` SHALL report that the Serena configuration was not touched and name `hermes serena up` as the step that creates the sidecar, and SHALL exit 1.

#### Scenario: no container of the configured name
- **WHEN** `setup` runs and no container of the configured name answers
- **THEN** the profiles are wired as planned, the sidecar's configuration is reported as untouched with `hermes serena up` named as the fix, and the exit code is 1
