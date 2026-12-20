"""``cli.py``: the shared handler behind the CLI group and the slash command."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from . import support


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.cli = support.plugin().cli

    def test_unknown_subcommand_prints_usage(self) -> None:
        text = self.cli.run_text(["frobnicate"])
        self.assertIn("usage: hermes serena", text)
        self.assertIn("invalid choice", text)

    def test_no_subcommand_exits_2(self) -> None:
        parser = self.cli._Parser(prog="hermes serena")
        self.cli.setup_parser(parser)
        self.assertEqual(self.cli.handle(parser.parse_args([]), out=lambda line: None, err=lambda line: None), 2)

    def test_parser_lists_the_subcommands(self) -> None:
        parser = self.cli._Parser(prog="hermes serena")
        self.cli.setup_parser(parser)
        actions = [action for action in parser._actions if getattr(action, "choices", None)]
        self.assertEqual(sorted(actions[0].choices), ["config", "dashboard", "down", "setup", "status", "stop", "up"])
        self.assertTrue(all(getattr(action, "func", None) is self.cli.handle for action in parser._actions if hasattr(action, "func")))

    def test_missing_settings_are_reported_with_the_example_to_copy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            text = self.cli.run_text(["status"], plugin_dir=Path(tmp))
        self.assertTrue(text.startswith("error: No settings file"))
        self.assertIn("config.example.yaml", text)

    def test_slash_handler_splits_arguments_like_a_shell(self) -> None:
        class Ctx:
            ask_choice = None
        handler = self.cli.make_slash_handler(Ctx())
        self.assertIsInstance(handler('dashboard "example project"'), str)
        self.assertIn("error:", handler("status"))


if __name__ == "__main__":
    unittest.main()
