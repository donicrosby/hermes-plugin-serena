## Purpose

The stdio MCP command a worker profile runs: resolve the session's project, check the sidecar, and serve an edit-capable Serena instance for it from the sidecar container for exactly as long as the session lives.

## ADDED Requirements

### Requirement: Launcher resolves the session's project
The launcher SHALL resolve the project in this order: the worktree named after the task identifier in `HERMES_KANBAN_TASK`, when a configured repository holds it; else the working directory, when it lies inside a configured repository's worktrees directory or is its checkout; else the worktree named after a task identifier on the parent process's command line.

#### Scenario: the task names a worktree
- **WHEN** the task identifier in `HERMES_KANBAN_TASK` names a directory under a configured repository's worktrees directory
- **THEN** the decision line names the task, the repository and the worktree path, and the instance is started for that path

#### Scenario: the working directory is a worktree
- **WHEN** the task identifier is absent or names no worktree, and the working directory lies inside a configured repository's worktrees directory
- **THEN** the decision line names the repository and the working directory, and the instance is started for the working directory

#### Scenario: the parent process names the task
- **WHEN** neither the environment nor the working directory resolves a project, and the parent process's command line names a task with a worktree
- **THEN** the instance is started for that worktree

#### Scenario: nothing resolves
- **WHEN** no step resolves a project
- **THEN** the launcher writes the reason to stderr naming the directories searched, writes nothing to stdout, and exits 1

### Requirement: Launcher checks the executable before starting
The launcher SHALL check that Serena's executable resolves inside the container under the instance's environment, and when it does not SHALL record on stderr the setting that names the executable and exit 1 without starting anything.

#### Scenario: executable not on the container's path
- **WHEN** the executable does not resolve inside the container
- **THEN** the launcher writes that `serena_bin` must name the executable's absolute path inside the container and exits 1; no instance command runs

### Requirement: Launcher seeds the worktree's project configuration when it has none
When the resolved repository carries a project configuration and the project directory has no `.serena/project.yml`, the launcher SHALL write that configuration there before starting the instance and SHALL record it on stderr; an existing file is never changed.

#### Scenario: a fresh worktree is seeded
- **WHEN** the project directory has no `.serena/project.yml` and the repository carries a project configuration
- **THEN** the file is written with that configuration and the launcher's record says so

#### Scenario: an existing file is left alone
- **WHEN** the project directory already has `.serena/project.yml`
- **THEN** the launcher does not write it

### Requirement: Launcher runs an edit-capable instance in the container
The launcher SHALL run Serena inside the configured container over `docker exec -i` with every configured environment variable passed to the container, the stdio transport, the resolved project path, the configured context, the dashboard window not opened and the configured log level, and SHALL wait for it.

#### Scenario: instance command
- **WHEN** a project is resolved and the executable is found
- **THEN** the launcher runs `docker exec -i [--env KEY=VALUE ...] <container> <serena_bin> start-mcp-server --transport stdio --project <project> --context <context> --open-web-dashboard false --log-level <level>` and waits for it

### Requirement: The instance dies with the launcher
The launcher SHALL pump its own stdin into the child through a raw descriptor read and never hand the child its stdin descriptor, so that when the launcher exits or is killed the pipe closes and the instance sees end-of-file and exits.

#### Scenario: client closes stdin
- **WHEN** the launcher's stdin reaches end-of-file
- **THEN** the child's stdin is closed, the launcher exits 0 within one second of the child, and no Serena process for that project remains in the container

#### Scenario: launcher is killed
- **WHEN** the launcher receives SIGKILL
- **THEN** no Serena process for that project remains in the container within five seconds

#### Scenario: the instance dies first
- **WHEN** the instance exits while the launcher still waits on its own stdin
- **THEN** the launcher exits with the instance's exit code and prints no interpreter error

### Requirement: The MCP stream stays clean
Only MCP protocol bytes SHALL reach stdout; the launcher's own diagnostics go to stderr.

#### Scenario: diagnostics never reach stdout
- **WHEN** the launcher resolves a project and starts an instance
- **THEN** the decision line and any launcher error appear on stderr and stdout carries only what the instance writes

### Requirement: Launcher arguments are validated
The launcher SHALL require the container and at least one repository, SHALL accept environment variables only as `KEY=VALUE`, and SHALL exit 2 with a usage line on stderr when an argument is missing, malformed or unknown.

#### Scenario: missing container
- **WHEN** the launcher is started without `--container`
- **THEN** it prints usage to stderr and exits 2

#### Scenario: malformed environment assignment
- **WHEN** the launcher is started with `--env NOVALUE`
- **THEN** it prints usage to stderr and exits 2
