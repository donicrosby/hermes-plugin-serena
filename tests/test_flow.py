"""``flow.py`` and the first-run handling in ``cli.py``: questions, defaults, the written file."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import support
from .test_bootstrap import FakeDocker
from .test_setup import _FakeDocker as SetupFakeDocker


class _Home:
    """A temporary Hermes home with a default profile and two worker profiles."""

    def __init__(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        (self.home / "config.yaml").write_text("mcp_servers: {}\nplugins:\n  enabled: []\n")
        for name in ("coder", "planner"):
            (self.home / "profiles" / name).mkdir(parents=True)
            (self.home / "profiles" / name / "config.yaml").write_text("mcp_servers: {}\nplugins:\n  enabled: []\n")

    def cleanup(self) -> None:
        self.tmp.cleanup()


def _plugin_dir(base: Path) -> Path:
    """A plugin directory holding only the example, as a fresh install does."""
    plugin_dir = base / "plugin"
    plugin_dir.mkdir()
    (plugin_dir / "config.example.yaml").write_text((support.ROOT / "config.example.yaml").read_text(encoding="utf-8"), encoding="utf-8")
    return plugin_dir


class FlowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = support.plugin()
        self.flow = self.plugin.flow
        self._home = _Home()
        self.home = self._home.home
        self.plugin_dir = _plugin_dir(self._home.base)
        self.seed = self.flow.example_mapping(self.plugin_dir)

    def tearDown(self) -> None:
        self._home.cleanup()

    def test_detected_profiles_list_the_home(self) -> None:
        self.assertEqual(self.flow.detected_profiles(self.home), ["default", "coder", "planner"])

    def test_gateway_network_is_the_first_user_defined_one(self) -> None:
        def runner(command, stdin_text):
            return 0, "bridge hermes_net_a other_net ", ""
        self.assertEqual(self.flow.gateway_network(runner, hostname="abc"), "hermes_net_a")
        self.assertIsNone(self.flow.gateway_network(lambda c, s: (1, "", ""), hostname="abc"))
        self.assertIsNone(self.flow.gateway_network(lambda c, s: (0, "bridge host none ", ""), hostname="abc"))

    def test_empty_answers_keep_every_default_and_the_file_loads_back(self) -> None:
        ask = self.flow.ScriptedAsk([])
        out: list[str] = []
        mapping = self.flow.run(self.seed, ask, self.home, self.plugin_dir, out.append, runner=FakeDocker())
        self.assertIsNotNone(mapping)
        settings = self.plugin.config.load(self.plugin_dir, home=self.home)
        self.assertEqual(settings.container, "serena")
        self.assertEqual(settings.image, "ghcr.io/oraios/serena:latest")
        self.assertEqual(settings.network, "hermes_net")  # the example's: the fake socket answer is empty here
        self.assertEqual(settings.serena_home, "/srv/serena")
        self.assertEqual(settings.workers, ("coder", "planner"))  # the profiles found under the home
        self.assertEqual(settings.repos[0].path, "/srv/example")
        self.assertEqual(settings.context, "ide")  # not asked: the example's value
        self.assertTrue((self.plugin_dir / "config.yaml").is_file())
        self.assertTrue(any("Wrote" in line for line in out))

    def test_image_mode_questions_and_the_suggested_network(self) -> None:
        ask = self.flow.ScriptedAsk([
            "image", "sidecar-x", "ghcr.io/oraios/serena-maximal:latest", "", "/data/serena-cfg",
            "/srv/alpha", "", "", "n",
            "http://sidecar-x:9121/mcp", "/srv/alpha",
            "default", "coder, planner",
            "0.0.0.0", "24290", "24299",
        ])
        mapping = self.flow.run(self.seed, ask, self.home, self.plugin_dir, lambda line: None,
                                runner=FakeDocker(env=[]))
        settings = self.plugin.config.load(self.plugin_dir, home=self.home)
        self.assertEqual(settings.container, "sidecar-x")
        self.assertEqual(settings.image, "ghcr.io/oraios/serena-maximal:latest")
        self.assertEqual(settings.serena_home, "/data/serena-cfg")
        self.assertEqual(settings.repos[0].name, "alpha")
        self.assertEqual(settings.dashboard_host, "0.0.0.0")
        self.assertEqual(settings.ports, range(24290, 24300))
        self.assertEqual(settings.shared_port, 9121)
        self.assertEqual(ask.defaults[3], "hermes_net")  # the network question's default

    def test_existing_container_mode_leaves_the_image_keys_unset(self) -> None:
        ask = self.flow.ScriptedAsk(["existing", "serena-old", "/srv/alpha", "", "", "n", "", "", "", "", "", "", "", ""])
        self.flow.run(self.seed, ask, self.home, self.plugin_dir, lambda line: None, runner=FakeDocker())
        mapping = self.flow.current_mapping(self.plugin_dir)
        self.assertNotIn("image", mapping)
        self.assertNotIn("network", mapping)
        self.assertNotIn("serena_home", mapping)
        self.assertEqual(mapping["container"], "serena-old")

    def test_the_chat_asker_stops_when_nothing_can_answer(self) -> None:
        class Ctx:
            ask_choice = None
        ask = self.flow.ChatAsk(Ctx())
        out: list[str] = []
        self.assertIsNone(self.flow.run(self.seed, ask, self.home, self.plugin_dir, out.append, runner=FakeDocker()))
        self.assertFalse((self.plugin_dir / "config.yaml").exists())
        self.assertTrue(any("Nothing was written" in line for line in out))

    def test_the_chat_asker_maps_questions_to_choice_cards(self) -> None:
        seen: list[tuple[str, list]] = []

        class Ctx:
            def ask_choice(self, question, choices):
                seen.append((question, choices))
                return choices[0]["value"] if question != "Repository 2: checkout path as the container sees it" else None
        ask = self.flow.ChatAsk(Ctx())
        self.flow.run(self.seed, ask, self.home, self.plugin_dir, lambda line: None, runner=FakeDocker())
        first_question, first_choices = seen[0]
        self.assertIn("How should Serena run?", first_question)
        self.assertEqual(first_choices[0]["value"], "image")
        self.assertTrue(any("keep" in str(choices[0]["label"]) for _, choices in seen))

    def test_follow_through_writes_the_executable_path_back_and_wires_again(self) -> None:
        mapping = self.flow.run(self.seed, self.flow.ScriptedAsk([]), self.home, self.plugin_dir, lambda line: None,
                                runner=FakeDocker())
        mapping["network"] = "hermes_net"
        self.flow.write(mapping, self.plugin_dir / "config.yaml")
        settings = self.plugin.config.load(self.plugin_dir, home=self.home)
        docker = FakeDocker(exec_resolves=False, serena_path="/ws/.venv/bin/serena")
        real_call = docker.__call__

        def runner(command, stdin_text):
            # The wiring step reads the sidecar's configuration through docker exec; the executable
            # preflight (a "command -v" argument) goes to the bootstrap fake.
            if command[:2] == ["docker", "exec"] and not any("command -v" in part for part in command):
                if "-i" in command:
                    return 0, "", ""
                return 0, support.SAMPLE_SERENA_CONFIG, ""
            return real_call(command, stdin_text)
        out: list[str] = []
        err: list[str] = []
        clock = _Clock()
        with mock.patch.object(self.plugin.setup, "_write_entry", lambda home, entry: (True, "")), \
                mock.patch.object(self.plugin.setup, "_enable_plugin", lambda home, name: (True, "")):
            code = self.flow.follow_through(settings, self.plugin_dir, self.flow.ScriptedAsk(["y"]), self.home,
                                            out.append, err.append, runner=runner, host_root=self._home.base,
                                            answers=lambda *a: True, sleep=lambda seconds: None, clock=clock)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.flow.current_mapping(self.plugin_dir)["serena_bin"], "/ws/.venv/bin/serena")
        self.assertTrue(any("wiring the profiles again" in line for line in out))


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 30.0
        return self.now


class FirstRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = support.plugin()
        self.cli = self.plugin.cli
        self.flow = self.plugin.flow
        self._home = _Home()
        self.home = self._home.home
        self.plugin_dir = _plugin_dir(self._home.base)
        self.docker = SetupFakeDocker(support.SAMPLE_SERENA_CONFIG)

    def tearDown(self) -> None:
        self._home.cleanup()

    def _args(self, argv: list[str]):
        parser = self.cli._Parser(prog="hermes serena")
        self.cli.setup_parser(parser)
        return parser.parse_args(argv)

    def test_setup_without_a_file_and_a_terminal_asker_but_no_terminal_explains_how_to_proceed(self) -> None:
        out: list[str] = []
        err: list[str] = []
        code = self.cli.handle(self._args(["setup"]), out.append, err.append, plugin_dir=self.plugin_dir,
                               ask=self.flow.TerminalAsk(read=lambda prompt: ""), runner=self.docker)
        self.assertEqual(code, 1)
        self.assertFalse((self.plugin_dir / "config.yaml").exists())
        self.assertTrue(any("config.example.yaml" in line and "no terminal" in line for line in err))

    def test_setup_dry_run_without_a_file_writes_nothing(self) -> None:
        out: list[str] = []
        err: list[str] = []
        code = self.cli.handle(self._args(["setup", "--dry-run"]), out.append, err.append, plugin_dir=self.plugin_dir,
                               ask=self.flow.ScriptedAsk([]), runner=self.docker)
        self.assertEqual(code, 1)
        self.assertFalse((self.plugin_dir / "config.yaml").exists())
        self.assertTrue(any("--dry-run" in line for line in err))

    def test_setup_first_run_configures_then_wires(self) -> None:
        out: list[str] = []
        err: list[str] = []
        # Sixteen questions take their defaults; publishing at creation and bringing the sidecar up are declined.
        ask = self.flow.ScriptedAsk([""] * 16 + ["n", "n"])
        with mock.patch.dict(os.environ, {"HERMES_HOME": str(self.home)}), \
                mock.patch.object(self.plugin.setup, "_write_entry", lambda home, entry: (True, "")), \
                mock.patch.object(self.plugin.setup, "_enable_plugin", lambda home, name: (True, "")):
            code = self.cli.handle(self._args(["setup"]), out.append, err.append, plugin_dir=self.plugin_dir, ask=ask,
                                   runner=self.docker, host_root=self._home.base, answers=lambda *a: True,
                                   sleep=lambda seconds: None, clock=_Clock())
        self.assertEqual(code, 0, err)
        self.assertTrue((self.plugin_dir / "config.yaml").is_file())
        self.assertTrue(any("starting from" in line for line in out))
        self.assertTrue(any("wrote mcp entry" in line for line in out))
        self.assertTrue(any("dashboard configuration" in line for line in out))

    def test_config_reruns_the_flow_prefilled(self) -> None:
        mapping = self.flow.example_mapping(self.plugin_dir)
        mapping["container"] = "keep-me"
        self.flow.write(mapping, self.plugin_dir / "config.yaml")
        ask = self.flow.ScriptedAsk([])
        out: list[str] = []
        self.flow.run(self.flow.current_mapping(self.plugin_dir), ask, self.home, self.plugin_dir, out.append,
                      runner=FakeDocker())
        self.assertEqual(ask.defaults[1], "keep-me")
        self.assertEqual(self.flow.current_mapping(self.plugin_dir)["container"], "keep-me")

    def test_config_without_a_file_is_refused(self) -> None:
        err: list[str] = []
        self.assertEqual(self.cli.handle(self._args(["config"]), lambda line: None, err.append,
                                         plugin_dir=self.plugin_dir, ask=self.flow.ScriptedAsk([]), runner=self.docker), 1)


if __name__ == "__main__":
    unittest.main()
