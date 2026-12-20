## Purpose

Two requirements added to sidecar-bootstrap by the first-run-flow change: publishing at creation, and the executable path written back.

## ADDED Requirements

### Requirement: Up can publish the dashboard range at creation
`hermes serena up --publish` SHALL add the binding of the configured port range on the configured host interface to the sidecar it creates, so a first run needs no recreation.

#### Scenario: binding at creation
- **WHEN** `up --publish` creates the sidecar
- **THEN** the run arguments carry the port range published on the configured host interface

#### Scenario: the executable path is written back
- **WHEN** `up` discovers where the image keeps Serena's executable and the flow is running
- **THEN** `serena_bin` is set to that path in `config.yaml` and the profiles are wired again before the flow ends
