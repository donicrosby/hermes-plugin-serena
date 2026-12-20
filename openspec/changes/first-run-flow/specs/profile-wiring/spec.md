## Purpose

The profile-wiring delta of the first-run-flow change: a missing settings file no longer stops setup, so the requirement that refused it gives way to one that refuses only invalid settings.

## REMOVED Requirements

### Requirement: Invalid settings stop setup before any write

## ADDED Requirements

### Requirement: Invalid settings stop setup before any profile is written
Setup SHALL validate its settings before writing and exit 1 without writing when a named profile's directory does not exist or a worker profile is configured with no repository; the output SHALL name the problem. A missing settings file is handled by the first-run-flow capability instead.

#### Scenario: unknown profile
- **WHEN** a configured profile has no configuration directory
- **THEN** setup names the profile and exits 1 before writing anything

#### Scenario: workers without a repository
- **WHEN** worker profiles are configured and no repository is
- **THEN** setup names the setting and exits 1 before writing anything
