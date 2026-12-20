"""``bootstrap.py``: the derived definition, the home preparation, ``up`` and ``down``."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from . import support

IMAGE = "ghcr.io/example/serena:latest"
TEMPLATE = support.SAMPLE_SERENA_CONFIG.replace("web_dashboard_listen_address: 127.0.0.1   # loopback",
                                                 "web_dashboard_listen_address: 0.0.0.0")


class FakeDocker:
    """Answers every docker command ``up`` and ``down`` issue, and records them."""

    def __init__(self, *, existing: dict | None = None, image_present: bool = True, pull_ok: bool = True,
                 template: str | None = TEMPLATE, serena_path: str | None = "/ws/.venv/bin/serena",
                 exec_resolves: bool = True, env: list[str] | None = None) -> None:
        self.existing = existing
        self.image_present = image_present
        self.pull_ok = pull_ok
        self.template = template
        self.serena_path = serena_path
        self.exec_resolves = exec_resolves
        self.env = ["SERENA_HOME=/ws/config", "HOME=/root", "PATH=/usr/bin"] if env is None else env
        self.commands: list[list[str]] = []
        self.created = False

    def __call__(self, command, stdin_text):
        command = list(command)
        self.commands.append(command)
        if command[:2] == ["docker", "inspect"]:
            if self.created and self.existing is None:
                return 0, support.inspect_json(support.definition()), ""
            return (0, support.inspect_json(self.existing), "") if self.existing else (1, "", "No such object")
        if command[:3] == ["docker", "image", "inspect"]:
            if not self.image_present:
                return 1, "", "No such image"
            return (0, json.dumps(self.env), "") if "--format" in command else (0, "{}", "")
        if command[:2] == ["docker", "pull"]:
            if self.pull_ok:
                self.image_present = True
            return (0, "", "") if self.pull_ok else (1, "", "denied: requested access to the resource is denied")
        if command[:2] == ["docker", "run"] and "--rm" in command and "cat" in command:
            return (0, self.template, "") if self.template is not None else (1, "", "no such file")
        if command[:2] == ["docker", "run"] and "--rm" in command and "bash" in command:
            return (0, f"{self.serena_path}\n", "") if self.serena_path else (1, "", "")
        if command[:2] == ["docker", "run"] and "--rm" in command and "sh" in command:
            return (0, "", "") if self.exec_resolves else (1, "", "")
        if command[:2] == ["docker", "logs"]:
            return 0, "serena: not found\n", ""
        if command[:2] == ["docker", "exec"]:
            return (0, "", "") if self.exec_resolves else (1, "", "not found")
        if command[:3] == ["docker", "run", "-d"]:
            self.created = True
            self.existing = support.definition()  # the new container runs
            return 0, "newcontainer", ""
        if command[:3] == ["docker", "rm", "-f"]:
            self.created = False
            return 0, "name", ""
        return 1, "", f"unexpected command {command}"

    def of(self, *prefix: str) -> list[list[str]]:
        return [cmd for cmd in self.commands if cmd[:len(prefix)] == list(prefix)]


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 30.0
        return self.now


class BootstrapTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = support.plugin()
        self.bootstrap = self.plugin.bootstrap
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.settings = support.settings(
            image=IMAGE, network="hermes_net", serena_home="/srv/serena", serena_bin="serena",
            repos=(self.plugin.config.Repo(name="example", path="/srv/example", worktrees="wt"),),
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _up(self, docker: FakeDocker, assume_yes: bool = False, answers=lambda *a: True, publish_range: bool = False,
            plugin_dir: Path | None = None, **overrides) -> tuple[int, list[str], list[str]]:
        out: list[str] = []
        err: list[str] = []
        settings = support.settings(**{**self.settings.__dict__, **overrides}) if overrides else self.settings
        code = self.bootstrap.up(settings, assume_yes, out.append, err.append, runner=docker, answers=answers,
                                 sleep=lambda seconds: None, clock=_Clock(), host_root=self.root, publish_range=publish_range,
                                 plugin_dir=plugin_dir)
        return code, out, err

    def test_shared_command_is_the_http_server_on_the_shared_port(self) -> None:
        self.assertEqual(self.bootstrap.shared_command(self.settings), [
            "serena", "start-mcp-server", "--transport", "streamable-http", "--host", "0.0.0.0", "--port", "9121",
            "--project", "/srv/example", "--context", "ide", "--open-web-dashboard", "false", "--log-level", "ERROR",
        ])

    def test_run_arguments_derive_the_definition(self) -> None:
        settings = support.settings(**{**self.settings.__dict__, "container_env": (("HOME", "/h"),)})
        args = self.bootstrap.run_arguments(settings, "/ws/config")
        self.assertEqual(args[:4], ["--name", "serena-test", "--restart", "unless-stopped"])
        self.assertEqual(args[args.index("--network") + 1], "hermes_net")
        volumes = [args[i + 1] for i, item in enumerate(args) if item == "--volume"]
        self.assertEqual(volumes, ["/srv/serena:/ws/config", "/srv/example:/srv/example"])
        envs = [args[i + 1] for i, item in enumerate(args) if item == "--env"]
        self.assertEqual(envs, ["HOME=/h", "SERENA_DOCKER=1"])
        image_index = args.index(IMAGE)
        self.assertEqual(args[image_index + 1:], self.bootstrap.shared_command(settings))
        self.assertEqual(image_index, len(args) - 1 - len(self.bootstrap.shared_command(settings)))

    def test_the_shared_project_defaults_to_the_first_repository(self) -> None:
        self.assertEqual(self.settings.shared_project_path, "/srv/example")
        explicit = support.settings(**{**self.settings.__dict__, "shared_project": "/srv/other"})
        self.assertEqual(explicit.shared_project_path, "/srv/other")
        self.assertEqual(self.bootstrap.mounted_paths(explicit), ["/srv/example", "/srv/other"])

    def test_image_home_follows_serena_home_else_root(self) -> None:
        self.assertEqual(self.bootstrap.image_serena_home(FakeDocker(), IMAGE), "/ws/config")
        self.assertEqual(self.bootstrap.image_serena_home(FakeDocker(env=["HOME=/root", "PATH=/x"]), IMAGE), "/root/.serena")
        self.assertEqual(self.bootstrap.image_serena_home(FakeDocker(env=[]), IMAGE), "/root/.serena")

    def test_prepare_home_seeds_from_the_template_then_sets_the_dashboard_keys(self) -> None:
        docker = FakeDocker()
        out: list[str] = []
        err: list[str] = []
        home = self.bootstrap.prepare_home(docker, self.settings, "/ws/config", out.append, err.append, host_root=self.root)
        self.assertEqual(home, self.root / "srv" / "serena")
        config_file = home / "serena_config.yml"
        text = config_file.read_text()
        self.assertIn("web_dashboard: true\n", text)
        self.assertIn("web_dashboard_listen_address: 0.0.0.0\n", text)
        self.assertIn("web_dashboard_trusted_hosts:\n", text)
        self.assertEqual(len(docker.of("docker", "run", "--rm")), 1)
        self.assertTrue(any("from the image's template" in line for line in out))
        out.clear()
        self.bootstrap.prepare_home(docker, self.settings, "/ws/config", out.append, err.append, host_root=self.root)
        self.assertEqual(len(docker.of("docker", "run", "--rm")), 1)
        self.assertEqual(out, [])

    def test_prepare_home_reports_an_unreadable_template(self) -> None:
        out: list[str] = []
        err: list[str] = []
        home = self.bootstrap.prepare_home(FakeDocker(template=None), self.settings, "/ws/config", out.append, err.append,
                                           host_root=self.root)
        self.assertIsNone(home)
        self.assertTrue(any("serena_config.yml" in line for line in err))

    def test_read_only_override_is_seeded_once(self) -> None:
        out: list[str] = []
        self.assertTrue(self.bootstrap.seed_read_only("/srv/example", out.append, host_root=self.root))
        target = self.root / "srv" / "example" / ".serena" / "project.local.yml"
        self.assertEqual(target.read_text(), "read_only: true\n")
        self.assertFalse(self.bootstrap.seed_read_only("/srv/example", out.append, host_root=self.root))
        self.assertFalse(self.bootstrap.seed_read_only(None, out.append, host_root=self.root))

    def test_first_run_pulls_prepares_and_creates(self) -> None:
        docker = FakeDocker(image_present=False)
        code, out, err = self._up(docker)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(docker.of("docker", "pull")), 1)
        runs = docker.of("docker", "run", "-d")
        self.assertEqual(len(runs), 1)
        self.assertIn("/srv/serena:/ws/config", runs[0])
        self.assertTrue(any("pulled" in line for line in out))
        self.assertTrue(any("answers at http://serena-test:9121/mcp" in line for line in out))
        self.assertTrue((self.root / "srv" / "example" / ".serena" / "project.local.yml").is_file())

    def test_present_image_is_not_pulled(self) -> None:
        docker = FakeDocker()
        code, _, err = self._up(docker)
        self.assertEqual(code, 0, err)
        self.assertEqual(docker.of("docker", "pull"), [])
        self.assertNotIn("127.0.0.1:24282-24283:24282-24283/tcp", docker.of("docker", "run", "-d")[0])

    def test_publish_at_creation_adds_the_range_binding(self) -> None:
        docker = FakeDocker()
        code, _, err = self._up(docker, publish_range=True)
        self.assertEqual(code, 0, err)
        run = docker.of("docker", "run", "-d")[0]
        self.assertIn("127.0.0.1:24282-24283:24282-24283/tcp", run)
        self.assertLess(run.index("--publish"), run.index(IMAGE))

    def test_a_container_on_the_configured_image_is_left_alone(self) -> None:
        docker = FakeDocker(existing=support.definition())
        existing = support.definition()
        existing["Config"]["Image"] = IMAGE
        docker.existing = existing
        code, out, _ = self._up(docker)
        self.assertEqual(code, 0)
        self.assertEqual(docker.of("docker", "run", "-d"), [])
        self.assertEqual(docker.of("docker", "rm"), [])
        self.assertTrue(any("already runs" in line for line in out))

    def test_a_container_on_another_image_needs_yes(self) -> None:
        docker = FakeDocker(existing=support.definition())
        code, out, _ = self._up(docker, assume_yes=False)
        self.assertEqual(code, 0)
        self.assertEqual(docker.of("docker", "rm"), [])
        self.assertTrue(any("--yes" in line for line in out))
        docker = FakeDocker(existing=support.definition())
        code, _, err = self._up(docker, assume_yes=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(len(docker.of("docker", "rm", "-f")), 1)
        self.assertEqual(len(docker.of("docker", "run", "-d")), 1)

    def test_pull_failure_is_reported_with_its_tail(self) -> None:
        docker = FakeDocker(image_present=False, pull_ok=False)
        code, _, err = self._up(docker)
        self.assertEqual(code, 1)
        self.assertTrue(any("denied" in line for line in err))
        self.assertEqual(docker.of("docker", "run", "-d"), [])

    def test_endpoint_that_never_answers_fails_the_run_with_the_log_tail(self) -> None:
        code, _, err = self._up(FakeDocker(), answers=lambda *a: False)
        self.assertEqual(code, 1)
        self.assertTrue(any("did not answer" in line for line in err))
        self.assertTrue(any("log: serena: not found" in line for line in err))

    def test_image_and_home_are_required(self) -> None:
        code, _, err = self._up(FakeDocker(), image=None)
        self.assertEqual(code, 1)
        self.assertTrue(any("image is not set" in line for line in err))
        code, _, err = self._up(FakeDocker(), serena_home=None)
        self.assertEqual(code, 1)
        self.assertTrue(any("serena_home is not set" in line for line in err))

    def test_an_executable_the_image_lacks_is_located_before_the_sidecar_is_built(self) -> None:
        self.flow_write(self.plugin_dir_config())
        docker = FakeDocker(exec_resolves=False)
        out: list[str] = []
        err: list[str] = []
        settings = support.settings(**{**self.settings.__dict__, "serena_bin": "/old-image/bin/serena"})
        code = self.bootstrap.up(settings, False, out.append, err.append, runner=docker, answers=lambda *a: True,
                                 sleep=lambda s: None, clock=_Clock(), host_root=self.root, plugin_dir=self.root)
        self.assertEqual(code, 0, err)
        run = docker.of("docker", "run", "-d")[0]
        self.assertIn("/ws/.venv/bin/serena", run)
        self.assertNotIn("/old-image/bin/serena", run)
        self.assertTrue(any("using /ws/.venv/bin/serena" in line for line in out))
        import yaml
        self.assertEqual(yaml.safe_load((self.root / "config.yaml").read_text())["serena_bin"], "/ws/.venv/bin/serena")
        code, out, _ = self._up(FakeDocker(exec_resolves=True), plugin_dir=self.root)
        self.assertFalse(any("using" in line for line in out))

    def plugin_dir_config(self) -> str:
        return "container: serena-test\nserena_bin: /old-image/bin/serena\n"

    def flow_write(self, text: str) -> None:
        (self.root / "config.yaml").write_text(text)

    def test_a_sidecar_on_the_configured_image_that_is_not_running_is_recreated_only_with_yes(self) -> None:
        broken = support.definition()
        broken["Config"]["Image"] = IMAGE
        broken["State"] = {"Running": False, "Status": "restarting"}
        docker = FakeDocker(existing=broken)
        out: list[str] = []
        err: list[str] = []
        self.assertEqual(self.bootstrap.up(self.settings, False, out.append, err.append, runner=docker), 1)
        self.assertEqual(docker.of("docker", "rm"), [])
        self.assertTrue(any("restarting" in line and "--yes" in line for line in out))
        docker = FakeDocker(existing=broken)
        out = []
        self.assertEqual(self.bootstrap.up(self.settings, True, out.append, err.append, runner=docker, answers=lambda *a: True,
                                           sleep=lambda s: None, clock=_Clock(), host_root=self.root), 0, err)
        self.assertEqual(len(docker.of("docker", "rm", "-f")), 1)
        self.assertEqual(len(docker.of("docker", "run", "-d")), 1)

    def test_down_plans_then_removes(self) -> None:
        docker = FakeDocker(existing=support.definition())
        out: list[str] = []
        err: list[str] = []
        self.assertEqual(self.bootstrap.down(self.settings, False, out.append, err.append, runner=docker), 0)
        self.assertEqual(docker.of("docker", "rm"), [])
        self.assertTrue(any("would remove" in line for line in out))
        self.assertEqual(self.bootstrap.down(self.settings, True, out.append, err.append, runner=docker), 0)
        self.assertEqual(len(docker.of("docker", "rm", "-f")), 1)
        docker = FakeDocker()
        self.assertEqual(self.bootstrap.down(self.settings, True, out.append, err.append, runner=docker), 0)
        self.assertTrue(any("nothing to remove" in line for line in out))


if __name__ == "__main__":
    unittest.main()
