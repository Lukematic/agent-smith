"""The Stop hook must not demand the brief question once the brief is confirmed.

Found live in 0.9.11: the prompt hook marked "understand" due at the start of
the turn, the human confirmed the brief during it, and Stop still blocked the
reply for not asking them to confirm again.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

from awino import focus, mission_brief, stop_guard
from awino.enforce import Ledger

ROOT = Path(__file__).resolve().parents[1]
BRIEF = {
    "Problem": "The demo file says x, which confuses every new reader today.",
    "Why it matters": "The task lead shows this file to sponsors first in every demo.",
    "What solving it changes": "Sponsors read a clear greeting instead of a stray letter.",
    "Approach": "Replace the single line in the demo file with a greeting.",
    "Why this is the smallest change": "One line; a templating system was rejected as overkill.",
    "How we will know": "Anyone opening the file reads the word hello on line one.",
}


def _awino(project: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", *args],
        cwd=project,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(project)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


def _stop(project: Path, transcript: Path) -> str:
    payload = {"session_id": "s1", "transcript_path": str(transcript)}
    result = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "awino_hook.py"), "stop"],
        cwd=project,
        input=json.dumps(payload),
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(project)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_confirmed_during_the_turn_is_not_asked_again(tmp_path: Path) -> None:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    assert _awino(project, "gate", "open", "research", "greet sponsors").returncode == 0
    state = project / ".awino"
    assert focus.brief_pending(state)
    quiz = {"trigger": "understand", "instruction": "Ask them to confirm the brief."}
    stop_guard.record(state, "s1", [], "direct", quiz=quiz)
    transcript = tmp_path / "t.jsonl"
    transcript.write_text(
        json.dumps({"type": "user", "message": {"content": "i confirm"}})
        + "\n"
        + json.dumps(
            {"type": "assistant", "message": {"content": [{"type": "text", "text": "Done."}]}}
        )
        + "\n",
        encoding="utf-8",
    )
    # Still pending: the hook blocks, as designed.
    assert '"block"' in _stop(project, transcript)

    ledger = Ledger(state)
    path = mission_brief.brief_path(ledger.run_dir(ledger.current_id()))
    path.write_text(
        "# Brief\n\n" + "".join(f"## {h}\n\n{t}\n\n" for h, t in BRIEF.items()), encoding="utf-8"
    )
    assert (
        _awino(project, "understand", "confirm", "--by", "human", "--quote", "i confirm").returncode
        == 0
    )
    assert not focus.brief_pending(state)
    stop_guard.record(state, "s1", [], "direct", quiz=quiz)
    assert _stop(project, transcript).strip() == ""
