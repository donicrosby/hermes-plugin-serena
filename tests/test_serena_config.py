"""``serena_config.py``: line-preserving edits of the sidecar's Serena configuration."""

from __future__ import annotations

import unittest

from . import support


class FakeDocker:
    """Answers ``docker exec`` reads and writes against an in-memory file."""

    def __init__(self, text: str, fail_reads: bool = False) -> None:
        self.text = text
        self.fail_reads = fail_reads
        self.writes: list[str] = []
        self.commands: list[list[str]] = []

    def __call__(self, command, stdin_text):
        self.commands.append(list(command))
        if "-i" in command:
            self.writes.append(stdin_text or "")
            self.text = stdin_text or ""
            return 0, "", ""
        if self.fail_reads:
            return 1, "", "no such container"
        return 0, self.text, ""


class ApplyKeysTests(unittest.TestCase):
    def setUp(self) -> None:
        self.serena_config = support.plugin().serena_config

    def test_only_the_two_key_lines_change(self) -> None:
        new_text, changed = self.serena_config.apply_keys(support.SAMPLE_SERENA_CONFIG, self.serena_config.ON_KEYS)
        self.assertEqual(changed, ("web_dashboard", "web_dashboard_listen_address"))
        old_lines = support.SAMPLE_SERENA_CONFIG.splitlines()
        new_lines = new_text.splitlines()
        self.assertEqual(len(new_lines), len(old_lines))
        diffs = [(before, after) for before, after in zip(old_lines, new_lines) if before != after]
        self.assertEqual(diffs, [("web_dashboard: false", "web_dashboard: true"),
                                 ("web_dashboard_listen_address: 127.0.0.1   # loopback",
                                  'web_dashboard_listen_address: "0.0.0.0"')])
        self.assertIn("  - localhost\n", new_text)
        self.assertIn("log_level: 20\n", new_text)

    def test_already_set_leaves_the_bytes_alone(self) -> None:
        new_text, changed = self.serena_config.apply_keys(support.SAMPLE_SERENA_CONFIG, self.serena_config.OFF_KEYS)
        self.assertEqual(changed, ())
        self.assertEqual(new_text, support.SAMPLE_SERENA_CONFIG)

    def test_missing_key_is_appended(self) -> None:
        new_text, changed = self.serena_config.apply_keys("log_level: 20", {"web_dashboard": "true"})
        self.assertEqual(new_text, "log_level: 20\nweb_dashboard: true\n")
        self.assertEqual(changed, ("web_dashboard",))

    def test_quoted_and_capitalised_values_compare_plain(self) -> None:
        new_text, changed = self.serena_config.apply_keys("web_dashboard: True\n", {"web_dashboard": "true"})
        self.assertEqual(changed, ())
        self.assertEqual(new_text, "web_dashboard: True\n")

    def test_desired_keys(self) -> None:
        self.assertEqual(dict(self.serena_config.desired(True)),
                         {"web_dashboard": "true", "web_dashboard_listen_address": '"0.0.0.0"'})
        self.assertEqual(dict(self.serena_config.desired(False)), {"web_dashboard": "false"})


class ApplyThroughDockerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.serena_config = support.plugin().serena_config

    def test_apply_writes_once_then_reports_unchanged(self) -> None:
        docker = FakeDocker(support.SAMPLE_SERENA_CONFIG)
        changed, keys = self.serena_config.apply(docker, "sidecar", True)
        self.assertTrue(changed)
        self.assertEqual(keys, ("web_dashboard", "web_dashboard_listen_address", "agent_interface"))
        self.assertEqual(len(docker.writes), 1)
        self.assertIn("web_dashboard: true\n", docker.writes[0])
        self.assertIn("agent_interface: tools\n", docker.writes[0])
        self.assertIn("web_dashboard_trusted_hosts:\n", docker.writes[0])
        self.assertTrue(all(cmd[:4] == ["docker", "exec", "-i", "sidecar"] for cmd in docker.commands if "-i" in cmd))
        reads = [cmd for cmd in docker.commands if "-i" not in cmd]
        self.assertIn('${SERENA_HOME:-$HOME/.serena}/serena_config.yml', " ".join(reads[0]))
        self.assertIn('${SERENA_HOME:-$HOME/.serena}/serena_config.yml', " ".join([cmd for cmd in docker.commands if "-i" in cmd][0]))
        changed_again, keys_again = self.serena_config.apply(docker, "sidecar", True)
        self.assertFalse(changed_again)
        self.assertEqual(keys_again, ())
        self.assertEqual(len(docker.writes), 1)

    def test_read_failure_is_reported(self) -> None:
        docker = FakeDocker("", fail_reads=True)
        with self.assertRaises(self.serena_config.SerenaConfigError) as caught:
            self.serena_config.apply(docker, "sidecar", True)
        self.assertIn("sidecar", str(caught.exception))
        self.assertEqual(docker.writes, [])

    def test_reconcile_selects_the_classic_interface_and_trusts_the_repositories(self) -> None:
        repo = support.plugin().config.Repo(name="example", path="/srv/example", worktrees="wt")
        settings = support.settings(repos=(repo,))
        template = support.SAMPLE_SERENA_CONFIG + "agent_interface: REPL\ntrusted_project_path_patterns: []\n"
        new_text, changed = self.serena_config.reconcile(template, True, settings)
        self.assertEqual(changed, ("web_dashboard", "web_dashboard_listen_address", "agent_interface", "trusted_project_path_patterns"))
        self.assertIn("agent_interface: tools\n", new_text)
        self.assertIn("trusted_project_path_patterns:\n  - /srv/example\n  - /srv/example/wt/**\n", new_text)
        self.assertIn("log_level: 20\n", new_text)
        again, changed_again = self.serena_config.reconcile(new_text, True, settings)
        self.assertEqual((again, changed_again), (new_text, ()))

    def test_list_block_edits_every_spelling(self) -> None:
        block = self.serena_config.apply_list_block
        self.assertEqual(block("k: []\n", "k", ["a"]), ("k:\n  - a\n", True))
        self.assertEqual(block("k:\n  - a\n  - b\nnext: 1\n", "k", ["a", "b"]), ("k:\n  - a\n  - b\nnext: 1\n", False))
        text, changed = block("k:\n  - a\nnext: 1\n", "k", ["b", "c"])
        self.assertEqual((text, changed), ("k:\n  - b\n  - c\nnext: 1\n", True))
        self.assertEqual(block("k: ['a', 'b']\n", "k", ["a", "b"]), ("k: ['a', 'b']\n", False))
        self.assertEqual(block("other: 1\n", "k", ["a"]), ("other: 1\nk:\n  - a\n", True))

    def test_dashboard_enabled_reads_the_truth_or_none(self) -> None:
        on, _ = self.serena_config.apply_keys(support.SAMPLE_SERENA_CONFIG, self.serena_config.ON_KEYS)
        self.assertTrue(self.serena_config.dashboard_enabled(FakeDocker(on), "sidecar"))
        self.assertFalse(self.serena_config.dashboard_enabled(FakeDocker(support.SAMPLE_SERENA_CONFIG), "sidecar"))
        self.assertIsNone(self.serena_config.dashboard_enabled(FakeDocker("", fail_reads=True), "sidecar"))


if __name__ == "__main__":
    unittest.main()
