"""The human says a rule once (0.14.0).

Before this, corrections stayed in the chat they were made in, and ``awino
remember`` printed REMEMBERED for rules no model was ever shown."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import onboarding, rules

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    home = tmp_path / "home"
    root = tmp_path / "my project"
    (root / ".git").mkdir(parents=True)
    home.mkdir()
    monkeypatch.setattr(rules, "user_config_dir", lambda: home / ".awino")
    return root


def hook(project: Path, event: str, session: str = "s", **payload: object) -> str:
    env = {k: v for k, v in os.environ.items() if not k.startswith("AWINO")}
    home = str(project.parent / "home")
    env |= {"AWINO_PROJECT": str(project), "HOME": home, "USERPROFILE": home}
    result = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "awino_hook.py"), event],
        input=json.dumps({"session_id": session, **payload}),
        env=env,
        cwd=project,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    )
    return result.stdout


@pytest.mark.parametrize(
    ("message", "rule"),
    [
        ("no, I said never touch the config file", "never touch the config file"),
        ("use short bullets from now on", "use short bullets"),
        ("ok fix the header and always run the tests", "always run the tests"),
        ("I told you not to use tabs", "do not use tabs"),
        ("don\u2019t ever change main.py", "don't ever change main.py"),
        ("stop asking me to confirm", "stop asking me to confirm"),
        ("remember to use the blue logo", "use the blue logo"),
    ],
)
def test_a_rule_in_plain_words_is_recognized(message: str, rule: str) -> None:
    assert rules.stated(message) == [rule]


@pytest.mark.parametrize(
    "message",
    [
        "it always crashes on startup",
        "never mind",
        "the export never works for me",
        "always the same error again",
        "should I always use tabs?",
        "don't touch the header for now",
        "I said the export, not the import",
        "remember when we did the sql thing",
        "from now on the token is abc",
        "you never listen",
        "```\nnever edit this\n```",
        "Never a.\nNever do b.\nAlways do c.\nAlways do d.\nNever do e.",  # a pasted document
        "x " * 800 + "\nalways use tabs",
    ],
)
def test_ordinary_talk_is_not_saved(message: str) -> None:
    assert rules.stated(message) == []


def test_a_rule_reaches_every_message_of_a_new_chat(project: Path) -> None:
    first = hook(project, "prompt", "one", prompt="from now on answer in short bullets")
    assert "JUST SAVED as a standing rule: answer in short bullets" in first
    assert "nothing for you to run" in first  # it once said the rule might not be kept
    assert "answer in short bullets" in hook(project, "session-start", "two")
    later = hook(project, "prompt", "two", prompt="update the report")
    assert "1. answer in short bullets" in later and "JUST SAVED" not in later


def test_saving_a_rule_does_not_confirm_the_project(project: Path) -> None:
    rules.add(project, "never edit settings.cfg")
    intent = onboarding.load(project)
    assert intent is not None and intent.source != "confirmed" and not intent.confirmed_at


def test_rules_are_not_repeated_and_can_be_dropped(project: Path) -> None:
    assert rules.add(project, "Never use tabs")
    assert not rules.add(project, "never use tabs.")
    assert rules.add(project, "answer in bullets", everywhere=True)
    assert [r.everywhere for r in rules.load(project)] == [False, True]
    assert rules.forget(project, "use") is not None
    assert rules.forget(project, "9") is None
    assert rules.forget(project, "1") == rules.Rule("answer in bullets", everywhere=True)
    assert rules.load(project) == []


def test_a_rule_for_every_project_follows_the_human(project: Path, tmp_path: Path) -> None:
    rules.capture(project, "never use em dashes in any of my projects")
    other = tmp_path / "other"
    other.mkdir()
    assert [r.text for r in rules.load(other)] == ["never use em dashes in any of my projects"]


@pytest.mark.parametrize(
    ("rule", "paths"),
    [
        ("never edit settings.cfg", ["settings.cfg"]),
        ("never touch .env or secrets/", [".env", "secrets/"]),
        ("do not modify *.lock files", ["*.lock"]),
        ("never touch C:\\data\\raw", ["C:/data/raw"]),
        ("never touch settings.cfg unless I say so", []),  # needs judgement
        ("never change foo.py's api", []),
        ("never change foo.py imports", []),
        ("never use tabs", []),
    ],
)
def test_only_a_plain_ban_on_a_path_is_enforced(rule: str, paths: list[str]) -> None:
    assert rules.protected(rule) == paths


@pytest.mark.parametrize(
    ("tool", "data", "blocked"),
    [
        ("Edit", {"file_path": "settings.cfg"}, True),
        ("Write", {"file_path": "conf/settings.cfg"}, True),
        ("MultiEdit", {"edits": [{"file_path": "settings.cfg"}]}, True),
        ("Edit", {"file_path": "legacy/deep/a.py"}, True),
        ("Edit", {"file_path": "app.py"}, False),
        ("Edit", {"file_path": "my_settings.cfg"}, False),
        ("Bash", {"command": "sed -i s/a/b/ settings.cfg"}, True),
        ("Bash", {"command": "echo x > settings.cfg"}, True),
        ("Bash", {"command": "rm -f settings.cfg"}, True),
        ("Bash", {"command": "cat settings.cfg > copy.txt"}, False),
        ("Bash", {"command": "cp settings.cfg backup.cfg"}, False),
        ("Bash", {"command": "Set-Content -Path conf\\settings.cfg -Value 1"}, True),
        ("PowerShell", {"command": "Remove-Item settings.cfg"}, True),
        ("PowerShell", {"command": "Get-Content settings.cfg"}, False),
        ("Read", {"file_path": "settings.cfg"}, False),
    ],
)
def test_the_guard_blocks_writes_not_reads(
    project: Path, tool: str, data: dict, blocked: bool
) -> None:
    rules.add(project, "never touch settings.cfg or legacy/")
    decision = rules.edit_decision({"tool_name": tool, "tool_input": data}, project)
    assert (decision is not None) is blocked


def test_the_agent_cannot_edit_the_hooks_that_check_it(project: Path) -> None:
    def edit(path: str) -> dict | None:
        call = {"tool_name": "Edit", "tool_input": {"file_path": path}}
        return rules.edit_decision(call, project)

    refused = edit(str(project / ".kilo" / "plugin" / "awino.js"))
    assert refused is not None and "own hook file" in json.dumps(refused)
    assert edit("src/plugin/awino.js") is None and edit("app.js") is None


def test_the_edit_hook_refuses_in_the_humans_words(project: Path) -> None:
    hook(project, "prompt", prompt="never touch settings.cfg")
    call = {"tool_name": "Edit", "tool_input": {"file_path": str(project / "settings.cfg")}}
    reply = json.loads(hook(project, "pre-tool", "new chat", **call))["hookSpecificOutput"]
    assert reply["permissionDecision"] == "deny"
    assert '"never touch settings.cfg"' in reply["permissionDecisionReason"]


def test_hosts_without_hooks_get_a_rules_file(project: Path) -> None:
    (project / ".cursor" / "rules").mkdir(parents=True)
    (project / ".cursor" / "rules" / "awino.mdc").write_text("x", encoding="utf-8")
    rules.add(project, "answer in bullets")
    written = project / ".cursor" / "rules" / "awino-rules.mdc"
    assert "- answer in bullets" in written.read_text(encoding="utf-8")
    assert not (project / ".github").exists()  # never adds a host
    rules.forget(project, "1")
    assert not written.exists()
