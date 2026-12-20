## Purpose

Turning Serena's per-instance web dashboard on in the sidecar, exposing its port range on the docker host, and listing, locating and stopping live instances by probing those dashboards.

## ADDED Requirements

### Requirement: Dashboard configuration is set in the sidecar's Serena configuration
`dashboard on` and `setup` SHALL set, in the sidecar's global Serena configuration, the dashboard enabled and listening on every interface inside the container, and SHALL leave every other line of that file as it is; when the keys already hold those values nothing is written.

#### Scenario: keys change and nothing else does
- **WHEN** the file has `web_dashboard: false` and a loopback listen address
- **THEN** afterwards it has `web_dashboard: true` and `web_dashboard_listen_address: "0.0.0.0"`, and a line-by-line comparison shows those two lines as the only difference

#### Scenario: already set
- **WHEN** the keys already hold those values
- **THEN** the file's bytes are unchanged and the command reports the configuration as already matching

### Requirement: Dashboard off disables the dashboard
`dashboard off` SHALL set the dashboard disabled in the same file and report that running instances keep their dashboards until they restart.

#### Scenario: disabled for new instances
- **WHEN** `dashboard off` runs without `--yes`
- **THEN** the file has `web_dashboard: false` and the output says running instances keep their dashboards until they restart

### Requirement: Publishing recreates the container from its own definition
`dashboard on --yes` SHALL replace the sidecar container with one of the same definition — image, command, entrypoint, environment, mounts, network, user, working directory and restart policy — plus a binding of the configured port range on the configured host interface.

#### Scenario: recreation keeps the definition and adds the binding
- **WHEN** `dashboard on --yes` runs
- **THEN** the new container publishes `first_port` through `last_port` on the configured host interface and its definition matches the previous one in every other field

### Requirement: Publishing succeeds only when the new container serves
`dashboard on --yes` and `dashboard off --yes` SHALL exit 0 only when the recreated container is running and its MCP endpoint answers within the timeout; otherwise they SHALL exit 1 and print the container's state and the endpoint they tried.

#### Scenario: new container fails to serve
- **WHEN** the recreated container is not running or its MCP endpoint does not answer within the timeout
- **THEN** the command exits 1 and prints the container's state and the endpoint it tried

### Requirement: Publishing and withdrawing require confirmation
Without `--yes`, `dashboard on` and `dashboard off` SHALL print the binding they would add or withdraw and exit 0 without touching the container; `dashboard off --yes` SHALL recreate the container without the binding.

#### Scenario: plan without --yes
- **WHEN** `dashboard on` runs without `--yes` and the container does not publish the range
- **THEN** the output shows the host, the range and the container it would recreate, the container is untouched, and the exit code is 0

#### Scenario: already published
- **WHEN** `dashboard on` runs without `--yes` and the container already publishes the range
- **THEN** the output says the range is already published and the container is untouched

#### Scenario: withdrawing the binding
- **WHEN** `dashboard off --yes` runs on a container that publishes the range
- **THEN** the recreated container publishes no port of the range and its definition matches the previous one in every other field

### Requirement: Status lists live instances by probing the dashboards
`status` SHALL query the configuration overview on every port of the configured range on the sidecar over the container network, with a short timeout per port, and SHALL list one row per live instance: project name, project path, port, dashboard URL, context and tool count, ordered by project name then port; ports that do not answer are skipped without an error.

#### Scenario: two live instances
- **WHEN** instances for two projects answer on two ports of the range
- **THEN** the output has two rows, each with that instance's project name and path, its port, the URL `http://<dashboard host>:<port>/dashboard/`, its context name and its number of tools

#### Scenario: nothing answers
- **WHEN** no port in the range answers
- **THEN** the output says no live instance was found and states the two facts it checked: whether the dashboard is enabled in the sidecar's Serena configuration, and whether the port range is published on the docker host

### Requirement: Dashboard prints URLs
`dashboard [PROJECT]` SHALL print the dashboard URL of the instance whose project name matches PROJECT, or of every live instance when PROJECT is absent; when PROJECT matches nothing it SHALL exit 1 listing the live project names, and when it matches more than one instance it SHALL exit 1 listing them with their ports unless `--port` names one.

#### Scenario: one project named
- **WHEN** PROJECT names a live instance's project
- **THEN** the output is that instance's dashboard URL and nothing else

#### Scenario: ambiguous project name
- **WHEN** PROJECT matches two live instances
- **THEN** the output lists both with their ports and the `--port` option, and the exit code is 1

### Requirement: Stop shuts an instance down through its dashboard
`stop PROJECT [--port PORT]` SHALL send the dashboard's shutdown request to the instance selected as `dashboard` selects it, and SHALL exit 0 only when that port stops answering within the timeout; otherwise it SHALL exit 1 saying so.

#### Scenario: stale instance stopped
- **WHEN** `stop` names a live instance
- **THEN** the shutdown request is sent to its port, the port no longer answers within the timeout, and the exit code is 0

#### Scenario: instance keeps answering
- **WHEN** the port still answers after the shutdown request
- **THEN** the exit code is 1 and the output says the instance is still running
