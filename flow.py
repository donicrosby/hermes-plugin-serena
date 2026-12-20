"""The first-run flow: the questions, their defaults, and the file they write.

The flow talks to an ``Ask`` with three operations. The terminal implementation
prints the question with its default and reads a line; the chat implementation
maps each operation onto a choice prompt; a scripted one serves the tests. Every
question carries the current value or the example's as its default, so empty
answers change nothing.
"""

from __future__ import annotations

import copy
import socket
import sys
import time
from pathlib import Path
from typing import Callable, Mapping

import yaml

from . import bootstrap, config, publish, serena_config, setup

MODE_IMAGE = "image"
MODE_EXISTING = "existing"
DEFAULT_IMAGE = "ghcr.io/oraios/serena:latest"
DEFAULT_SHARED_PORT = 9121
NEVER_SUGGESTED_NETWORKS = ("bridge", "host", "none", "")
HEADER = (
    "# Deployment settings for the Serena plugin, written by `hermes serena config`.\n"
    "# config.example.yaml documents every key. Run `hermes serena setup` after editing by hand.\n"
)


class FlowStopped(Exception):
    """A question could not be answered; nothing is written."""


class Ask:
    """The seam between the flow and a surface."""

    def choose(self, question: str, options: list[tuple[str, str]], default: str) -> str:
        raise NotImplementedError

    def text(self, question: str, default: str | None) -> str:
        raise NotImplementedError

    def confirm(self, question: str, default: bool = True) -> bool:
        raise NotImplementedError


class TerminalAsk(Ask):
    """Prompts on the terminal; an empty line keeps the default."""

    def __init__(self, read: Callable[[str], str] = input, write: Callable[[str], None] = print) -> None:
        self.read = read
        self.write = write

    def choose(self, question: str, options: list[tuple[str, str]], default: str) -> str:
        labels = " | ".join(f"{value} = {label}" for value, label in options)
        answer = self.read(f"{question}\n  {labels}\n  [{default}] ").strip()
        if not answer:
            return default
        if answer in {value for value, _ in options}:
            return answer
        self.write(f"  '{answer}' is not one of the choices; keeping '{default}'")
        return default

    def text(self, question: str, default: str | None) -> str:
        shown = f" [{default}]" if default else ""
        answer = self.read(f"{question}{shown}: ").strip()
        return answer or (default or "")

    def confirm(self, question: str, default: bool = True) -> bool:
        answer = self.read(f"{question} [{'Y/n' if default else 'y/N'}] ").strip().lower()
        if not answer:
            return default
        return answer in ("y", "yes")


class ChatAsk(Ask):
    """Asks with the gateway's choice prompts; the default is the first choice."""

    def __init__(self, ctx) -> None:
        self.ask_choice = getattr(ctx, "ask_choice", None)

    def _ask(self, question: str, choices: list[dict]) -> str | None:
        if self.ask_choice is None:
            return None
        return self.ask_choice(question, choices)

    def choose(self, question: str, options: list[tuple[str, str]], default: str) -> str:
        ordered = sorted(options, key=lambda item: item[0] != default)
        answer = self._ask(question, [{"value": value, "label": label} for value, label in ordered])
        if answer is None:
            raise FlowStopped(question)
        return answer if answer in {value for value, _ in options} else default

    def text(self, question: str, default: str | None) -> str:
        answer = self._ask(question, [{"value": default or "", "label": f"{default or '(empty)'} (keep)"}])
        if answer is None:
            raise FlowStopped(question)
        return answer

    def confirm(self, question: str, default: bool = True) -> bool:
        answer = self._ask(question, [{"value": "yes", "label": "Yes"}, {"value": "no", "label": "No"}])
        if answer is None:
            raise FlowStopped(question)
        return answer == "yes"


class ScriptedAsk(Ask):
    """Answers from a script, in question order; a missing answer stops the flow."""

    def __init__(self, answers: list[str]) -> None:
        self.answers = list(answers)
        self.questions: list[str] = []
        self.defaults: list[object] = []

    def choose(self, question: str, options: list[tuple[str, str]], default: str) -> str:
        self.questions.append(question)
        self.defaults.append(default)
        return self.answers.pop(0) if self.answers else default

    def text(self, question: str, default: str | None) -> str:
        self.questions.append(question)
        self.defaults.append(default)
        if not self.answers:
            return default or ""
        return self.answers.pop(0) or (default or "")

    def confirm(self, question: str, default: bool = True) -> bool:
        self.questions.append(question)
        self.defaults.append(default)
        if not self.answers:
            return default
        return self.answers.pop(0).lower() in ("y", "yes", "true")


def detected_profiles(home: Path) -> list[str]:
    """The orchestrator's own profile first, then every profile directory holding a config.yaml."""
    names = sorted(path.parent.name for path in (home / "profiles").glob("*/config.yaml")) if (home / "profiles").is_dir() else []
    return [config.DEFAULT_PROFILE, *names]


def gateway_network(runner: publish.Runner, hostname: str | None = None) -> str | None:
    """The first user-defined network the gateway's container is on, read through the docker socket."""
    hostname = socket.gethostname() if hostname is None else hostname
    if not hostname:
        return None
    code, out, _ = runner(["docker", "inspect", hostname, "--format",
                           "{{range $name, $_ := .NetworkSettings.Networks}}{{$name}} {{end}}"], None)
    if code != 0:
        return None
    networks = sorted(name for name in out.split() if name not in NEVER_SUGGESTED_NETWORKS)
    return networks[0] if networks else None


def example_mapping(plugin_dir: Path) -> dict:
    loaded = yaml.safe_load((plugin_dir / config.EXAMPLE_FILE).read_text(encoding="utf-8")) or {}
    return loaded if isinstance(loaded, dict) else {}


def current_mapping(plugin_dir: Path) -> dict:
    loaded = yaml.safe_load((plugin_dir / config.CONFIG_FILE).read_text(encoding="utf-8")) or {}
    return loaded if isinstance(loaded, dict) else {}


def _split_names(answer: str) -> list[str]:
    return [name.strip() for name in answer.replace(";", ",").split(",") if name.strip()]


def questions(seed: Mapping, ask: Ask, home: Path, runner: publish.Runner = publish.real_runner) -> dict:
    """Ask the deployment's values; return the settings mapping the answers produce."""
    mapping = copy.deepcopy(dict(seed))
    mode = ask.choose(
        "How should Serena run?",
        [(MODE_IMAGE, "Create the sidecar from an image (the plugin pulls it and brings it up)"),
         (MODE_EXISTING, "Attach to a container that already exists")],
        default=MODE_IMAGE if seed.get("image") else MODE_EXISTING,
    )
    container = ask.text("Sidecar container name", str(seed.get("container") or "serena"))
    mapping["container"] = container
    if mode == MODE_IMAGE:
        mapping["image"] = ask.text("Serena image", str(seed.get("image") or DEFAULT_IMAGE))
        suggested = gateway_network(runner)
        mapping["network"] = ask.text(
            "Docker network the gateway and the sidecar share (the gateway reaches the sidecar by its name)",
            suggested or str(seed.get("network") or "") or None) or None
        mapping["serena_home"] = ask.text("Host directory for the image's Serena home (configuration, logs)",
                                          str(seed.get("serena_home") or (home / "serena"))) or None
    else:
        for key in ("image", "network", "serena_home"):
            mapping.pop(key, None)

    seed_repos = list(seed.get("repos") or [])
    repos: list[dict] = []
    while True:
        index = len(repos)
        previous = seed_repos[index] if index < len(seed_repos) else {}
        path = ask.text(f"Repository {index + 1}: checkout path as the container sees it", previous.get("path"))
        if not path:
            break
        entry = {"name": ask.text(f"Repository {index + 1}: name",
                                  previous.get("name") if path == previous.get("path") else Path(path).name),
                 "path": path,
                 "worktrees": ask.text(f"Repository {index + 1}: worktrees directory", previous.get("worktrees") or ".worktrees")}
        if previous.get("project_config"):
            entry["project_config"] = previous["project_config"]
        repos.append(entry)
        if not ask.confirm("Add another repository?", default=False):
            break
    mapping["repos"] = repos

    shared = dict(mapping.get("shared") or {})
    previous_url = str(shared.get("url") or f"http://{container}:{DEFAULT_SHARED_PORT}/mcp")
    shared["url"] = ask.text("Shared instance URL the orchestrator profile uses", previous_url)
    shared["project"] = ask.text("Checkout the shared instance indexes (the first repository by default)",
                                 str(shared.get("project") or (repos[0]["path"] if repos else ""))) or None
    if shared["project"] is None:
        shared.pop("project")
    mapping["shared"] = shared

    profiles = dict(mapping.get("profiles") or {})
    known = detected_profiles(home)
    orchestrator = ask.text("Orchestrator profile (reads the shared instance)", str(profiles.get("orchestrator") or config.DEFAULT_PROFILE))
    default_workers = [name for name in known if name != orchestrator] or list(profiles.get("workers") or [])
    workers = _split_names(ask.text("Profiles that run the launcher, comma-separated", ", ".join(default_workers)))
    profiles["orchestrator"] = orchestrator
    profiles["workers"] = workers
    profiles.setdefault("exclude", [])
    mapping["profiles"] = profiles

    dashboard = dict(mapping.get("dashboard") or {})
    dashboard["host"] = ask.text("Docker host interface the dashboard ports are published on", str(dashboard.get("host") or "127.0.0.1"))
    first = ask.text("First dashboard port", str(dashboard.get("first_port") or config.DEFAULT_FIRST_PORT))
    last = ask.text("Last dashboard port", str(dashboard.get("last_port") or config.DEFAULT_LAST_PORT))
    dashboard["first_port"] = int(first) if str(first).isdigit() else int(dashboard.get("first_port") or config.DEFAULT_FIRST_PORT)
    dashboard["last_port"] = int(last) if str(last).isdigit() else int(dashboard.get("last_port") or config.DEFAULT_LAST_PORT)
    mapping["dashboard"] = dashboard
    return mapping


def write(mapping: Mapping, path: Path) -> None:
    path.write_text(HEADER + yaml.safe_dump(dict(mapping), sort_keys=False, width=1000), encoding="utf-8")


def run(seed: Mapping, ask: Ask, home: Path, plugin_dir: Path, out: Callable[[str], None],
        runner: publish.Runner = publish.real_runner) -> dict | None:
    """Ask, write, show; return the mapping written, or None when a question went unanswered."""
    try:
        mapping = questions(seed, ask, home, runner=runner)
    except FlowStopped as exc:
        out(f"Stopped at: {exc}. Nothing was written.")
        return None
    write(mapping, plugin_dir / config.CONFIG_FILE)
    out(f"Wrote {plugin_dir / config.CONFIG_FILE}:")
    out((plugin_dir / config.CONFIG_FILE).read_text(encoding="utf-8").rstrip())
    return mapping


def follow_through(
    settings: config.Settings,
    plugin_dir: Path,
    ask: Ask,
    home: Path,
    out: Callable[[str], None],
    err: Callable[[str], None],
    runner: publish.Runner = publish.real_runner,
    publish_range: bool = False,
    host_root: Path = Path("/"),
    answers: Callable[[str, int, str, float], bool] = publish.endpoint_answers,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> int:
    """After the wiring: bring the sidecar up when it is an image, write the executable path back, wire again."""
    if not settings.image:
        return 0
    if not ask.confirm("Bring the sidecar up now (pulls the image when the host lacks it)?", default=True):
        return 0
    code = bootstrap.up(settings, assume_yes=False, out=out, err=err, runner=runner, publish_range=publish_range,
                        host_root=host_root, answers=answers, sleep=sleep, clock=clock)
    if code != 0:
        return code
    hint = bootstrap.executable_hint(runner, settings)
    if hint and hint != settings.serena_bin:
        mapping = current_mapping(plugin_dir)
        mapping["serena_bin"] = hint
        write(mapping, plugin_dir / config.CONFIG_FILE)
        out(f"Set serena_bin to {hint} in {plugin_dir / config.CONFIG_FILE}; wiring the profiles again.")
        settings = config.load(plugin_dir, home=home)
        return setup.run(settings, plugin_dir, False, out, err, runner=runner, home=home)
    return 0
