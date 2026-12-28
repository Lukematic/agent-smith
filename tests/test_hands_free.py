"""What A.W.I.N.O. does on its own, with no command typed (0.12.0).

Live A/B runs showed the agent never opens a run or loads a skill by itself, so
anything that waited for one never happened. These checks need neither."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import focus, stop_guard

ROOT = Path(__file__).resolve().parents[1]


def _edit(path: str = "src/a.py") -> dict:
    return {"type": "tool_use", "name": "Edit", "input": {"file_path": path}}


def _bash(command: str) -> dict:
    return {"type": "tool_use", "name": "Bash", "input": {"command": command}}


@pytest.fixture
def project(tmp_path: Path) -> Path:
    (tmp_path / ".git").mkdir()
    (tmp_path / "Makefile").write_text("test:\n\tpytest -q\n", encoding="utf-8")
    return tmp_path


def test_code_changed_and_never_run_goes_back_with_the_projects_own_command(project: Path) -> None:
    verdict = stop_guard.unchecked({}, [_bash("pytest -q"), _edit()], project)
    assert verdict and verdict["decision"] == "block"
    assert "a.py" in verdict["reason"] and "`make test`" in verdict["reason"]


@pytest.mark.parametrize(
    "after",
    [
        "make test",
        "cat a.py; python3 -m pytest -q tests/test_a.py 2>&1 | tail -5",
        "npm test",
        "npm run test:unit",
        "cargo test",
        "go test ./...",
        "uv run pytest",
    ],
)
def test_running_the_tests_afterwards_is_enough(project: Path, after: str) -> None:
    assert stop_guard.unchecked({}, [_edit(), _bash(after)], project) is None


@pytest.mark.parametrize(
    "after",
    [
        "cat a.py 2>&1",
        "git status && ls -la",
        # Live: this printed 62, was reported as "the check passes", and the
        # project's own test was failing.
        'python3 -c "from net import config; print(config.MAX_RETRIES)"',
    ],
)
def test_a_look_or_a_one_liner_is_not_the_projects_tests(project: Path, after: str) -> None:
    assert stop_guard.unchecked({}, [_edit(), _bash(after)], project) is not None


@pytest.mark.parametrize(
    "command",
    [
        "sed -i 's/3/5/' net/config.py",
        "cat > net/config.py <<'E'\nMAX = 5\nE",
        "echo 'MAX = 5' >> net/config.py",
        "python3 - <<'E'\nPath('net/config.py').write_text('MAX = 5')\nE",
    ],
)
def test_an_edit_through_the_shell_counts(project: Path, command: str) -> None:
    verdict = stop_guard.unchecked({}, [_bash("pytest"), _bash(command)], project)
    assert verdict and "config.py" in verdict["reason"]
    assert stop_guard.unchecked({}, [_bash(command + "\npytest -q")], project) is None


@pytest.mark.parametrize("command", ["python3 a.py > out.txt", "cat a.py", "git diff > a.patch"])
def test_other_shell_commands_are_not_edits(project: Path, command: str) -> None:
    assert stop_guard.unchecked({}, [_bash(command)], project) is None


def test_it_stays_out_of_the_way(project: Path, tmp_path_factory) -> None:
    assert stop_guard.unchecked({"stop_hook_active": True}, [_edit()], project) is None
    assert stop_guard.unchecked({}, [_edit("README.md")], project) is None
    assert stop_guard.unchecked({}, [_bash("ls")], project) is None
    bare = tmp_path_factory.mktemp("bare")  # no tests: nothing to ask for
    assert stop_guard.unchecked({}, [_edit()], bare) is None


def test_the_stop_hook_does_it_end_to_end(project: Path) -> None:
    entries = [
        {"type": "user", "message": {"role": "user", "content": "add a retry"}},
        {"type": "assistant", "message": {"content": [_edit(), {"type": "text", "text": "Done."}]}},
    ]
    transcript = project / "t.jsonl"
    transcript.write_text("\n".join(json.dumps(e) for e in entries), encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-m", "awino.cli", "hook", "stop"],
        cwd=project,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(project)},
        input=json.dumps({"session_id": "s", "transcript_path": str(transcript)}),
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )
    assert json.loads(result.stdout)["decision"] == "block", result.stderr


def test_the_projects_own_checklist_is_in_front_of_every_reply(project: Path) -> None:
    (project / "TODO.md").write_text(
        "- [x] old\n- [ ] fix slug\n* [ ] add tags\n", encoding="utf-8"
    )
    text = "\n".join(focus.block(focus.gather(project / ".awino", project)))
    assert "2 open in TODO.md: fix slug; add tags" in text
    assert "do not ask unprompted" in text
