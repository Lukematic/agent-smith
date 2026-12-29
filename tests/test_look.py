"""A design question is answered from the project, or sent back once."""

from __future__ import annotations

from pathlib import Path

import pytest

from awino import look


@pytest.fixture
def project(tmp_path: Path) -> Path:
    for name in ("README.md", "docs/limits.md", "topics.py", "data/messages.csv", "billing.py"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("x\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text("x\n", encoding="utf-8")
    return tmp_path


@pytest.mark.parametrize(
    "prompt",
    [
        "how should we do it so the topics dont drift over time",
        "im thinking openai embeddings and then clustering with a min size of 5",
        "thinking of moving it to spark or running it in parallel workers",
        "what is the best way to store these results for the monthly report",
        "I put the design in the notes, does this make sense for our setup",
        "should we use a database or keep the excel file for this",
    ],
)
def test_design_questions_are_recognised(prompt: str) -> None:
    assert look.is_design_question(prompt)


@pytest.mark.parametrize(
    "prompt",
    [
        "make slug() lowercase the text too and run the tests",
        "what does slug.py do and where is it called from",
        "how should I tell my manager that the report will be late",
        "no problem, thanks, that is all I needed for today",
        "whats next",
        "best way?",
    ],
)
def test_other_messages_are_left_alone(prompt: str) -> None:
    assert not look.is_design_question(prompt)


def test_goal_and_limits_come_first_then_the_files_the_message_names(project: Path) -> None:
    files = look.worth_opening(project, "group the messages into topics")
    assert files[:2] == ["README.md", "docs/limits.md"]
    assert set(files[2:]) == {"topics.py", "data/messages.csv"}


ANSWER = {"type": "text", "text": "word " * 200}
ROUTED = {"session_id": "s", "look": ["README.md"]}


def call(name: str, **data: str) -> dict:
    return {"type": "tool_use", "name": name, "input": data}


def test_a_long_answer_with_nothing_opened_goes_back_once() -> None:
    verdict = look.unread({"session_id": "s"}, ROUTED, [ANSWER])
    assert verdict is not None and "README.md" in verdict["reason"]
    assert look.unread({"session_id": "s", "stop_hook_active": True}, ROUTED, [ANSWER]) is None


@pytest.mark.parametrize("name", ["Read", "read", "grep"])
def test_opening_a_file_satisfies_it(name: str) -> None:
    assert look.unread({"session_id": "s"}, ROUTED, [call(name), ANSWER]) is None


def test_listing_names_or_running_awino_is_not_looking() -> None:
    blocks = [call("glob"), call("Bash", command="awino header --prompt x"), ANSWER]
    assert look.unread({"session_id": "s"}, ROUTED, blocks) is not None


def test_a_short_reply_another_session_or_another_question_is_left_alone() -> None:
    short = {"type": "text", "text": "Which matters more, speed or cost?"}
    assert look.unread({"session_id": "s"}, ROUTED, [short]) is None
    assert look.unread({"session_id": "other"}, ROUTED, [ANSWER]) is None
    assert look.unread({"session_id": "s"}, {"session_id": "s", "look": []}, [ANSWER]) is None


def test_files_opened_earlier_count_for_this_chat_only(tmp_path: Path) -> None:
    assert not look.looked_earlier(tmp_path, "s")
    look.note_looked(tmp_path, "s")
    assert look.looked_earlier(tmp_path, "s") and not look.looked_earlier(tmp_path, "t")
