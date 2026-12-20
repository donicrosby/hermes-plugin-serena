"""``launcher.py``: resolution, the preflight, seeding, arguments and the stdin pump."""

from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path

from . import support

REPOS_JSON = '[{"name": "example", "path": "%s", "worktrees": ".worktrees", "project_config": "project_name: example\\n"}]'


class _Sink:
    def __init__(self) -> None:
        self.received = b""
        self.closed = False

    def write(self, data: bytes) -> None:
        self.received += data

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.closed = True


class _Child:
    def __init__(self, code: int = 0) -> None:
        self.stdin = _Sink()
        self.code = code
        self.command = None

    def wait(self) -> int:
        return self.code


class LauncherTests(unittest.TestCase):
    def setUp(self) -> None:
        self.launcher = support.launcher()
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.repos_json = REPOS_JSON % self.root
        (self.root / ".worktrees" / "task-one").mkdir(parents=True)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _spawn(self, child: _Child):
        def spawn(command, **kwargs):
            child.command = list(command)
            return child
        return spawn

    def _runner(self, found: bool = True, calls: list | None = None):
        def runner(command):
            if calls is not None:
                calls.append(list(command))
            return (0 if found else 1), "", ""
        return runner

    def test_card_comes_from_the_environment(self) -> None:
        self.assertEqual(self.launcher.task_id({"HERMES_KANBAN_TASK": "task-env"}), "task-env")
        self.assertIsNone(self.launcher.task_id({}))

    def test_the_cards_worktree_is_resolved_first(self) -> None:
        options = self.launcher.parse_args(["--container", "c", "--repos", self.repos_json])
        repo, worktree = self.launcher.resolve_project(options.repos, "task-one", Path("/elsewhere"))
        self.assertEqual(repo.name, "example")
        self.assertEqual(worktree, self.root / ".worktrees" / "task-one")

    def test_a_working_directory_inside_the_worktrees_is_the_project(self) -> None:
        options = self.launcher.parse_args(["--container", "c", "--repos", self.repos_json])
        inside = self.root / ".worktrees" / "task-one" / "crates"
        repo, worktree = self.launcher.resolve_project(options.repos, None, inside)
        self.assertEqual(repo.name, "example")
        self.assertEqual(worktree, inside)
        self.assertIsNone(self.launcher.resolve_project(options.repos, None, Path("/elsewhere")))

    def test_a_card_without_a_worktree_falls_back_to_the_working_directory(self) -> None:
        options = self.launcher.parse_args(["--container", "c", "--repos", self.repos_json])
        repo, worktree = self.launcher.resolve_project(options.repos, "task-none", self.root / ".worktrees" / "task-one")
        self.assertEqual(worktree, self.root / ".worktrees" / "task-one")

    def test_instance_command_carries_env_path_and_log_level(self) -> None:
        options = self.launcher.parse_args(["--container", "sidecar", "--repos", self.repos_json, "--context", "ide",
                                            "--serena-bin", "/opt/serena/bin/serena", "--env", "HOME=/h", "--env", "X=1"])
        command = self.launcher.instance_command(options, Path("/w"))
        self.assertEqual(command, [
            "docker", "exec", "-i", "--env", "HOME=/h", "--env", "X=1", "sidecar",
            "/opt/serena/bin/serena", "start-mcp-server",
            "--transport", "stdio", "--project", "/w", "--context", "ide", "--open-web-dashboard", "false",
            "--log-level", "ERROR",
        ])

    def test_executable_preflight_uses_the_instance_environment(self) -> None:
        calls: list[list[str]] = []
        options = self.launcher.parse_args(["--container", "sidecar", "--repos", self.repos_json,
                                            "--serena-bin", "/opt/serena/bin/serena", "--env", "HOME=/h"])
        self.assertTrue(self.launcher.executable_found(self._runner(True, calls), options))
        self.assertEqual(calls[0], ["docker", "exec", "--env", "HOME=/h", "sidecar", "sh", "-c",
                                    "command -v /opt/serena/bin/serena >/dev/null 2>&1"])
        self.assertFalse(self.launcher.executable_found(self._runner(False), options))

    def test_project_config_is_seeded_only_when_missing(self) -> None:
        worktree = self.root / "wt"
        worktree.mkdir()
        self.assertTrue(self.launcher.seed_project_config(worktree, "project_name: x\n"))
        self.assertEqual((worktree / ".serena" / "project.yml").read_text(), "project_name: x\n")
        self.assertFalse(self.launcher.seed_project_config(worktree, "project_name: y\n"))
        self.assertFalse(self.launcher.seed_project_config(self.root / "none", None))

    def test_missing_container_exits_2(self) -> None:
        child = _Child()
        code = self.launcher.main(["--repos", self.repos_json], stdin=io.BytesIO(b""), spawn=self._spawn(child),
                                  runner=self._runner(), env={})
        self.assertEqual(code, 2)
        self.assertIsNone(child.command)

    def test_bad_env_assignment_exits_2(self) -> None:
        child = _Child()
        code = self.launcher.main(["--container", "c", "--repos", self.repos_json, "--env", "NOVALUE"],
                                  stdin=io.BytesIO(b""), spawn=self._spawn(child), runner=self._runner(), env={})
        self.assertEqual(code, 2)

    def test_unresolvable_session_exits_1_and_starts_nothing(self) -> None:
        child = _Child()
        code = self.launcher.main(["--container", "c", "--repos", self.repos_json], stdin=io.BytesIO(b""),
                                  spawn=self._spawn(child), runner=self._runner(), env={},
                                  cwd=Path(self.root / "elsewhere"))
        self.assertEqual(code, 1)
        self.assertIsNone(child.command)

    def test_missing_executable_exits_1_with_the_setting_to_fix(self) -> None:
        child = _Child()
        code = self.launcher.main(["--container", "c", "--repos", self.repos_json], stdin=io.BytesIO(b""),
                                  spawn=self._spawn(child), runner=self._runner(found=False),
                                  env={"HERMES_KANBAN_TASK": "task-one"})
        self.assertEqual(code, 1)
        self.assertIsNone(child.command)

    def test_pump_reads_a_descriptor_and_closes_the_childs_stdin_at_eof(self) -> None:
        read_end, write_end = os.pipe()
        os.write(write_end, b"initialize\n")
        os.close(write_end)
        sink = _Sink()
        self.launcher.pump_stdin(read_end, sink)
        self.assertEqual(sink.received, b"initialize\n")
        self.assertTrue(sink.closed)

    def test_pump_reads_a_file_object(self) -> None:
        sink = _Sink()
        self.launcher.pump_stdin(io.BytesIO(b"ping"), sink)
        self.assertEqual(sink.received, b"ping")
        self.assertTrue(sink.closed)

    def test_main_seeds_logs_pumps_and_returns_the_childs_code(self) -> None:
        child = _Child(code=0)
        code = self.launcher.main(
            ["--container", "c", "--repos", self.repos_json, "--decision-log", str(self.root / "decisions.log")],
            stdin=io.BytesIO(b"ping"), spawn=self._spawn(child), runner=self._runner(), env={"HERMES_KANBAN_TASK": "task-one"},
        )
        self.assertEqual(code, 0)
        self.assertEqual(child.command[:5], ["docker", "exec", "-i", "c", "serena"])
        self.assertTrue(child.stdin.closed)
        self.assertEqual(child.stdin.received, b"ping")
        self.assertTrue((self.root / ".worktrees" / "task-one" / ".serena" / "project.yml").is_file())
        self.assertIn("task=task-one repo=example", (self.root / "decisions.log").read_text())

    def test_signal_death_of_the_child_is_reported_as_failure(self) -> None:
        child = _Child(code=-9)
        self.assertEqual(
            self.launcher.main(["--container", "c", "--repos", self.repos_json], stdin=io.BytesIO(b""),
                               spawn=self._spawn(child), runner=self._runner(), env={"HERMES_KANBAN_TASK": "task-one"}),
            1,
        )


if __name__ == "__main__":
    unittest.main()
