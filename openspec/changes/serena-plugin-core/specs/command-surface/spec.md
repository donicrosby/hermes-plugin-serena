## Purpose

The `/serena` slash command and the `hermes serena` CLI group: one implementation behind both
surfaces, registered by the plugin.

## ADDED Requirements

### Requirement: The plugin registers both surfaces
The plugin SHALL register `/serena` as a slash command and `serena` as a CLI command group with the subcommands `setup`, `status`, `dashboard` and `stop`, each with a usage line; an unknown subcommand SHALL print the usage and exit 2.

#### Scenario: registered on load
- **WHEN** the plugin loads in a session with the plugin enabled
- **THEN** `/serena status` is accepted as a command and `hermes serena --help` lists the four subcommands

#### Scenario: unknown subcommand
- **WHEN** `/serena frobnicate` or `hermes serena frobnicate` runs
- **THEN** the usage line is printed and the exit code is 2

### Requirement: Slash command runs the CLI handler and returns its text
The slash command SHALL run the same handler as the CLI with the raw arguments split, in the session's working directory, and SHALL return the handler's output as its reply, mapping a nonzero exit code to the output prefixed by its error line.

#### Scenario: status through the slash command
- **WHEN** `/serena status` runs in a session
- **THEN** the reply is the text the CLI prints for `status`
