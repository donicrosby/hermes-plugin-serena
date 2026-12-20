# serena-mcp-declaration Specification

## Purpose

The manifest and the MCP server declaration that make the repository installable as a portable Agent Plugins package and start the Serena server for every session while it is enabled, together with what the README must tell a user before and after enabling it.

## Requirements

### Requirement: Portable package manifest

The package SHALL declare itself in a root `plugin.json` under the Agent Plugins 1.0.0 schema with the name `serena`, and SHALL NOT ship a `plugin.yaml`, a `config.yaml` or any Python module.

#### Scenario: The host validates the package

- **WHEN** `hermes plugins validate` runs on the repository root
- **THEN** it reports no error, and `hermes plugins list` shows a package named `serena`

#### Scenario: No native plugin remains

- **WHEN** the repository's tracked files are listed
- **THEN** none matches `*.py`, `plugin.yaml` or `config*.yaml`

### Requirement: Stdio server declaration

The package SHALL declare one MCP server named `serena` in a root `mcp.json` as a stdio entry whose command is `uvx` and whose arguments pin `serena-agent==2.1.0`, start the server in stdio mode with the `ide` context and the `tools` agent interface, no startup project, and open no browser.

#### Scenario: Launch line

- **WHEN** the `serena` entry of `mcp.json` is read
- **THEN** its type is `stdio`, its command is `uvx`, and its arguments are exactly `--from serena-agent==2.1.0 serena start-mcp-server --context ide --agent-interface tools --open-web-dashboard=false`

#### Scenario: Hermes extension declares a timeout only

- **WHEN** the `com.nousresearch.hermes` extension of `plugin.json` is read
- **THEN** it names the server `serena` with a tool-call `timeout` of 300 seconds and no other key

#### Scenario: Live tool list matches the ide context and the tools interface

- **WHEN** the declared command runs with the declared environment and answers `tools/list` over stdio
- **THEN** `activate_project` and `find_symbol` are among the tools, and none of `read_file`, `list_dir`, `find_file`, `execute_shell_command` and `create_text_file` is

### Requirement: Runtime state under plugin data

The server's data directory and the launcher's caches SHALL be placed under `${PLUGIN_DATA}` through the entry's `env`, so that a gateway restart which loses its home directory loses no server package, interpreter, configuration or language-server files.

#### Scenario: Environment entries

- **WHEN** the `serena` entry's `env` is read
- **THEN** it sets `SERENA_HOME`, `UV_CACHE_DIR` and `UV_PYTHON_INSTALL_DIR`, each to a path beginning with `${PLUGIN_DATA}/`, and no other variable

#### Scenario: Fresh home directory keeps the warm state

- **WHEN** the declared command has run once against a data directory and runs again with an empty home directory and the same data directory
- **THEN** it answers `tools/list` without downloading the server package or an interpreter

### Requirement: README tells the user what the host does

The README SHALL document the `uv` prerequisite the package does not satisfy, how the host switches the server and its individual tools on and off, that the connectors page lists a package-provided server's tools read-only, that one project is active per gateway, and that a same-name entry in the host's configuration replaces the package's server.

#### Scenario: Prerequisite named

- **WHEN** the README is read
- **THEN** its requirements section names `uv` on the PATH of the process that starts MCP servers and says the package does not install it

#### Scenario: Tool switching named

- **WHEN** the README is read
- **THEN** it names the connectors page for the server switch, `/mcp` and `hermes mcp configure serena` for individual tools, and says the connectors page lists the tools read-only

#### Scenario: Shadowing entry named

- **WHEN** the README is read
- **THEN** its migration section says a `serena` entry in the host's `mcp_servers` configuration wins over the package and names the configuration file it lives in
