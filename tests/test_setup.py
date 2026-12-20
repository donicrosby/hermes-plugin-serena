"""``setup.py``: the plan by role, idempotence, the dry run, and the writes."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from . import support


class SetupTests(unittest.TestCase):
    def setUp(self) -> None:
        self.plugin = support.plugin()
        self.setup = self.plugin.setup
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.home = self.base / "home"
        self.home.mkdir()
        (self.home / "config.yaml").write_text("mcp_servers: {}\nplugins:\n  enabled: []\n")
        for name in ("coder", "planner"):
            (self.home / "profiles" / name).mkdir(parents=True)
            (self.home / "profiles" / name / "config.yaml").write_text("mcp_servers: {}\nplugins:\n  enabled: []\n")
        self.plugin_dir = self.base / "plugin"
        self.plugin_dir.mkdir()
        self.settings = support.settings()
        self.docker = _FakeDocker(support.SAMPLE_SERENA_CONFIG)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _snapshot(self) -> dict[Path, bytes]:
        return {path: path.read_bytes() for path in self.home.rglob("config.yaml")}

    def _real_write(self, home: Path, entry: dict) -> tuple[bool, str]:
        path = home / "config.yaml"
        current = yaml.safe_load(path.read_text()) or {}
        current.setdefault("mcp_servers", {})["serena"] = entry
        path.write_text(yaml.safe_dump(current))
        return True, ""

    def _real_enable(self, home: Path, name: str) -> tuple[bool, str]:
        path = home / "config.yaml"
        current = yaml.safe_load(path.read_text()) or {}
        current.setdefault("plugins", {}).setdefault("enabled", []).append(name)
        path.write_text(yaml.safe_dump(current))
        return True, ""

    def _run(self, lines_out: list[str], lines_err: list[str], **kwargs) -> int:
        dry_run = kwargs.pop("dry_run", False)
        return self.setup.run(self.settings, self.plugin_dir, dry_run, out=lines_out.append, err=lines_err.append,
                              runner=self.docker, home=self.home, **kwargs)

    def test_plan_shapes_by_role(self) -> None:
        plans = self.setup.plan(self.settings, self.home, "hermes-plugin-serena", self.plugin_dir / "launcher.py")
        self.assertEqual([item.name for item in plans], ["default", "coder"])
        orchestrator, coder = plans
        self.assertEqual(orchestrator.entry, {"url": "http://serena-test:9121/mcp"})
        self.assertTrue(orchestrator.entry_changes and orchestrator.plugin_changes)
        self.assertEqual(coder.entry["command"], "python3")
        self.assertEqual(coder.entry["args"][0], str(self.plugin_dir / "launcher.py"))
        self.assertEqual(coder.entry["args"][1:3], ["--container", "serena-test"])
        repos = json.loads(coder.entry["args"][4])
        self.assertEqual(repos, [{"name": "example", "path": "/srv/example", "worktrees": ".worktrees"}])
        self.assertEqual(coder.entry["args"][5:], ["--context", "ide", "--serena-bin", "serena"])
        self.assertEqual(coder.entry["env"], {"HERMES_KANBAN_TASK": "${HERMES_KANBAN_TASK}"})

    def test_worker_entry_carries_the_sidecar_environment_and_project_config(self) -> None:
        settings = support.settings(
            serena_bin="/opt/serena/bin/serena", container_env=(("HOME", "/var/lib/serena"), ("RUSTUP_TOOLCHAIN", "stable")),
            repos=(support.plugin().config.Repo(name="example", path="/srv/example", worktrees=".worktrees",
                                                project_config="project_name: example\n"),),
        )
        entry = self.setup.mcp_entry(settings, "worker", self.plugin_dir / "launcher.py")
        self.assertEqual(entry["args"][-4:], ["--env", "HOME=/var/lib/serena", "--env", "RUSTUP_TOOLCHAIN=stable"])
        self.assertEqual(entry["args"][entry["args"].index("--serena-bin") + 1], "/opt/serena/bin/serena")
        self.assertEqual(json.loads(entry["args"][4])[0]["project_config"], "project_name: example\n")

    def test_plan_marks_an_excluded_profile_and_never_reads_it(self) -> None:
        settings = support.settings(workers=("coder", "planner"), exclude=("planner",))
        (self.home / "profiles" / "planner" / "config.yaml").unlink()
        plans = self.setup.plan(settings, self.home, "p", self.plugin_dir / "launcher.py")
        excluded = next(item for item in plans if item.name == "planner")
        self.assertIsNone(excluded.entry)
        self.assertFalse(excluded.changes)

    def test_dry_run_writes_nothing(self) -> None:
        before = self._snapshot()
        writes: list[tuple[Path, dict]] = []
        enables: list[tuple[Path, str]] = []
        out: list[str] = []
        code = self._run(out, [], dry_run=True,
                         write_entry=lambda home, entry: writes.append((home, entry)) or (True, ""),
                         enable_plugin=lambda home, name: enables.append((home, name)) or (True, ""))
        self.assertEqual(code, 0)
        self.assertEqual(writes, [])
        self.assertEqual(enables, [])
        self.assertEqual(self._snapshot(), before)
        self.assertEqual(self.docker.writes, [])
        self.assertTrue(any("would write mcp entry" in line for line in out))
        self.assertTrue(any("would enable plugin" in line for line in out))
        self.assertTrue(any("would change (web_dashboard, web_dashboard_listen_address, agent_interface" in line for line in out))

    def test_run_writes_every_profile_then_a_second_run_changes_nothing(self) -> None:
        writes: list[Path] = []
        enables: list[Path] = []

        def write(home: Path, entry: dict) -> tuple[bool, str]:
            writes.append(home)
            return self._real_write(home, entry)

        def enable(home: Path, name: str) -> tuple[bool, str]:
            enables.append(home)
            return self._real_enable(home, name)

        out: list[str] = []
        self.assertEqual(self._run(out, [], write_entry=write, enable_plugin=enable), 0)
        self.assertEqual(writes, [self.home, self.home / "profiles" / "coder"])
        self.assertEqual(enables, [self.home, self.home / "profiles" / "coder"])
        self.assertEqual(len(self.docker.writes), 1)
        self.assertTrue(any("Serena configuration changed" in line for line in out))

        writes.clear()
        enables.clear()
        out.clear()
        self.assertEqual(self._run(out, [], write_entry=write, enable_plugin=enable), 0)
        self.assertEqual(writes, [])
        self.assertEqual(enables, [])
        self.assertEqual(len(self.docker.writes), 1)
        self.assertTrue(any("unchanged" in line for line in out))
        self.assertTrue(any("Serena configuration already matching" in line for line in out))

    def test_write_failure_stops_with_the_reason(self) -> None:
        out: list[str] = []
        err: list[str] = []
        code = self._run(out, err, write_entry=lambda home, entry: (False, "disk full"),
                         enable_plugin=lambda home, name: (True, ""))
        self.assertEqual(code, 1)
        self.assertTrue(any("disk full" in line for line in err))
        self.assertEqual(self.docker.writes, [])

    def test_enable_failure_stops_with_the_reason(self) -> None:
        err: list[str] = []
        code = self._run([], err, write_entry=self._real_write,
                         enable_plugin=lambda home, name: (False, "plugins cli refused"))
        self.assertEqual(code, 1)
        self.assertTrue(any("plugins cli refused" in line for line in err))

    def test_excluded_profile_is_reported_and_skipped(self) -> None:
        settings = support.settings(workers=("coder", "planner"), exclude=("coder",))
        out: list[str] = []
        writes: list[Path] = []
        code = self.setup.run(settings, self.plugin_dir, False, out.append, lambda line: None, runner=self.docker,
                              home=self.home, write_entry=lambda home, entry: writes.append(home) or self._real_write(home, entry),
                              enable_plugin=self._real_enable)
        self.assertEqual(code, 0)
        self.assertIn("coder: excluded", out)
        self.assertNotIn(self.home / "profiles" / "coder", writes)

    def test_a_missing_sidecar_wires_nothing_and_names_the_fix(self) -> None:
        self.docker.container_exists = False
        out: list[str] = []
        err: list[str] = []
        code = self._run(out, err, write_entry=self._real_write, enable_plugin=self._real_enable)
        self.assertEqual(code, 1)
        self.assertTrue(any("Set `image`" in line for line in out))
        self.assertEqual(self.docker.writes, [])
        self.assertFalse(any("wrote mcp entry" in line for line in out))
        self.assertTrue(any("would write mcp entry" in line for line in out))

    def test_a_dry_run_with_a_missing_sidecar_prints_the_plan_and_succeeds(self) -> None:
        self.docker.container_exists = False
        out: list[str] = []
        err: list[str] = []
        code = self.setup.run(support.settings(image="ghcr.io/oraios/serena:latest", serena_home="/srv/serena"),
                              self.plugin_dir, True, out.append, err.append, runner=self.docker, home=self.home,
                              write_entry=lambda home, entry: (True, ""), enable_plugin=lambda home, name: (True, ""))
        self.assertEqual(code, 0)
        self.assertTrue(any("setup would bring it up from" in line for line in out))
        self.assertFalse(any("wrote mcp entry" in line for line in out))


class _FakeDocker:
    def __init__(self, text: str) -> None:
        self.text = text
        self.writes: list[str] = []

    def __call__(self, command, stdin_text):
        if command[:2] == ["docker", "inspect"]:
            if getattr(self, "container_exists", True) or getattr(self, "created", False):
                return 0, support.inspect_json(support.definition()), ""
            return 1, "", "No such object"
        if command[:3] == ["docker", "run", "-d"]:
            self.created = True
            return 0, "newcontainer", ""
        if command[:2] == ["docker", "pull"] or command[:3] == ["docker", "image", "inspect"]:
            return 0, "[]", ""
        if command[:2] == ["docker", "exec"] and any("command -v" in part for part in command):
            return 0, "", ""
        if "-i" in command:
            self.writes.append(stdin_text or "")
            self.text = stdin_text or ""
            return 0, "", ""
        return 0, self.text, ""


if __name__ == "__main__":
    unittest.main()
