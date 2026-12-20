# serena-agent-skill Specification

## Purpose

The skill bundled with the package that teaches the host's agent when to reach for Serena and how to drive the server: activate the project first, then navigate and edit by symbol with the tools the `ide` context provides.

## Requirements

### Requirement: Skill ships with the package

The package SHALL ship one skill at `skills/serena/SKILL.md` whose frontmatter name is `serena` and whose description says it is for symbol-level code navigation and editing through the Serena MCP tools, so the host lists it as `serena:serena`.

#### Scenario: The host discovers the skill

- **WHEN** the package is enabled and the host lists its skills
- **THEN** `serena:serena` is listed with the description from the frontmatter

### Requirement: Skill teaches project activation first

The skill SHALL instruct the agent to activate the project by absolute path with `activate_project` before any symbol tool, to use the repository root or the worktree root as that path, and to activate again when the active project is not the one being worked on.

#### Scenario: Activation instruction present

- **WHEN** the skill text is read
- **THEN** it names `activate_project`, says the path is absolute and names the repository root or worktree root, and says to activate again when the active project differs

### Requirement: Skill names tools by their server names

The skill SHALL refer to the server's tools by the names the server lists, and SHALL NOT describe a sidecar container, a launcher, a dashboard or a setup flow.

#### Scenario: Every named tool exists

- **WHEN** each backticked snake_case token in the skill that is not a host tool name, a parameter of a listed tool's schema or the name of the startup context is compared with the live `tools/list` result
- **THEN** each one is in that list

#### Scenario: No instance management

- **WHEN** the skill text is searched, case-insensitively, for `sidecar`, `dashboard` and `launcher`
- **THEN** none of them appears
