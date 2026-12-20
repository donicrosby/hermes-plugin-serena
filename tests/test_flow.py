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

    def _configured(self, **overrides) -> "config.Settings":
        """Write the example's settings (optionally overridden) and load them."""
        mapping = self.flow.example_mapping(self.plugin_dir)
        mapping["profiles"]["workers"] = ["coder", "planner"]
        for key, value in overrides.items():
            if value is None:
                mapping.pop(key, None)
            else:
                mapping[key] = value
        self.flow.write(mapping, self.plugin_dir / "config.yaml")
        return self.plugin.config.load(self.plugin_dir, home=self.home)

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

    def test_bring_up_pulls_first_and_writes_the_executable_path_back(self) -> None:
        mapping = self.flow.run(self.seed, self.flow.ScriptedAsk([]), self.home, self.plugin_dir, lambda line: None,
                                runner=FakeDocker())
        mapping["network"] = "hermes_net"
        self.flow.write(mapping, self.plugin_dir / "config.yaml")
        settings = self.plugin.config.load(self.plugin_dir, home=self.home)
        docker = FakeDocker(exec_resolves=False, serena_path="/ws/.venv/bin/serena")
        out: list[str] = []
        err: list[str] = []
        ask = self.flow.ScriptedAsk(["y"])  # pull and create it now
        code, wired = self.flow.bring_up(settings, self.plugin_dir, ask, self.home, out.append, err.append,
                                         runner=docker, host_root=self._home.base, answers=lambda *a: True,
                                         sleep=lambda seconds: None, clock=_Clock())
        self.assertEqual((code, wired is not None), (0, True), err)
        self.assertEqual(len(docker.of("docker", "run", "-d")), 1)  # before anything is wired
        self.assertEqual(self.flow.current_mapping(self.plugin_dir)["serena_bin"], "/ws/.venv/bin/serena")
        self.assertEqual(wired.serena_bin, "/ws/.venv/bin/serena")
        self.assertTrue(any("Set serena_bin" in line for line in out))

    def test_bring_up_leaves_a_sidecar_on_the_configured_image_alone(self) -> None:
        existing = support.definition()
        existing["Config"]["Image"] = "ghcr.io/oraios/serena:latest"
        docker = FakeDocker(existing=existing)
        settings = self._configured()
        code, wired = self.flow.bring_up(settings, self.plugin_dir, self.flow.ScriptedAsk([]), self.home,
                                         lambda line: None, lambda line: None, runner=docker)
        self.assertEqual((code, wired is settings), (0, True))
        self.assertEqual(docker.of("docker", "pull"), [])
        self.assertEqual(docker.of("docker", "run", "-d"), [])

    def test_bring_up_wires_to_the_container_that_exists_when_recreation_is_declined(self) -> None:
        docker = FakeDocker(existing=support.definition())  # runs another image
        settings = self._configured()
        out: list[str] = []
        code, wired = self.flow.bring_up(settings, self.plugin_dir, self.flow.ScriptedAsk(["n"]), self.home,
                                         out.append, lambda line: None, runner=docker)
        self.assertEqual((code, wired is settings), (0, True))
        self.assertTrue(any("keeping the container that exists" in line for line in out))
        self.assertEqual(docker.of("docker", "rm"), [])

    def test_bring_up_refuses_without_an_image_or_a_container(self) -> None:
        settings = self._configured(image=None, network=None, serena_home=None)
        err: list[str] = []
        code, wired = self.flow.bring_up(settings, self.plugin_dir, self.flow.ScriptedAsk([]), self.home,
                                         lambda line: None, err.append, runner=FakeDocker())
        self.assertEqual((code, wired), (1, None))
        self.assertTrue(any("set `image`" in line for line in err))

    def test_bring_up_stops_when_the_offer_is_declined(self) -> None:
        settings = self._configured()
        err: list[str] = []
        docker = FakeDocker()
        code, wired = self.flow.bring_up(settings, self.plugin_dir, self.flow.ScriptedAsk(["n"]), self.home,
                                         lambda line: None, err.append, runner=docker)
        self.assertEqual((code, wired), (1, None))
        self.assertEqual(docker.of("docker", "run", "-d"), [])

    def test_bring_up_recreates_a_sidecar_that_is_not_running(self) -> None:
        broken = support.definition()
        broken["Config"]["Image"] = "ghcr.io/oraios/serena:latest"
        broken["State"] = {"Running": False, "Status": "restarting"}
        docker = FakeDocker(existing=broken)
        settings = self._configured()
        out: list[str] = []
        err: list[str] = []
        code, wired = self.flow.bring_up(settings, self.plugin_dir, self.flow.ScriptedAsk(["n"]), self.home,
                                         out.append, err.append, runner=docker)
        self.assertEqual((code, wired), (1, None))
        docker = FakeDocker(existing=broken)
        code, wired = self.flow.bring_up(settings, self.plugin_dir, self.flow.ScriptedAsk(["y"]), self.home,
                                         out.append, err.append, runner=docker, host_root=self._home.base,
                                         answers=lambda *a: True, sleep=lambda s: None, clock=_Clock())
        self.assertEqual((code, wired is not None), (0, True), err)
        self.assertEqual(len(docker.of("docker", "rm", "-f")), 1)

    def test_offer_publish_recreates_only_with_consent(self) -> None:
        settings = self._configured()
        docker = FakeDocker(existing=support.definition())
        self.assertEqual(self.flow.offer_publish(settings, self.flow.ScriptedAsk(["n"]), lambda line: None,
                                                 lambda line: None, runner=docker), 0)
        self.assertEqual(docker.of("docker", "rm"), [])
        docker = FakeDocker(existing=support.definition())
        self.assertEqual(self.flow.offer_publish(settings, self.flow.ScriptedAsk(["y"]), lambda line: None,
                                                 lambda line: None, runner=docker, answers=lambda *a: True,
                                                 sleep=lambda s: None, clock=_Clock()), 0)
        run = docker.of("docker", "run", "-d")[0]
        self.assertIn("127.0.0.1:24282-24331:24282-24331/tcp", run)  # the example's range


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

    def test_setup_first_run_configures_brings_the_sidecar_up_then_wires(self) -> None:
        out: list[str] = []
        err: list[str] = []
        # Sixteen questions take their defaults; pulling and creating the sidecar is accepted (the default),
        # publishing the ports afterwards is declined.
        ask = self.flow.ScriptedAsk([""] * 16 + ["", "n"])
        self.docker.container_exists = False
        with mock.patch.dict(os.environ, {"HERMES_HOME": str(self.home)}), \
                mock.patch.object(self.plugin.setup, "_write_entry", lambda home, entry: (True, "")), \
                mock.patch.object(self.plugin.setup, "_enable_plugin", lambda home, name: (True, "")):
            code = self.cli.handle(self._args(["setup"]), out.append, err.append, plugin_dir=self.plugin_dir, ask=ask,
                                   runner=self.docker, host_root=self._home.base, answers=lambda *a: True,
                                   sleep=lambda seconds: None, clock=_Clock())
        self.assertEqual(code, 0, err)
        self.assertTrue((self.plugin_dir / "config.yaml").is_file())
        self.assertTrue(any("starting from" in line for line in out))
        self.assertTrue(any("creating from" in line for line in out))
        self.assertTrue(any("wrote mcp entry" in line for line in out))
        self.assertTrue(any("Serena configuration" in line for line in out))
        self.assertLess(next(i for i, line in enumerate(out) if "creating from" in line),
                        next(i for i, line in enumerate(out) if "wrote mcp entry" in line))

    def test_setup_wires_nothing_when_the_sidecar_offer_is_declined(self) -> None:
        self.docker.container_exists = False
        mapping = self.flow.example_mapping(self.plugin_dir)
        mapping["profiles"]["workers"] = ["coder", "planner"]
        self.flow.write(mapping, self.plugin_dir / "config.yaml")
        out: list[str] = []
        err: list[str] = []
        with mock.patch.dict(os.environ, {"HERMES_HOME": str(self.home)}), \
                mock.patch.object(self.plugin.setup, "_write_entry", lambda home, entry: (True, "")):
            code = self.cli.handle(self._args(["setup"]), out.append, err.append, plugin_dir=self.plugin_dir,
                                   ask=self.flow.ScriptedAsk(["n"]), runner=self.docker)
        self.assertEqual(code, 1)
        self.assertFalse(any("wrote mcp entry" in line for line in out))
        self.assertTrue(any("hermes serena up" in line for line in err))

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
