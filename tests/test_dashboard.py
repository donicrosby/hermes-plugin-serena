"""``dashboard.py``: probing, listing, selecting and stopping instances."""

from __future__ import annotations

import unittest

from . import support

TWO_INSTANCES = {
    24282: support.overview("example", "/srv/example", tools=10),
    24283: support.overview("task-one", "/srv/example/wt/task-one", tools=22),
}


def _fetch(table: dict, calls: list | None = None, heartbeat_after_shutdown: bool = False):
    def fetch(host, port, path, method="GET", timeout=1.0):
        if calls is not None:
            calls.append((host, port, path, method))
        if method == "PUT":
            return {"status": "success"}
        if path == "/heartbeat":
            if port in table:
                return {"status": "alive"} if not heartbeat_after_shutdown or not any(
                    c[2] == "/shutdown" for c in (calls or [])) else None
            return None
        return table.get(port)
    return fetch


class _Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        self.now += 1.0
        return self.now


class ProbeAndStatusTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dashboard = support.plugin().dashboard
        self.settings = support.settings()

    def test_probe_lists_every_answering_port_ordered_by_project(self) -> None:
        found = self.dashboard.probe(self.settings, _fetch(TWO_INSTANCES))
        self.assertEqual([(item.project, item.port, item.tools) for item in found],
                         [("example", 24282, 10), ("task-one", 24283, 22)])
        self.assertEqual(found[1].path, "/srv/example/wt/task-one")
        self.assertEqual(found[0].url("127.0.0.1"), "http://127.0.0.1:24282/dashboard/")

    def test_parse_overview_needs_an_active_project_and_accepts_the_older_keys(self) -> None:
        self.assertIsNone(self.dashboard.parse_overview(1, {"active_project": None}))
        self.assertIsNone(self.dashboard.parse_overview(1, {"project": {"name": ""}}))
        flat = support.overview("example", "/srv/example")
        flat["active_tools"] = ["a", "b", "c"]
        self.assertEqual(self.dashboard.parse_overview(1, flat).tools, 3)
        older = {"project": {"name": "example", "path": "/srv/example"}, "tools": {"active": ["a", "b"]},
                 "context": "ide"}
        self.assertEqual(self.dashboard.parse_overview(1, older).tools, 2)
        self.assertEqual(self.dashboard.parse_overview(1, older).context, "ide")

    def test_status_prints_one_row_per_instance(self) -> None:
        out: list[str] = []
        self.assertEqual(self.dashboard.status(self.settings, out.append, lambda line: None, fetch=_fetch(TWO_INSTANCES)), 0)
        rows = [line for line in out if "http://127.0.0.1:2428" in line]
        self.assertEqual(len(rows), 2)
        self.assertTrue(rows[0].startswith("example "))
        self.assertIn("http://127.0.0.1:24283/dashboard/", rows[1])
        self.assertIn("/srv/example/wt/task-one", rows[1])

    def test_status_with_nothing_answering_names_the_two_causes(self) -> None:
        def runner(command, stdin_text):
            if command[:2] == ["docker", "inspect"]:
                return 1, "", "no such container"
            return 0, support.SAMPLE_SERENA_CONFIG, ""

        out: list[str] = []
        code = self.dashboard.status(self.settings, out.append, lambda line: None, fetch=_fetch({}), runner=runner)
        self.assertEqual(code, 0)
        self.assertTrue(any("No live Serena instance" in line for line in out))
        self.assertTrue(any("DISABLED" in line for line in out))
        self.assertTrue(any("not published" in line for line in out))


class UrlTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dashboard = support.plugin().dashboard
        self.settings = support.settings()

    def test_one_project_prints_only_its_url(self) -> None:
        out: list[str] = []
        code = self.dashboard.print_urls(self.settings, "task-one", None, out.append, lambda line: None,
                                         fetch=_fetch(TWO_INSTANCES))
        self.assertEqual(code, 0)
        self.assertEqual(out, ["http://127.0.0.1:24283/dashboard/"])

    def test_no_project_prints_every_url(self) -> None:
        out: list[str] = []
        self.dashboard.print_urls(self.settings, None, None, out.append, lambda line: None, fetch=_fetch(TWO_INSTANCES))
        self.assertEqual(out, ["example                  http://127.0.0.1:24282/dashboard/",
                               "task-one                 http://127.0.0.1:24283/dashboard/"])

    def test_unknown_project_exits_1_listing_the_live_ones(self) -> None:
        out: list[str] = []
        err: list[str] = []
        code = self.dashboard.print_urls(self.settings, "nope", None, out.append, err.append, fetch=_fetch(TWO_INSTANCES))
        self.assertEqual(code, 1)
        self.assertEqual(out, [])
        self.assertTrue(any("live projects: example, task-one" in line for line in err))

    def test_ambiguous_name_lists_the_ports_and_the_option(self) -> None:
        table = {24282: support.overview("example", "/a"), 24283: support.overview("example", "/b")}
        out: list[str] = []
        err: list[str] = []
        code = self.dashboard.print_urls(self.settings, "example", None, out.append, err.append, fetch=_fetch(table))
        self.assertEqual(code, 1)
        self.assertEqual(out, [])
        self.assertEqual(len([line for line in err if line.startswith("error:   ")]), 2)
        self.assertTrue(any("example:24283" in line for line in err))
        self.assertTrue(any("--port" in line for line in err))
        out.clear()
        self.assertEqual(self.dashboard.print_urls(self.settings, "example", 24283, out.append, err.append,
                                                  fetch=_fetch(table)), 0)
        self.assertEqual(out, ["http://127.0.0.1:24283/dashboard/"])


class StopTests(unittest.TestCase):
    def setUp(self) -> None:
        self.dashboard = support.plugin().dashboard
        self.settings = support.settings()

    def test_stop_sends_shutdown_and_waits_for_silence(self) -> None:
        calls: list[tuple] = []
        out: list[str] = []
        code = self.dashboard.stop(self.settings, "example", None, out.append, lambda line: None,
                                   fetch=_fetch({24282: TWO_INSTANCES[24282]}, calls, heartbeat_after_shutdown=True),
                                   sleep=lambda seconds: None, clock=_Clock())
        self.assertEqual(code, 0)
        self.assertIn(("serena-test", 24282, "/shutdown", "PUT"), calls)
        self.assertTrue(any("has stopped" in line for line in out))

    def test_stop_needs_a_project(self) -> None:
        err: list[str] = []
        self.assertEqual(self.dashboard.stop(self.settings, None, None, lambda line: None, err.append, fetch=_fetch({})), 1)
        self.assertTrue(any("needs a project" in line for line in err))

    def test_stop_exits_1_when_the_instance_keeps_answering(self) -> None:
        err: list[str] = []
        code = self.dashboard.stop(self.settings, "example", None, lambda line: None, err.append,
                                   fetch=_fetch({24282: TWO_INSTANCES[24282]}), sleep=lambda seconds: None,
                                   clock=_Clock(), timeout=3.0)
        self.assertEqual(code, 1)
        self.assertTrue(any("still answering" in line for line in err))

    def test_stop_exits_1_when_nothing_matches(self) -> None:
        err: list[str] = []
        self.assertEqual(self.dashboard.stop(self.settings, "ghost", None, lambda line: None, err.append, fetch=_fetch({})), 1)


if __name__ == "__main__":
    unittest.main()
