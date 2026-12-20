"""``config.py``: loading, defaults and validation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from . import support

EXAMPLE = (support.ROOT / "config.example.yaml").read_text(encoding="utf-8").replace("/srv/example", "/srv/example")


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.config = support.plugin().config
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self.plugin_dir = self.base / "plugin"
        self.plugin_dir.mkdir()
        self.home = self.base / "home"
        self.home.mkdir()
        (self.home / "config.yaml").write_text("mcp_servers: {}\n")
        for name in ("coder", "planner"):
            (self.home / "profiles" / name).mkdir(parents=True)
            (self.home / "profiles" / name / "config.yaml").write_text("mcp_servers: {}\n")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def _write(self, text: str) -> None:
        (self.plugin_dir / "config.yaml").write_text(text, encoding="utf-8")

    def test_example_file_loads_with_its_profiles_present(self) -> None:
        (self.home / "profiles" / "bug-hunter").mkdir()
        (self.home / "profiles" / "bug-hunter" / "config.yaml").write_text("")
        (self.home / "profiles" / "sec-eng").mkdir()
        (self.home / "profiles" / "sec-eng" / "config.yaml").write_text("")
        (self.home / "profiles" / "slop-remover").mkdir()
        (self.home / "profiles" / "slop-remover" / "config.yaml").write_text("")
        self._write(EXAMPLE)
        settings = self.config.load(self.plugin_dir, home=self.home)
        self.assertEqual(settings.container, "serena")
        self.assertEqual(settings.shared_url, "http://serena:9121/mcp")
        self.assertEqual(settings.orchestrator, "default")
        self.assertEqual(settings.workers, ("coder", "planner", "bug-hunter", "sec-eng", "slop-remover"))
        self.assertEqual(settings.repos[0].path, "/srv/example")
        self.assertEqual(settings.repos[0].worktrees_path, Path("/srv/example/.worktrees"))
        self.assertEqual(settings.ports, range(24282, 24332))
        self.assertEqual(settings.dashboard_host, "127.0.0.1")
        self.assertEqual(settings.port_binding, "127.0.0.1:24282-24331:24282-24331")
        self.assertEqual(settings.shared_port, 9121)
        self.assertEqual(settings.serena_bin, "/workspaces/serena/.venv/bin/serena")
        self.assertEqual(settings.image, "ghcr.io/oraios/serena:latest")
        self.assertEqual(settings.network, "hermes_net")
        self.assertEqual(settings.serena_home, "/srv/serena")
        self.assertEqual(settings.shared_project_path, "/srv/example")

    def test_image_settings_are_optional_and_validated(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\n")
        settings = self.config.load(self.plugin_dir, home=self.home)
        self.assertIsNone(settings.image)
        self.assertIsNone(settings.network)
        self.assertIsNone(settings.serena_home)
        self.assertIsNone(settings.shared_project_path)
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\nimage: example/serena:latest\n")
        with self.assertRaises(self.config.SettingsError) as caught:
            self.config.load(self.plugin_dir, home=self.home)
        self.assertIn("shared.project", str(caught.exception))
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\nserena_home: relative/dir\n")
        with self.assertRaises(self.config.SettingsError):
            self.config.load(self.plugin_dir, home=self.home)

    def test_defaults_fill_the_optional_keys(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\n")
        settings = self.config.load(self.plugin_dir, home=self.home)
        self.assertEqual(settings.orchestrator, "default")
        self.assertEqual(settings.workers, ())
        self.assertEqual(settings.repos, ())
        self.assertEqual(settings.context, "ide")
        self.assertEqual((settings.first_port, settings.last_port), (24282, 24331))
        self.assertEqual(settings.dashboard_host, "127.0.0.1")

    def test_missing_file_names_the_example_to_copy(self) -> None:
        with self.assertRaises(self.config.SettingsError) as caught:
            self.config.load(self.plugin_dir, home=self.home)
        self.assertIn("config.example.yaml", str(caught.exception))
        self.assertIn(str(self.plugin_dir / "config.yaml"), str(caught.exception))

    def test_unknown_profile_is_named(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos:\n  - name: r\n    path: /srv/r\n"
                    "profiles:\n  workers: [ghost]\n")
        with self.assertRaises(self.config.SettingsError) as caught:
            self.config.load(self.plugin_dir, home=self.home)
        self.assertIn("ghost", str(caught.exception))

    def test_excluded_profile_need_not_exist(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos:\n  - name: r\n    path: /srv/r\n"
                    "profiles:\n  workers: [ghost]\n  exclude: [ghost]\n")
        self.assertEqual(self.config.load(self.plugin_dir, home=self.home).workers, ("ghost",))

    def test_workers_without_a_repository_is_refused(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\nprofiles:\n  workers: [coder]\n")
        with self.assertRaises(self.config.SettingsError) as caught:
            self.config.load(self.plugin_dir, home=self.home)
        self.assertIn("repos", str(caught.exception))

    def test_port_range_is_validated(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\ndashboard:\n  first_port: 25000\n")
        with self.assertRaises(self.config.SettingsError):
            self.config.load(self.plugin_dir, home=self.home)

    def test_shared_url_must_be_http(self) -> None:
        self._write("container: c\nshared:\n  url: serena:9121\nrepos: []\n")
        with self.assertRaises(self.config.SettingsError):
            self.config.load(self.plugin_dir, home=self.home)

    def test_profile_home_follows_the_platform_layout(self) -> None:
        self.assertEqual(self.config.profile_home(self.home, "default"), self.home)
        self.assertEqual(self.config.profile_home(self.home, "coder"), self.home / "profiles" / "coder")

    def test_sidecar_values_are_read_or_defaulted(self) -> None:
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\n")
        settings = self.config.load(self.plugin_dir, home=self.home)
        self.assertEqual(settings.serena_bin, "serena")
        self.assertEqual(settings.container_env, ())
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\nserena_bin: /opt/serena/bin/serena\n"
                    "container_env:\n  HOME: /var/lib/serena\n  RUSTUP_TOOLCHAIN: stable\n")
        settings = self.config.load(self.plugin_dir, home=self.home)
        self.assertEqual(settings.serena_bin, "/opt/serena/bin/serena")
        self.assertEqual(dict(settings.container_env), {"HOME": "/var/lib/serena", "RUSTUP_TOOLCHAIN": "stable"})
        self._write("container: c\nshared:\n  url: http://c:9121/mcp\nrepos: []\ncontainer_env:\n  HOME:\n    - x\n")
        with self.assertRaises(self.config.SettingsError):
            self.config.load(self.plugin_dir, home=self.home)


if __name__ == "__main__":
    unittest.main()
