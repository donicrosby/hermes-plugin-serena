"""``publish.py``: the recreated definition, the binding, and the confirmation."""

from __future__ import annotations

import unittest

from . import support


class _Runner:
    """Records commands and answers the docker calls ``publish.run`` makes."""

    def __init__(self, definition_dict: dict, run_code: int = 0) -> None:
        self.definition = definition_dict
        self.run_code = run_code
        self.commands: list[list[str]] = []
        self.config_text = support.SAMPLE_SERENA_CONFIG
        self.writes: list[str] = []

    def __call__(self, command, stdin_text):
        self.commands.append(list(command))
        if command[:2] == ["docker", "inspect"]:
            return 0, support.inspect_json(self.definition), ""
        if command[:2] == ["docker", "exec"]:
            if "-i" in command:
                self.writes.append(stdin_text or "")
                self.config_text = stdin_text or ""
            return 0, self.config_text, ""
        if command[:3] == ["docker", "rm", "-f"]:
            return 0, self.definition["Name"].lstrip("/"), ""
        if command[:3] == ["docker", "run", "-d"]:
            return self.run_code, "newcontainer", "docker: run refused"
        return 1, "", f"unexpected command {command}"


class RunArgumentsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.publish = support.plugin().publish
        self.settings = support.settings()

    def test_definition_is_carried_and_the_range_is_added(self) -> None:
        args = self.publish.run_arguments(support.definition(), self.settings, publish_range=True)
        self.assertEqual(args[:2], ["--name", "serena-test"])
        for flag, value in [("--env", "HOME=/home/serena"), ("--network", "hermes_net"),
                            ("--volume", "/srv/data:/srv/data"), ("--workdir", "/workspace"),
                            ("--user", "1000:1000"), ("--restart", "unless-stopped")]:
            self.assertIn(flag, args)
            self.assertEqual(args[args.index(flag) + 1], value)
        self.assertIn("--publish", args)
        published = [args[i + 1] for i, item in enumerate(args) if item == "--publish"]
        self.assertIn("127.0.0.1:24282-24283:24282-24283/tcp", published)
        self.assertIn("9121:9121/tcp", published)
        image_index = args.index("example/sidecar:1")
        self.assertEqual(args[image_index + 1:], ["serena", "start-mcp-server", "--transport", "streamable-http", "--port", "9121"])

    def test_existing_bindings_survive_when_the_range_is_withdrawn(self) -> None:
        published = support.definition()
        published["HostConfig"]["PortBindings"].update({
            "24282/tcp": [{"HostIp": "127.0.0.1", "HostPort": "24282"}],
            "24283/tcp": [{"HostIp": "127.0.0.1", "HostPort": "24283"}],
        })
        args = self.publish.run_arguments(published, self.settings, publish_range=False)
        specs = [args[i + 1] for i, item in enumerate(args) if item == "--publish"]
        self.assertEqual(specs, ["9121:9121/tcp"])

    def test_range_published_needs_every_port_on_the_host_interface(self) -> None:
        self.assertFalse(self.publish.range_published(support.definition(), self.settings))
        self.assertFalse(self.publish.range_published(None, self.settings))
        one = support.definition()
        one["HostConfig"]["PortBindings"]["24282/tcp"] = [{"HostIp": "", "HostPort": "24282"}]
        self.assertFalse(self.publish.range_published(one, self.settings))
        both = support.definition()
        both["HostConfig"]["PortBindings"].update({
            "24282/tcp": [{"HostIp": "", "HostPort": "24282"}],
            "24283/tcp": [{"HostIp": "127.0.0.1", "HostPort": "24283"}],
        })
        self.assertTrue(self.publish.range_published(both, self.settings))

    def test_bindings_read_host_ip_port_and_protocol(self) -> None:
        found = self.publish.bindings(support.definition())
        self.assertEqual(found, [("", 9121, 9121, "tcp")])


class RunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.publish = support.plugin().publish
        self.settings = support.settings()

    def _recreate_commands(self, runner: _Runner) -> list[list[str]]:
        return [cmd for cmd in runner.commands if cmd[:2] == ["docker", "rm"] or cmd[:3] == ["docker", "run", "-d"]]

    def test_without_yes_prints_the_plan_and_touches_nothing(self) -> None:
        runner = _Runner(support.definition())
        out: list[str] = []
        code = self.publish.run(self.settings, True, False, out.append, lambda line: None, runner=runner,
                                answers=lambda *a: True)
        self.assertEqual(code, 0)
        self.assertEqual(self._recreate_commands(runner), [])
        self.assertTrue(any("would recreate it to publish 127.0.0.1:24282-24283:24282-24283" in line for line in out))
        self.assertTrue(any("--yes" in line for line in out))
        self.assertEqual(len(runner.writes), 1)

    def test_with_yes_recreates_with_the_binding_and_verifies_the_endpoint(self) -> None:
        runner = _Runner(support.definition())
        out: list[str] = []
        code = self.publish.run(self.settings, True, True, out.append, lambda line: None, runner=runner,
                                answers=lambda *a: True)
        self.assertEqual(code, 0)
        recreate = self._recreate_commands(runner)
        self.assertEqual(recreate[0], ["docker", "rm", "-f", "serena-test"])
        run = recreate[1]
        self.assertIn("127.0.0.1:24282-24283:24282-24283/tcp", run)
        self.assertIn("--network", run)
        self.assertTrue(any("MCP endpoint answers" in line for line in out))

    def test_already_published_recreates_nothing(self) -> None:
        published = support.definition()
        published["HostConfig"]["PortBindings"].update({
            "24282/tcp": [{"HostIp": "", "HostPort": "24282"}], "24283/tcp": [{"HostIp": "", "HostPort": "24283"}],
        })
        runner = _Runner(published)
        out: list[str] = []
        self.assertEqual(self.publish.run(self.settings, True, True, out.append, lambda line: None, runner=runner), 0)
        self.assertEqual(self._recreate_commands(runner), [])
        self.assertTrue(any("already published" in line for line in out))

    def test_off_with_nothing_published_recreates_nothing(self) -> None:
        runner = _Runner(support.definition())
        serena_config = support.plugin().serena_config
        runner.config_text, _ = serena_config.apply_keys(support.SAMPLE_SERENA_CONFIG, serena_config.ON_KEYS)
        out: list[str] = []
        self.assertEqual(self.publish.run(self.settings, False, True, out.append, lambda line: None, runner=runner), 0)
        self.assertEqual(self._recreate_commands(runner), [])
        self.assertTrue(any("nothing to withdraw" in line for line in out))
        self.assertIn("web_dashboard: false\n", runner.writes[0])

    def test_off_with_yes_removes_the_binding(self) -> None:
        published = support.definition()
        published["HostConfig"]["PortBindings"].update({
            "24282/tcp": [{"HostIp": "127.0.0.1", "HostPort": "24282"}], "24283/tcp": [{"HostIp": "127.0.0.1", "HostPort": "24283"}],
        })
        runner = _Runner(published)
        code = self.publish.run(self.settings, False, True, lambda line: None, lambda line: None, runner=runner,
                                answers=lambda *a: True)
        self.assertEqual(code, 0)
        run = self._recreate_commands(runner)[1]
        self.assertNotIn("24282", " ".join(run))
        self.assertIn("9121:9121/tcp", run)

    def test_endpoint_that_never_answers_fails_the_run(self) -> None:
        runner = _Runner(support.definition())
        clock = _Clock()
        err: list[str] = []
        code = self.publish.run(self.settings, True, True, lambda line: None, err.append, runner=runner,
                                answers=lambda *a: False, sleep=lambda seconds: None, clock=clock)
        self.assertEqual(code, 1)
        self.assertTrue(any("did not answer" in line for line in err))

    def test_run_failure_prints_the_command_for_recovery(self) -> None:
        runner = _Runner(support.definition(), run_code=125)
        err: list[str] = []
        code = self.publish.run(self.settings, True, True, lambda line: None, err.append, runner=runner,
                                answers=lambda *a: True)
        self.assertEqual(code, 1)
        self.assertTrue(any("docker run -d" in line for line in err))
        self.assertTrue(any("run refused" in line for line in err))

    def test_missing_container_fails_before_any_change(self) -> None:
        def runner(command, stdin_text):
            return 1, "", "No such object"
        err: list[str] = []
        self.assertEqual(self.publish.run(self.settings, True, True, lambda line: None, err.append, runner=runner), 1)
        self.assertTrue(any("docker inspect" in line for line in err))


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 30.0
        return self.now


if __name__ == "__main__":
    unittest.main()
