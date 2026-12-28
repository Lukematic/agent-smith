"""0.10.0: hooks fire on a bare machine, never die silently, and stay out of the way.

Each case is something that went wrong for real: hooks that waited on a package
download and died, "no visualize skill needed" on every reply, and a brainstorm
that was answered with project-setup questions."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from awino import focus, header, hookguard, stop_guard
from awino.enforce import Gate, Ledger, TaskClass
from awino.project_guard import command_segments
from awino.skill_catalog import SkillCatalog

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin" / "awino_hook.py"
SH = shutil.which("sh")
needs_sh = pytest.mark.skipif(SH is None, reason="needs a POSIX sh for bin/awino")
EVENTS = ("session-start", "prompt", "pre-tool", "stop")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    (root / "src").mkdir()
    return root


@pytest.fixture
def catalog(tmp_path: Path) -> SkillCatalog:
    return SkillCatalog(tmp_path / "p", tmp_path / "g", ROOT / "skills")


def _fire(
    event: str, payload: dict, project: Path, *command: str, **env: str
) -> subprocess.CompletedProcess[str]:
    clean = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHON", "AWINO"))}
    return subprocess.run(
        [*(command or (sys.executable, "-I", str(SCRIPT))), event],
        input=json.dumps(payload),
        cwd=project,
        env={**clean, "AWINO_PROJECT": str(project), **env},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _path_with_python(folder: Path) -> str:
    """A PATH holding ``python3`` in ``folder`` plus the basic shell tools.

    A script, not a symlink: a Windows venv Python cannot start from elsewhere."""
    python = folder / "python3"
    python.write_bytes(f'#!/bin/sh\nexec "{Path(sys.executable).as_posix()}" "$@"\n'.encode())
    python.chmod(0o755)
    tools = {str(Path(p).parent) for p in (shutil.which("tr"), shutil.which("sleep")) if p}
    return os.pathsep.join([str(folder), *sorted(tools)])


# ── it fires with nothing installed ──────────────────────────────────────────


@pytest.mark.parametrize("event", EVENTS)
def test_hooks_run_with_no_packages_installed(project: Path, event: str) -> None:
    # -S drops site-packages: this Python has the standard library and nothing else.
    (project / ".awino").mkdir()
    (project / ".awino" / "project.yaml").write_text(
        "mission: Make surveys easy to read\nsource: confirmed\nconfirmed_at: '2026-01-01'\n",
        encoding="utf-8",
    )
    result = _fire(
        event,
        {"session_id": "s", "prompt": "hello there", "tool_name": "Bash", "tool_input": {}},
        project,
        *(sys.executable, "-I", "-S", str(SCRIPT)),
    )
    assert result.returncode == 0, result.stderr
    assert "DEGRADED" not in result.stdout, result.stdout
    if event in {"session-start", "prompt"}:
        assert "Make surveys easy to read" in result.stdout


@needs_sh
def test_the_launcher_never_waits_on_uv_for_a_hook(project: Path, tmp_path: Path) -> None:
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "uv").write_bytes(b'#!/bin/sh\necho called >> "$UV_LOG"\nsleep 30\nexit 2\n')
    (fake / "uv").chmod(0o755)
    path = _path_with_python(fake)
    log = tmp_path / "uv.log"
    result = _fire(
        "prompt",
        {"session_id": "s", "prompt": "hi"},
        project,
        *(SH or "sh", str(ROOT / "bin" / "awino"), "hook"),
        PATH=path,
        UV_LOG=str(log),
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["hookSpecificOutput"]["hookEventName"] == "UserPromptSubmit"
    assert not log.exists()


@needs_sh
def test_no_python_is_announced_not_hidden(project: Path, tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.mkdir()
    plugin = tmp_path / "plugin"
    (plugin / "bin").mkdir(parents=True)
    shutil.copy2(ROOT / "bin" / "awino", plugin / "bin" / "awino")
    for event in ("session-start", "prompt"):
        result = _fire(
            event,
            {},
            project,
            *(SH or "sh", str(plugin / "bin" / "awino"), "hook"),
            PATH=str(empty),
            HOME=str(empty),
        )
        assert result.returncode == 0
        assert "AWINO DEGRADED: no Python 3.11" in result.stdout


@needs_sh
def test_a_hook_uses_the_sessions_project_not_the_current_folder(project: Path) -> None:
    result = _fire(
        "session-start",
        {"session_id": "s"},
        project / "src",
        *(SH or "sh", str(ROOT / "bin" / "awino"), "hook"),
        AWINO_PROJECT="",
        CLAUDE_PROJECT_DIR=str(project),
    )
    assert result.returncode == 0, result.stderr
    assert (project / ".awino" / hookguard.HEARTBEAT).is_file()


# ── it never dies silently ───────────────────────────────────────────────────


@pytest.mark.parametrize("event", EVENTS)
def test_a_broken_project_file_is_loud_and_does_not_block(project: Path, event: str) -> None:
    (project / ".awino").mkdir()
    (project / ".awino" / "project.yaml").write_text("mission: [unclosed\n", encoding="utf-8")
    result = _fire(event, {"session_id": "s", "prompt": "hi", "tool_name": "Bash"}, project)
    assert result.returncode == 0, result.stderr
    assert "AWINO DEGRADED" in result.stdout
    if event != "session-start":
        assert set(json.loads(result.stdout)) == {"systemMessage"}
    assert "Traceback" in (project / ".awino" / hookguard.ERROR_LOG).read_text(encoding="utf-8")
    assert hookguard.heartbeats(project / ".awino")[-1]["outcome"] == "degraded"


@needs_sh
def test_a_dead_venv_falls_through_to_another_python(project: Path, tmp_path: Path) -> None:
    plugin = tmp_path / "plug in"
    shutil.copytree(ROOT / "bin", plugin / "bin")
    shutil.copytree(ROOT / "src", plugin / "src", ignore=shutil.ignore_patterns("__pycache__"))
    dead = plugin / ".venv" / "bin" / "python"
    dead.parent.mkdir(parents=True)
    dead.write_bytes(b"#!/bin/sh\nexit 103\n")  # what a venv does once its base Python is gone
    dead.chmod(0o755)
    fake = tmp_path / "bin"
    fake.mkdir()
    path = _path_with_python(fake)
    command = (SH or "sh", str(plugin / "bin" / "awino"), "hook")
    result = _fire("prompt", {"prompt": "hi"}, project, *command, PATH=path)
    assert result.returncode == 0, result.stderr
    assert "additionalContext" in result.stdout


def test_curly_quotes_on_a_windows_code_page_do_not_lose_the_prompt(project: Path) -> None:
    result = _fire(
        "prompt",
        {"session_id": "s", "prompt": "fix the \u201cKeyError\u201d in load"},
        project,
        *(sys.executable, str(SCRIPT)),
        PYTHONIOENCODING="cp1252",
    )
    assert "awino-debug" in result.stdout, result.stdout


def test_unreadable_host_json_is_reported(project: Path) -> None:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "prompt"],
        input="{nope",
        cwd=project,
        env={**os.environ, "AWINO_PROJECT": str(project)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0
    assert "AWINO DEGRADED" in json.loads(result.stdout)["systemMessage"]


def test_every_call_leaves_a_heartbeat(project: Path) -> None:
    for event in EVENTS:
        _fire(event, {"session_id": "s", "prompt": "hi"}, project)
    beats = hookguard.heartbeats(project / ".awino")
    assert [b["event"] for b in beats] == list(EVENTS)
    assert {b["outcome"] for b in beats} == {"ok"}


def test_context_stays_under_the_hosts_limit() -> None:
    reply = json.loads(hookguard.context_reply("x" * 50_000))
    assert len(reply["hookSpecificOutput"]["additionalContext"]) <= hookguard.CONTEXT_BUDGET


# ── it reads the situation and stays quiet ───────────────────────────────────


@pytest.mark.parametrize(
    "text",
    [
        "can we talk about the project",
        "lets talk through this before we do anything",
        "the plot of this data looks wrong to me",
        "we don't need to visualize anything just focus",
        "whats in the deck folder",
        "the graph database is slow",
        "don't make a chart, just tell me",
        "stop making slides",
        "update the chart version in helm",
    ],
)
def test_mentioning_a_picture_is_not_asking_for_one(
    project: Path, catalog: SkillCatalog, text: str
) -> None:
    facts = header.facts(project / ".awino", project, prompt=text, catalog=catalog)
    assert facts.skill != "awino-visualize", facts
    assert "visualize" not in "\n".join(header.guidance(facts))


@pytest.mark.parametrize(
    "text", ["make me a diagram of the pipeline", "draw the architecture", "turn this into slides"]
)
def test_asking_for_a_picture_still_hints(project: Path, catalog: SkillCatalog, text: str) -> None:
    facts = header.facts(project / ".awino", project, prompt=text, catalog=catalog)
    assert facts.skill == "awino-visualize", facts


@pytest.mark.parametrize(
    "text",
    [
        "my sponsor keeps geting confused by the results, lets brainstrom it",
        "lets have a brain nic about the intake process",
        "simplify this problem for me and break it down",
        "im stuck and i dont really know what the problem is",
        "help me think through why nobody uses this tool",
    ],
)
def test_working_something_out_is_recognised_typos_and_all(
    project: Path, catalog: SkillCatalog, text: str
) -> None:
    facts = header.facts(project / ".awino", project, prompt=text, catalog=catalog)
    assert facts.skill == "awino-brain", facts
    # The due question is about their problem, not about setting up A.W.I.N.O.
    current = focus.gather(project / ".awino", project)
    quiz = focus.due(text, facts.mode, current, focus.FocusState("s"))
    assert quiz is not None and quiz.trigger == "problem", quiz


@pytest.mark.parametrize("trigger", ["problem", "correction", "cadence", "mission", "tracker"])
def test_only_a_waiting_brief_holds_the_turn_for_a_question(trigger: str) -> None:
    routed = {"session_id": "s", "skills": [], "mode": "brain"}
    quiz = {"trigger": trigger, "instruction": "ask"}
    said = [_say("It breaks in three places.")]
    assert stop_guard.decide({"session_id": "s"}, {**routed, "quiz": quiz}, said) is None
    quiz = {"trigger": "understand", "instruction": "ask"}
    assert stop_guard.decide({"session_id": "s"}, {**routed, "quiz": quiz}, said) is not None


def test_a_bold_closing_question_counts_even_with_a_note_after_it() -> None:
    said = [_say("Three parts.\n\n**What did they say last time?** Rough words are fine.")]
    assert stop_guard.question_asked(said) == "What did they say last time?"


def test_the_header_claims_only_a_skill_that_was_loaded(
    project: Path, catalog: SkillCatalog
) -> None:
    text = "draw the architecture"
    line = header.render(project / ".awino", project, prompt=text, catalog=catalog)
    assert "skill:" not in line


# ── finished means finished ──────────────────────────────────────────────────

EDIT = {"type": "tool_use", "name": "Edit", "input": {"file_path": "src/a.py"}}


def _say(text: str) -> dict:
    return {"type": "text", "text": text}


def test_unproven_work_goes_back_and_names_what_is_missing(project: Path) -> None:
    Ledger(project / ".awino").open(TaskClass.CODE_CHANGE, "add a retry")
    verdict = stop_guard.unfinished(
        {"session_id": "s"}, project / ".awino", [EDIT, _say("All done.")]
    )
    assert verdict is not None and verdict["decision"] == "block"
    assert "add a retry" in verdict["reason"]
    assert "awino gate record tested --cmd" in verdict["reason"]


@pytest.mark.parametrize(
    "blocks",
    [
        [_say("Here is how I see the problem.")],
        [EDIT, _say("Which parser do you want to keep?")],
        [EDIT, _say("It works.\n\nIs the - 1 intentional? If not, I'll remove it.")],
        [_say("Done.")],
    ],
)
def test_talking_and_asking_are_never_interrupted(project: Path, blocks: list[dict]) -> None:
    Ledger(project / ".awino").open(TaskClass.CODE_CHANGE, "add a retry")
    assert stop_guard.unfinished({"session_id": "s"}, project / ".awino", blocks) is None


@pytest.mark.parametrize(
    "blocks",
    [
        [EDIT, _say("Done. See https://example.com/x?q=1")],
        [
            {"type": "tool_use", "name": "Bash", "input": {"command": "cd ~/harness-awino && ls"}},
            _say("Fixed and done."),
        ],
    ],
)
def test_a_link_or_a_folder_name_does_not_dodge_the_check(
    project: Path, blocks: list[dict]
) -> None:
    Ledger(project / ".awino").open(TaskClass.CODE_CHANGE, "add a retry")
    assert stop_guard.unfinished({"session_id": "s"}, project / ".awino", blocks) is not None


@pytest.mark.parametrize("text", ["No problem, thanks!", "Actually that's great", "nope all good"])
def test_pleasantries_are_not_corrections(text: str) -> None:
    assert not focus.is_correction(text)


def test_a_comment_does_not_hide_the_next_command() -> None:
    assert command_segments("echo hi # don't\ngit commit -m 'a # b'") == [
        ["echo", "hi"],
        ["git", "commit", "-m", "a # b"],
    ]


def test_the_finish_check_cannot_trap_a_session(project: Path) -> None:
    state = project / ".awino"
    ledger = Ledger(state)
    run = ledger.open(TaskClass.CODE_CHANGE, "add a retry")
    work = [EDIT, _say("Done.")]
    assert stop_guard.unfinished({"stop_hook_active": True}, state, work) is None
    results = [stop_guard.unfinished({"session_id": "s"}, state, work) for _ in range(5)]
    assert sum(r is not None for r in results) == stop_guard.MAX_FINISH_BLOCKS
    assert stop_guard.unfinished({"session_id": "new"}, state, work) is not None
    ledger.pause(run.run_id, "J", "lunch")
    assert stop_guard.unfinished({"session_id": "other"}, state, work) is None


def test_proven_work_is_let_through(project: Path) -> None:
    state = project / ".awino"
    ledger = Ledger(state)
    run = ledger.open(TaskClass.RESEARCH, "why surveys confuse")
    ledger.attest(run.run_id, Gate.RESEARCHED, "read all three surveys")
    assert stop_guard.unfinished({"session_id": "s"}, state, [EDIT, _say("Done.")]) is None


def test_the_bugfix_lock_needs_no_project_setup(project: Path) -> None:
    Ledger(project / ".awino").open(TaskClass.BUGFIX, "wrong totals")
    edit = {"tool_name": "Edit", "tool_input": {"file_path": str(project / "src" / "a.py")}}
    out = json.loads(_fire("pre-tool", edit, project).stdout)
    assert out["hookSpecificOutput"]["permissionDecision"] == "deny"
    test_file = {"tool_name": "Edit", "tool_input": {"file_path": str(project / "tests" / "t.py")}}
    assert _fire("pre-tool", test_file, project).stdout == ""
