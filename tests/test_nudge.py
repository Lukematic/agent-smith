"""0.11.0: A.W.I.N.O. takes the lead at the right moment, and only then."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from typer.testing import CliRunner

from awino import checkback, cli, nudge, session_log, think

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "bin" / "awino_hook.py"
NOW = datetime.now(UTC)


def _say(state: Path, prompt: str, *, session: str = "s", now: datetime = NOW, **kw):
    """One prompt, in the order the hook does it: pick the hint, then log the turn."""
    found = nudge.pick(
        prompt,
        skill=kw.get("skill"),
        quiz=kw.get("quiz"),
        state_root=state,
        session_id=session,
        now=now,
    )
    session_log.append(state, session, "user_turn", prompt)
    return found


# ── the moments worth speaking up ────────────────────────────────────────────


def test_third_complaint_about_the_same_thing_names_it(tmp_path: Path) -> None:
    assert _say(tmp_path, "the export failed again") is None
    assert _say(tmp_path, "why is the export so slow", session="another-day") is None
    found = _say(tmp_path, "ugh, export still not working", session="today")
    assert found and found.kind == "recurring:export"
    assert '"export"' in found.instruction and "awino-kaizen" in found.instruction


def test_a_pattern_is_seen_in_one_session_after_moving_on(tmp_path: Path) -> None:
    assert _say(tmp_path, "the export failed again") is None
    for text in ("ok now rename the header", "add a footer too", "login is so slow"):
        assert _say(tmp_path, text) is None
    assert _say(tmp_path, "export still broken btw") is None
    _say(tmp_path, "lets do the docs")
    found = _say(tmp_path, "same problem with the export")
    assert found and found.kind == "recurring:export"
    # A second pattern in the same session is still worth saying, once spaced out.
    for text in ("login still slow", "next page", "and the title", "now the css"):
        _say(tmp_path, text)
    second = _say(tmp_path, "login keeps failing")
    assert second and second.kind == "recurring:login"


@pytest.mark.parametrize(
    ("first", "second", "third", "subject"),
    [
        # Word for word from the live session where the hint stayed silent.
        (
            "the export failed on data/jan.json can you get it working",
            "export is broken again now its data/feb.json",
            "ugh the export failed again, data/mar.json this time",
            "export",
        ),
        ("login doesnt work on my phone", "the login crashed", "login is stuck", "login"),
        (
            "invoice came out wrong",
            "the invoice won't load",
            "invoices not working, invoice blank",
            "invoice",
        ),
    ],
)
def test_plain_wording_for_trouble_is_understood(
    tmp_path: Path, first: str, second: str, third: str, subject: str
) -> None:
    for text in (first, "make the heading bigger", second, "add a footer"):
        assert _say(tmp_path, text) is None
    found = _say(tmp_path, third)
    assert found and found.kind == f"recurring:{subject}"


def test_working_on_one_thing_is_not_trouble(tmp_path: Path) -> None:
    for text in (
        "add a column to the export",
        "export should also write json",
        "write a test for the export",
        "rename the export file",
        "explain how the export works",
    ):
        assert _say(tmp_path, text) is None


@pytest.mark.parametrize(
    "prompt",
    [
        "lets rewrite everything in rust",
        "build me a new dashboard for the survey",
        "i want to start over with the parser",
        "replace the existing scheduler with airflow",
    ],
)
def test_reaching_for_new_looks_at_what_exists_first(tmp_path: Path, prompt: str) -> None:
    found = _say(tmp_path, prompt)
    assert found and found.kind == "rebuild"
    assert "what exists" in found.instruction and "Prefer fixing" in found.instruction


def test_unrelated_complaints_are_not_a_pattern(tmp_path: Path) -> None:
    for text in ("the export failed again", "login is so slow", "the chart still not rendering"):
        assert _say(tmp_path, text) is None


def test_pasting_one_message_again_is_not_a_pattern(tmp_path: Path) -> None:
    for _ in range(4):
        assert _say(tmp_path, "the export failed again") is None


def test_going_round_in_circles_gets_a_call_not_more_options(tmp_path: Path) -> None:
    assert _say(tmp_path, "should we use postgres or sqlite") is None
    assert _say(tmp_path, "maybe we should stay with sqlite") is None
    found = _say(tmp_path, "but on the other hand postgres scales", skill="awino-decide")
    assert found and found.kind == "circling" and "make the call" in found.instruction


@pytest.mark.parametrize(
    ("prompt", "kind"),
    [
        ("migrate our users from mysql to postgres", "stakes"),
        ("we go live on friday with the new billing", "stakes"),
        ("drop the old customers table", "stakes"),
        ("i have a meeting with the director tomorrow about the pilot", "audience"),
        ("on thursday i have the demo", "audience"),
    ],
)
def test_one_message_signals(tmp_path: Path, prompt: str, kind: str) -> None:
    found = _say(tmp_path, prompt)
    assert found and found.kind == kind


@pytest.mark.parametrize(
    "prompt",
    [
        "run it again",
        "delete this line",
        "switch to the main branch",
        "what time is it",
        "fix the KeyError in load",
        "add a column to the table",
        "why does the test fail",
        "rename the meeting model to Session",
        "explain how the parser works",
        "no problem, thanks",
        "write the docs for the demo command",
        "delete the history section from the readme",
        "create a new file for the tests",
        "make a new branch",
        "replace the old name with the new one",
        "build the project",
        "rewrite my email to the director",
        "rewrite the intro",
    ],
)
def test_ordinary_messages_get_no_hint(tmp_path: Path, prompt: str) -> None:
    # Said in a session that already holds unrelated friction and one choice.
    _say(tmp_path, "the export failed again")
    _say(tmp_path, "should we ship today")
    assert _say(tmp_path, prompt) is None


# ── staying out of the way ───────────────────────────────────────────────────


@pytest.mark.parametrize("quiz", ["correction", "understand", "mission", "tracker", "plan"])
def test_no_hint_while_another_question_is_open(tmp_path: Path, quiz: str) -> None:
    assert _say(tmp_path, "lets rewrite everything in rust", quiz=quiz) is None


def test_hints_are_spaced_and_shown_once_per_session(tmp_path: Path) -> None:
    assert _say(tmp_path, "lets rewrite everything in rust")
    assert _say(tmp_path, "i have a demo tomorrow") is None  # too soon
    for _ in range(nudge.GAP_TURNS):
        _say(tmp_path, "ok")
    assert _say(tmp_path, "lets rewrite everything in go") is None  # same kind, same session
    assert _say(tmp_path, "i have a demo tomorrow")  # a different kind is still welcome


def test_a_kind_that_keeps_being_ignored_rests_then_returns(tmp_path: Path) -> None:
    for n in range(nudge.IGNORED_LIMIT):
        assert _say(tmp_path, "i have a demo tomorrow", session=f"s{n}")
        _say(tmp_path, "rename the variable", session=f"s{n}")
    assert _say(tmp_path, "i have a demo tomorrow", session="later") is None
    after = NOW + timedelta(days=nudge.REST_DAYS)
    assert _say(tmp_path, "i have a demo tomorrow", session="after", now=after)


def test_a_welcome_hint_never_rests(tmp_path: Path) -> None:
    for n in range(nudge.IGNORED_LIMIT + 2):
        assert _say(tmp_path, "i have a demo tomorrow", session=f"s{n}")
        _say(tmp_path, "yes please", session=f"s{n}")


def test_stop_the_hints_means_stop(tmp_path: Path) -> None:
    found = _say(tmp_path, "please stop the hints")
    assert found and found.kind == "off"
    assert _say(tmp_path, "lets rewrite everything in rust", session="new") is None
    nudge.set_off(tmp_path, False)
    assert _say(tmp_path, "lets rewrite everything in rust", session="newer")


# ── looking back ─────────────────────────────────────────────────────────────


def test_a_decision_comes_back_on_its_day_and_not_before(tmp_path: Path) -> None:
    item = checkback.add(tmp_path, "decision", "stay on sqlite", "no lock errors", "2w")
    assert _say(tmp_path, "hello there") is None
    found = _say(tmp_path, "hello there", session="then", now=NOW + timedelta(days=15))
    assert found and "stay on sqlite" in found.instruction and item.id in found.instruction
    checkback.close(tmp_path, item.id, "right", "none in two weeks")
    assert _say(tmp_path, "hi", session="done", now=NOW + timedelta(days=16)) is None
    assert checkback.score(checkback.load(tmp_path)) == "1 of 1 came out as expected"


def test_a_shown_checkback_does_not_block_other_hints(tmp_path: Path) -> None:
    checkback.add(tmp_path, "decision", "a", "b", "1d", today=date.today() - timedelta(days=5))
    assert _say(tmp_path, "hello").kind.startswith("checkback:")
    for _ in range(nudge.GAP_TURNS):
        _say(tmp_path, "ok")
    assert _say(tmp_path, "i have a demo tomorrow").kind == "audience"


def test_a_damaged_store_is_refused_not_overwritten(tmp_path: Path) -> None:
    (tmp_path / checkback.STORE).write_text("{oops", encoding="utf-8")
    with pytest.raises(checkback.CheckbackError):
        checkback.add(tmp_path, "decision", "a", "b", "1w")
    assert (tmp_path / checkback.STORE).read_text(encoding="utf-8") == "{oops"


def test_commands_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.setenv("AWINO_PROJECT", str(tmp_path))
    monkeypatch.chdir(tmp_path)

    def run(*args: str) -> tuple[int, str]:
        result = CliRunner().invoke(cli.app, list(args))
        return result.exit_code, result.output

    code, out = run("checkback", "add", "ship weekly", "--expect", "fewer hotfixes", "--in", "1w")
    assert code == 0 and "SAVED  c1" in out
    assert run("checkback", "add", "x", "--expect", "y", "--in", "soon")[0] == 2
    assert run("checkback", "close", "c1", "--verdict", "right", "--result", "two fewer")[0] == 0
    assert run("checkback", "close", "c1", "--verdict", "right", "--result", "again")[0] == 2
    assert "1 of 1" in run("checkback", "list")[1]
    assert "NUDGES  off" in run("nudge", "off")[1]
    assert "NUDGES  on" in run("nudge", "on")[1]


# ── through the real hook ────────────────────────────────────────────────────


def _hook(project: Path, prompt: str) -> str:
    result = subprocess.run(
        [sys.executable, str(SCRIPT), "prompt"],
        input=json.dumps({"session_id": "s", "prompt": prompt}),
        cwd=project,
        env={**os.environ, "AWINO_PROJECT": str(project)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)["hookSpecificOutput"]["additionalContext"]


def test_the_hook_delivers_the_hint_once_with_no_second_question(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()
    assert "TAKE THE LEAD" not in _hook(tmp_path, "the export failed again")
    assert "TAKE THE LEAD" not in _hook(tmp_path, "why is the export so slow")
    third = _hook(tmp_path, "export still not working")
    assert "TAKE THE LEAD" in third and '"export"' in third
    assert "QUESTION DUE" not in third
    assert "TAKE THE LEAD" not in _hook(tmp_path, "export still not working, any idea")


def test_hosts_without_hooks_get_the_same_hint_from_the_header(tmp_path: Path) -> None:
    (tmp_path / ".git").mkdir()

    def header(prompt: str) -> list[str]:
        result = subprocess.run(
            [sys.executable, "-m", "awino.cli", "header", "--prompt", prompt],
            cwd=tmp_path,
            env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(tmp_path)},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        assert result.returncode == 0, result.stderr
        return result.stdout.splitlines()

    assert len(header("the export failed again")) == 1
    assert len(header("why is the export so slow")) == 1
    lines = header("export still not working")
    assert lines[0].startswith("[A.W.I.N.O. |")
    assert lines[1].startswith("TAKE THE LEAD:") and '"export"' in lines[1]


@pytest.mark.parametrize("harness", ["KILO", "CLINE", "CODEX", "CURSOR", "COPILOT", "CLAUDE"])
def test_every_tool_is_told_to_look_first_and_act_on_hints(harness: str) -> None:
    from awino.harness import Harness, _persona_for

    text = _persona_for(Harness[harness], ROOT / "agents" / "awino.md")
    assert "Understand what exists before building anything new" in text
    assert "TAKE THE LEAD" in text and "awino header --prompt" in text


# ── the two new ways of thinking ─────────────────────────────────────────────


def test_inversion_and_second_order_check_the_work() -> None:
    good = (
        "## Guaranteed failure\n1. Nobody owns it\n2. No backup\n3. Friday night\n"
        "## Already true\nNobody owns it: the page is blank.\n## Avoid these\nName an owner first.\n"
    )
    assert think.validate("inversion", good) == []
    assert think.validate("inversion", good.replace("3. Friday night\n", ""))
    later = (
        "## First result\nReports arrive daily.\n## And then what\n1. People stop asking\n"
        "2. Errors go unnoticed longer\n## Still worth it\nYes, with a weekly spot check.\n"
    )
    assert think.validate("second-order", later) == []
    assert think.validate("second-order", later.replace("2. Errors go unnoticed longer\n", ""))
