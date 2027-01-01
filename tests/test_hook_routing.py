"""Phase 6: the UserPromptSubmit hook routes and detects stance, injecting
advisory context - and never spawns.

Before this, the hook only logged the prompt and flagged repeats, while the
docs honestly admitted "it does not yet call dispatch." Now it calls
dispatch.decide and stance.detect, so every prompt in a hook-loaded harness
(Claude Code) carries the routing verdict without anyone remembering to ask.
Kilo/Roo still depend on the persona - that boundary statement in
agent-guide.md must survive this change.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import onboarding

SMITH_ROOT = Path(__file__).resolve().parents[1]
AGENT_GUIDE = SMITH_ROOT / "docs" / "agent-guide.md"


def _hook(prompt: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", "hook", "prompt"],
        input=json.dumps({"prompt": prompt}),
        cwd=cwd,
        env={**dict(os.environ), "PYTHONPATH": str(SMITH_ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "hooked"
    (project / ".git").mkdir(parents=True)
    return project


class TestHookInjectsRouting:
    def test_a_high_confidence_prompt_injects_the_skill_once(self, tmp_path: Path) -> None:
        # 0.9.9: the header guidance is the one routing signal; the lexical
        # "MATCHED ... run awino dispatch" line that used to follow it is gone.
        result = _hook("pytest is failing with a ValueError in the loader", _project(tmp_path))
        assert result.returncode == 0, result.stdout + result.stderr
        # 0.14.0: as a "keyword hint" it was never loaded (0 of 8 live), so say it plainly.
        assert "SKILL FIT: awino:awino-debug. Load it" in result.stdout
        assert "MATCHED" not in result.stdout

    def test_an_unroutable_prompt_is_answered_directly(self, tmp_path: Path) -> None:
        result = _hook("xyzzy plugh wibble", _project(tmp_path))
        assert result.returncode == 0
        assert "mode: direct" in result.stdout
        assert "ROUTING" not in result.stdout

    def test_a_stance_trigger_injects_the_switch(self, tmp_path: Path) -> None:
        result = _hook("I think we should rewrite the module in rust", _project(tmp_path))
        assert result.returncode == 0
        assert "STANCE -> steel-man" in result.stdout

    def test_plain_words_inject_no_stance_line(self, tmp_path: Path) -> None:
        result = _hook("pytest is failing with a ValueError", _project(tmp_path))
        assert "STANCE ->" not in result.stdout


class TestHookNeverSpawns:
    def test_the_hook_writes_no_floor_prompt_and_no_dispatch_artifacts(
        self, tmp_path: Path
    ) -> None:
        project = _project(tmp_path)
        _hook("pytest is failing with a ValueError in the loader", project)
        state = project / ".awino"
        assert not list(state.rglob("dispatch-f*")) if state.exists() else True


class TestDocsBoundaryStatementSurvives:
    def test_agent_guide_still_states_the_kilo_roo_persona_dependency(self) -> None:
        text = " ".join(AGENT_GUIDE.read_text(encoding="utf-8").split())
        assert "Kilo and Roo do not load that hook" in text


class TestSessionStartRequiresConfirmedProjectIntent:
    def _session_start(self, project: Path) -> str:
        result = subprocess.run(
            [sys.executable, "-m", "awino.cli", "hook", "session-start"],
            input=json.dumps({"session_id": "setup-test"}),
            cwd=project,
            env={**dict(os.environ), "PYTHONPATH": str(SMITH_ROOT / "src")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        assert result.returncode == 0, result.stdout + result.stderr
        return result.stdout

    def test_missing_project_yaml_never_makes_the_agent_interview_the_human(
        self, tmp_path: Path
    ) -> None:
        out = self._session_start(_project(tmp_path))

        assert "PROJECT_SETUP_REQUIRED" in out
        # Live runs answered "what's next" with this question instead of looking at
        # the project. Only a planning turn asks it now (QUESTION DUE).
        assert "What outcome should this project create" not in out
        assert "never answer a\nrequest with a setup question" in out
        assert "Do not invent or silently confirm project goals" in out
        # Small direct requests are not held hostage to setup questions.
        assert "go ahead now" in out
        # SessionStart stdout is plain-text context; a JSON envelope here once
        # named the wrong event and reached the model as raw JSON.
        assert "hookEventName" not in out

    def test_confirmed_project_yaml_injects_memory_not_setup_request(self, tmp_path: Path) -> None:
        project = _project(tmp_path)
        intent = onboarding.ProjectIntent(
            mission="protect biosurveillance data",
            primary_user="wildlife epidemiologists",
            goals=["find PII before release"],
            tenets=["never write to production"],
            expectations=["trace every finding"],
            success_metric="all flagged rows are reviewable",
            source="confirmed",
            confirmed_at="2026-09-09T00:00:00+00:00",
        )
        onboarding.save(project, intent)

        out = self._session_start(project)

        assert "A.W.I.N.O. project memory (human-confirmed)" in out
        assert "protect biosurveillance data" in out
        assert "PROJECT_SETUP_REQUIRED" not in out


class TestSessionStartSurvivesCompaction:
    """95fd: unresolved state must be re-injected automatically after a fresh
    process starts with the same session id - not merely available on disk."""

    def _hook(self, event: str, payload: dict, cwd: Path) -> str:
        r = subprocess.run(
            [sys.executable, "-m", "awino.cli", "hook", event],
            input=json.dumps(payload),
            cwd=cwd,
            env={**dict(os.environ), "PYTHONPATH": str(SMITH_ROOT / "src")},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        return r.stdout + r.stderr

    def test_fresh_process_same_session_reinjects_unresolved_and_intent(
        self, tmp_path: Path
    ) -> None:
        project = _project(tmp_path)
        sid = "sess-compact-1"
        # session opens, a user turn asks something, elevator routes an intent
        self._hook("session-start", {"session_id": sid}, project)
        self._hook(
            "prompt",
            {
                "session_id": sid,
                "prompt": "should we keep the ledger append-only or allow rewrites?",
            },
            project,
        )
        subprocess.run(
            [
                sys.executable,
                "-m",
                "awino.cli",
                "best",
                "pytest is failing with a ValueError in the loader",
            ],
            cwd=project,
            env={**dict(os.environ), "PYTHONPATH": str(SMITH_ROOT / "src")},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        # "compaction": brand new process, same session id
        out = self._hook("session-start", {"session_id": sid}, project)
        assert "RESUME" in out
        assert "append-only" in out  # the unresolved question came back
        assert "awino-debug" in out  # the carried intent came back

    def test_a_retired_precompact_hook_is_silent(self, tmp_path: Path) -> None:
        # Older settings may still fire it. SessionStart re-injects after compaction.
        out = self._hook("pre-compact", {"session_id": "s"}, _project(tmp_path))
        assert out == ""


@pytest.mark.parametrize(
    ("prompt", "skill"),
    [
        ("excel or a database? i keep going back and forth", "awino-decide"),
        ("should we use redis or postgres?", "awino-decide"),
        ("my monthly invoicing takes forever, how do i streamline it", "awino-kaizen"),
        ("keep trying until the tests pass", "awino-ralph"),
        ("keep going", "awino-ralph"),
        ("i keep trying to open the file and it is empty", None),
        ("this keeps going to the wrong folder", None),
    ],
)
def test_a_plain_request_fits_the_right_skill(prompt: str, skill: str | None) -> None:
    from awino.skill_catalog import intent_scores

    scores = intent_scores(prompt)
    best = max(scores, key=lambda name: scores[name]) if scores else None
    assert best == skill


def test_every_message_says_to_look_at_the_project_before_answering() -> None:
    """Told only to restate and break down, a model skipped the file that ruled its answer out."""
    from awino import header

    for text in (
        header.SITUATION,
        (SMITH_ROOT / "agents" / "awino.md").read_text(encoding="utf-8"),
    ):
        assert "how should we" in text.lower() and "two real approaches" in text
        assert "what may leave the machine" in text and "praise" in text
