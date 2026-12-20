## Purpose

Wiring of the `serena` MCP server and of this plugin into every coding-agent profile, by role, idempotently, with every deployment value taken from the plugin's configuration.

## ADDED Requirements

### Requirement: Setup registers the MCP server by role
`hermes serena setup` SHALL write a `serena` entry under `mcp_servers` in the orchestrator profile's configuration with the shared instance URL, and in each worker profile's configuration with `python3` as the command, the launcher's path as the first argument and the resolved settings as the remaining arguments, replacing any existing `serena` entry.

#### Scenario: orchestrator profile gets the shared instance
- **WHEN** setup runs with a configuration that names an orchestrator profile and a shared URL
- **THEN** that profile's `mcp_servers.serena` is an HTTP entry whose URL is the shared URL

#### Scenario: worker profile gets the launcher
- **WHEN** setup runs with a configuration that names a worker profile, a container and at least one repository
- **THEN** that profile's `mcp_servers.serena` runs `python3` with the launcher's path first, followed by arguments that name the container, every repository's path and worktrees directory, and the context

#### Scenario: profile under exclude is untouched
- **WHEN** a profile is named under exclude, even when it is also named as orchestrator or worker
- **THEN** its configuration is neither read for comparison nor written

### Requirement: Setup enables the plugin in every profile it wires
Setup SHALL add the plugin's name to `plugins.enabled` through the platform's own plugin enablement in every profile it writes an MCP entry into, when the name is not already there.

#### Scenario: plugin enabled where it was missing
- **WHEN** a profile that setup writes has a `plugins.enabled` list without the plugin's name
- **THEN** setup enables the plugin there and reports that profile as changed

#### Scenario: plugin already enabled
- **WHEN** a profile that setup writes already lists the plugin's name
- **THEN** setup leaves the list as it is and reports that profile as already matching

### Requirement: Setup is idempotent
A second setup run with unchanged settings SHALL write nothing, report every profile as already matching, and exit 0.

#### Scenario: second run changes nothing
- **WHEN** setup runs twice in a row with the same configuration
- **THEN** the second run writes no file, reports every profile as already matching, and exits 0

### Requirement: Dry run changes nothing
`setup --dry-run` SHALL print, per profile, the entry and the enablement it would write or that already matches, write no file, and exit 0 when the settings are valid.

#### Scenario: dry run leaves every file untouched
- **WHEN** setup runs with `--dry-run`
- **THEN** every profile's configuration file keeps its bytes and the output names each profile with its planned or matching state

### Requirement: Invalid settings stop setup before any write
Setup SHALL validate its settings before writing and exit 1 without writing when the configuration file is missing, a named profile's directory does not exist, or a worker profile is configured with no repository; the output SHALL name the problem and, for a missing file, the example to copy.

#### Scenario: missing configuration file
- **WHEN** `config.yaml` is absent beside the manifest
- **THEN** setup prints the path of `config.example.yaml` to copy and exits 1

#### Scenario: unknown profile
- **WHEN** a configured profile has no configuration directory
- **THEN** setup names the profile and exits 1 before writing anything

### Requirement: Setup applies the dashboard configuration
Setup SHALL apply the dashboard configuration change that the dashboard-management capability defines and report its result as one line of its report.

#### Scenario: dashboard configuration is part of the report
- **WHEN** setup runs successfully
- **THEN** the output includes a line stating whether the sidecar's Serena configuration was changed or already matched
