"""0.9.9: the harness stays quiet unless intent backs a route, and is measured.

Cases are real requests that 0.9.8 misrouted (a labelled eval of 47 real
prompts scored it 23%); see specs/quiet-harness-v0.9.9.md."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import header, reflect, session_state
from awino.knowledge import KnowledgeStore, accounting_key_for
from awino.paths import AwinoPaths
from awino.skill_catalog import SkillCatalog

ROOT = Path(__file__).resolve().parents[1]

NOTIFICATION = (
    "<task-notification>\n<task-id>bjnagr5or</task-id>\n<tool-use-id>toolu_01</tool-use-id>\n"
    "<status>completed</status>\n<summary>Background command completed</summary>\n"
    "</task-notification>"
)


@pytest.fixture
def catalog(tmp_path: Path) -> SkillCatalog:
    return SkillCatalog(tmp_path / "p", tmp_path / "g", ROOT / "skills")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    return root


def _facts(project: Path, catalog: SkillCatalog, text: str) -> header.HeaderFacts:
    return header.facts(project / ".awino", project, prompt=text, catalog=catalog)


def _hook(event: str, payload: dict, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", "hook", event],
        input=json.dumps(payload),
        cwd=cwd,
        env={**dict(os.environ), "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


# ── 1. host events are not requests ───────────────────────────────────────


def test_a_task_notification_is_a_host_event() -> None:
    assert header.is_host_event(NOTIFICATION)
    assert not header.is_host_event("the task notification did not arrive")


def test_the_prompt_hook_routes_logs_and_asks_nothing_for_a_notification(
    project: Path,
) -> None:
    out = _hook("prompt", {"session_id": "s1", "prompt": NOTIFICATION}, project)
    assert out.returncode == 0, out.stderr
    assert "mode: direct" in out.stdout
    assert "load skill" not in out.stdout
    assert "QUESTION DUE" not in out.stdout
    assert "looks similar to what you said" not in out.stdout
    log = project / ".awino" / "session" / "s1.jsonl"
    turns = log.read_text(encoding="utf-8") if log.is_file() else ""
    assert '"user_turn"' not in turns


# ── 2. quoted harness text does not route ─────────────────────────────────


def test_strip_quoted_removes_headers_skill_names_and_pasted_blocks() -> None:
    text = (
        "see [A.W.I.N.O. | mode: debug | loop: direct | run: none | knowledge: 0/3] "
        "loading awino:awino-debug and awino-rpi <pasted_content id='1'>fix the bug"
        "</pasted_content id='1'> why"
    )
    clean = header.strip_quoted(text)
    assert "A.W.I.N.O." not in clean and "awino-" not in clean and "fix the bug" not in clean
    assert clean.split() == ["see", "loading", "and", "why"]


def test_quoting_the_agent_does_not_route_to_the_quoted_skill(
    project: Path, catalog: SkillCatalog
) -> None:
    quoted = (
        "see things loik oading awino-debug as routed. First I need to establish what "
        '"not firing" means here it says this how can it know what to do'
    )
    assert _facts(project, catalog, quoted).skill != "awino-debug"


# ── 3. route only on intent ───────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "wrong"),
    [
        ("Labels look right", "awino-ralph"),
        (
            "and whats the latest update that we can make toi get it performing better? "
            "i fele like we are chasing our own tail",
            "awino-self-update",
        ),
        ("Commit the working tree changes with a sensible message.", "awino-brain"),
        ("is the tuberculosis ingested yet or no", "awino-evidence"),
    ],
)
def test_word_overlap_alone_routes_nothing(
    project: Path, catalog: SkillCatalog, text: str, wrong: str
) -> None:
    facts = _facts(project, catalog, text)
    assert facts.skill != wrong and wrong not in facts.alternatives
    assert facts.mode == "direct", facts


def test_intent_and_concrete_failures_still_route(project: Path, catalog: SkillCatalog) -> None:
    assert _facts(project, catalog, "pytest fails with a KeyError in loader.py").skill == (
        "awino-debug"
    )
    assert _facts(project, catalog, "make a plan for the release").skill == "awino-deepplan"


# ── 4. the routed-skill check is advisory ─────────────────────────────────


def test_the_stop_hook_does_not_block_a_skipped_skill_by_default() -> None:
    from awino import stop_guard

    routed = {"session_id": "s1", "skills": ["awino-debug"], "mode": "debug", "quiz": None}
    answered = [{"type": "text", "text": "Answered directly."}]
    assert stop_guard.decide({"session_id": "s1"}, routed, answered) is None
    assert stop_guard.skill_missed(routed, answered) == "awino-debug"
    loaded = [{"type": "tool_use", "name": "Skill", "input": {"skill": "awino:awino-debug"}}]
    assert stop_guard.skill_missed(routed, loaded) is None


# ── 5. the knowledge counter is real ──────────────────────────────────────


def _home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> AwinoPaths:
    """An isolated A.W.I.N.O. home: AWINO_HOME is honoured only when the folder
    has every home marker (plugin.json and knowledge/)."""
    home = tmp_path / "home"
    (home / "knowledge").mkdir(parents=True)
    (home / "plugin.json").write_text("{}", encoding="utf-8")
    monkeypatch.setenv("AWINO_HOME", str(home))
    paths = AwinoPaths.discover()
    assert paths.root == home.resolve()
    return paths


def test_the_header_counts_what_the_task_opened(
    tmp_path: Path, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = _home(tmp_path, monkeypatch)
    real = ROOT / "knowledge" / "accounting" / "session-s1.json"
    existed = real.exists()
    state = project / ".awino"
    session_state.start(state, "s1")
    key = accounting_key_for(state)
    assert key == "session-s1"
    store = KnowledgeStore(paths, accounting_key=key)
    store._charge("chapters/6-harnesses/1-what-is-a-harness.md")
    assert header.facts(state, project).knowledge == 1
    assert (paths.knowledge / "accounting" / "session-s1.json").is_file()
    assert real.exists() == existed, "the test wrote into the real A.W.I.N.O. home"


def test_awino_fetch_charges_the_key_the_header_reads(
    tmp_path: Path, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    import awino.cli as cli

    seen: dict[str, object] = {}

    class FakeStore:
        def __init__(self, paths: object, **kwargs: object) -> None:
            seen.update(kwargs)
            self.manifest = type("M", (), {"get": staticmethod(lambda *_: None)})()

        def fetch(self, path: str, source: str, force: bool = False) -> tuple[Path, str]:
            return tmp_path / "x.md", "CACHE_HIT"

    session_state.start(project / ".awino", "s9")
    monkeypatch.setattr(cli, "KnowledgeStore", FakeStore)
    monkeypatch.chdir(project)
    monkeypatch.setenv("AWINO_PROJECT", str(project))
    result = CliRunner().invoke(cli.app, ["fetch", "chapters/x.md"])
    assert result.exit_code == 0, result.output
    assert seen.get("accounting_key") == "session-s9"


# ── 6. the eval command ───────────────────────────────────────────────────


def test_score_labels_reports_accuracy_and_wrong_skills_per_split(
    tmp_path: Path, project: Path, catalog: SkillCatalog
) -> None:
    labels = tmp_path / "labels.jsonl"
    rows = [
        {"id": "a", "split": "tune", "expected": ["direct"], "text": "Labels look right"},
        {
            "id": "b",
            "split": "holdout",
            "expected": ["awino-debug"],
            "text": "pytest fails with a KeyError in loader.py",
        },
        {
            "id": "c",
            "split": "holdout",
            "expected": ["direct"],
            "text": "pytest fails with a KeyError in loader.py",
        },
    ]
    labels.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    scored = reflect.score_labels(labels, catalog, project)
    assert [s.correct for s in scored] == [True, True, False]
    assert [s.wrong_skill for s in scored] == [False, False, True]
    text = reflect.render_scores(scored)
    assert "| holdout | 1/2 (50%) | 1/2 |" in text
    assert "| all | 2/3 (67%) | 1/3 |" in text
