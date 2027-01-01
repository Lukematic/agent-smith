"""The coding principles: the right line per request, and a check on what was written."""

from __future__ import annotations

from pathlib import Path

import pytest

from awino import coding, focus, header
from awino.enforce import Ledger, TaskClass


@pytest.mark.parametrize(
    ("prompt", "kind"),
    [
        ("add a function export_csv(orders, path) to orders.py", "build"),
        ("we dropped the vip thing in the summary, students get 15% instead", "change"),
        ("rename it to problems_per_day and count warnings too", "change"),
        ("this file is spaghetti, clean it up", "cleanup"),
        ("whats next", None),
        ("what does report.py do", None),
        ("should I tell my manager about the delay", None),
    ],
)
def test_a_request_gets_only_the_line_it_needs(prompt: str, kind: str | None) -> None:
    assert coding.guidance(prompt) == (coding._LINES[kind] if kind else None)


def edit(path: Path, new: str, old: str = "") -> dict:
    data = {"file_path": str(path), "old_string": old, "new_string": new}
    return {"type": "tool_use", "name": "Edit", "input": data}


def check(tmp_path: Path, *blocks: dict, **payload) -> str | None:
    return coding.messy({"session_id": "s", **payload}, list(blocks), tmp_path, tmp_path)


@pytest.mark.parametrize(
    ("code", "said"),
    [
        ("def a():\n    # TODO: implement this\n    return 1\n", "unfinished"),
        ("def a():\n    raise NotImplementedError\n", "unfinished"),
        ("try:\n    go()\nexcept Exception:\n    pass\n", "hides errors"),
    ],
)
def test_code_that_is_not_finished_goes_back(code: str, said: str, tmp_path: Path) -> None:
    assert said in (check(tmp_path, edit(tmp_path / "a.py", code)) or "")
    assert check(tmp_path, edit(tmp_path / "a.py", code), stop_hook_active=True) is None


def test_what_was_there_before_is_not_blamed(tmp_path: Path) -> None:
    old = "# TODO: later\nx = 1\n"
    assert check(tmp_path, edit(tmp_path / "a.py", "# TODO: later\nx = 2\n", old)) is None
    assert check(tmp_path, edit(tmp_path / "notes.md", "TODO: buy milk")) is None


DEEP = (
    "def f(a):\n    for x in a:\n        if x:\n            if x > 1:\n                return x\n"
)
CHAIN = "def f(a):\n    if a == 1:\n        return 1\n    elif a == 2:\n        return 2\n    elif a == 3:\n        return 3\n"


def test_only_real_nesting_counts(tmp_path: Path) -> None:
    path = tmp_path / "a.py"
    path.write_text(DEEP, encoding="utf-8")
    assert "f() in a.py nests too deep" in (check(tmp_path, edit(path, DEEP)) or "")
    path.write_text(CHAIN, encoding="utf-8")
    assert check(tmp_path, edit(path, CHAIN)) is None


def test_a_file_that_only_grows_is_sent_back_on_the_third_turn(tmp_path: Path) -> None:
    grow = edit(tmp_path / "a.py", "a = 1\nb = 2\n", "a = 1\n")
    assert check(tmp_path, grow) is None and check(tmp_path, grow) is None
    assert "only grown" in (check(tmp_path, grow) or "")
    assert check(tmp_path, grow) is None  # said once, then the count starts again


def test_replacing_code_resets_the_count(tmp_path: Path) -> None:
    grow = edit(tmp_path / "a.py", "a = 1\nb = 2\n", "a = 1\n")
    check(tmp_path, grow), check(tmp_path, grow)
    assert check(tmp_path, edit(tmp_path / "a.py", "a = 3\n", "a = 1\n")) is None
    assert check(tmp_path, grow) is None


def test_editing_inside_a_messy_function_counts_but_its_neighbour_does_not(tmp_path: Path) -> None:
    path = tmp_path / "a.py"
    path.write_text(DEEP + "\n\ndef clean(a):\n    return a + 1\n", encoding="utf-8")
    assert "f() in a.py" in (check(tmp_path, edit(path, "if x > 1:", "if x > 2:")) or "")
    assert check(tmp_path, edit(path, "return a + 1", "return a + 2")) is None


def test_a_paused_run_is_not_shown_as_current_work(tmp_path: Path) -> None:
    ledger = Ledger(tmp_path)
    run = ledger.open(TaskClass.CODE_CHANGE, "an old job")
    assert focus.gather(tmp_path, tmp_path).run_id == run.run_id
    assert header.facts(tmp_path, tmp_path).run == run.run_id
    ledger.pause(run.run_id, "the human", "not now")
    assert focus.gather(tmp_path, tmp_path).run_id == ""
    assert header.facts(tmp_path, tmp_path).run == "none"
