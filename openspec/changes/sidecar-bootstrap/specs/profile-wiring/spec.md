## Purpose

The profile-wiring delta of the sidecar-bootstrap change: setup brings the sidecar up before it wires anything, so profiles are never pointed at a container that does not exist.

## ADDED Requirements

### Requirement: Setup brings the sidecar up before it wires the profiles
When an image is configured and no container of the configured name exists, `setup` SHALL offer to pull the image and create the sidecar before any profile is wired, and SHALL exit 1 without wiring anything when the offer is declined; when a container exists on another image it SHALL offer to recreate it and otherwise wire the profiles to the container that exists.

#### Scenario: no container, image configured
- **WHEN** `setup` runs with an image configured and no container of that name, and the offer is accepted
- **THEN** the image is pulled when the host lacks it, the sidecar is created, the profiles are wired to it, and the sidecar's dashboard keys are set

#### Scenario: the offer is declined
- **WHEN** the offer is declined
- **THEN** `setup` exits 1 and no profile is wired

#### Scenario: a container on another image
- **WHEN** the container exists and runs another image
- **THEN** `setup` offers to recreate it from the configured image, and wires the profiles to the container that exists when the offer is declined

#### Scenario: no image and no container
- **WHEN** `setup` runs with no image configured and no container of the configured name
- **THEN** it names the fix — set an image so `setup` can create the sidecar, or create a container of that name — exits 1, and wires nothing

#### Scenario: dry run
- **WHEN** `setup --dry-run` runs with an image configured and no container of that name
- **THEN** it prints that the sidecar would be brought up from the image, wires nothing, and exits 0
