"""The status header is rendered by the harness from facts, never typed by the model."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import header, onboarding
from awino.enforce import Ledger, TaskClass
from awino.skill_catalog import SKILL_MODES, SkillCatalog

ROOT = Path(__file__).resolve().parents[1]
RESEARCH = "research the CDC data on measles cases by state and compare the last five years"
LOGIN = "the login test fails with a KeyError"
AMBIGUOUS = "plan this in depth and keep trying until tests pass"


@pytest.fixture
def catalog(tmp_path: Path) -> SkillCatalog:
    return SkillCatalog(tmp_path / "p", tmp_path / "g", ROOT / "skills")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    p = tmp_path / "proj"
    (p / ".git").mkdir(parents=True)
    return p


def _render(project: Path, catalog: SkillCatalog, prompt: str | None) -> str:
    return header.render(project / ".awino", project, prompt=prompt, catalog=catalog)


def test_research_prompt(project: Path, catalog: SkillCatalog) -> None:
    line = _render(project, catalog, RESEARCH)
    assert "mode: research" in line
    assert "stance: research-intake" in line


def test_debug_prompt(project: Path, catalog: SkillCatalog) -> None:
    assert "mode: debug" in _render(project, catalog, LOGIN)


def test_plain_greeting_is_direct_default_stance(project: Path, catalog: SkillCatalog) -> None:
    line = _render(project, catalog, "hi")
    assert line.startswith("[A.W.I.N.O. | mode: direct | loop: direct | run: none |")
    assert line.endswith("| stance: advisor]")


def test_ambiguous_prompt_is_ask(project: Path, catalog: SkillCatalog) -> None:
    facts = header.facts(project / ".awino", project, prompt=AMBIGUOUS, catalog=catalog)
    assert facts.mode == "ask", facts
    assert len(facts.alternatives) >= 2


@pytest.mark.parametrize(
    "prompt",
    [
        "research how other agents handle approvals",
        "research how other coding agents do checkpoints and write it up",
    ],
)
def test_research_language_beats_a_name_word_match(
    project: Path, catalog: SkillCatalog, prompt: str
) -> None:
    # "agents" shares a word with awino-author-agent's name, which alone made
    # it a high-confidence route (mode: author) for a plain research request.
    facts = header.facts(project / ".awino", project, prompt=prompt, catalog=catalog)
    assert facts.mode == "research", facts
    assert facts.stance == "research-intake"
    assert facts.skill is None or SKILL_MODES.get(facts.skill) == "research", facts


def test_an_author_intent_phrase_still_routes_to_author(
    project: Path, catalog: SkillCatalog
) -> None:
    facts = header.facts(
        project / ".awino", project, prompt="write a new agent that reviews PRs", catalog=catalog
    )
    assert facts.mode == "author", facts


@pytest.mark.parametrize("prompt", ["hi, what can you do?", "help me write a report"])
def test_a_tie_on_shared_words_alone_is_direct(
    project: Path, catalog: SkillCatalog, prompt: str
) -> None:
    # Live run: "hi, what can you do?" showed mode: ask, offering author-tool,
    # consult and delegate - none of which the request named.
    facts = header.facts(project / ".awino", project, prompt=prompt, catalog=catalog)
    assert facts.mode == "direct", facts
    assert facts.alternatives == ()


def test_active_run_supplies_loop_and_run(project: Path, catalog: SkillCatalog) -> None:
    run = Ledger(project / ".awino").open(TaskClass.QUESTION, "why", loop="rpi")
    line = _render(project, catalog, "hi")
    assert f"loop: rpi | run: {run.run_id}" in line


def test_every_canonical_skill_maps_to_a_mode() -> None:
    names = {p.name for p in (ROOT / "skills").iterdir() if (p / "SKILL.md").is_file()}
    assert names
    assert names <= set(SKILL_MODES), names - set(SKILL_MODES)
    assert all(SKILL_MODES[n] for n in names)


def _run(args: list[str], cwd: Path, stdin: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", *args],
        input=stdin,
        cwd=cwd,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=60,
    )


def _hook(prompt: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return _run(["hook", "prompt"], cwd, json.dumps({"prompt": prompt}))


def test_hook_emits_one_json_object_led_by_the_header(project: Path) -> None:
    result = _hook(RESEARCH, project)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)  # exactly one object or this raises
    first = data["hookSpecificOutput"]["additionalContext"].splitlines()[0]
    assert first.startswith("Begin your reply with this exact line: [A.W.I.N.O. | mode: research")
    assert "stance: research-intake" in first


def test_hook_stays_one_object_with_confirmed_project_and_repeat(project: Path) -> None:
    onboarding.save(
        project,
        onboarding.ProjectIntent(
            mission="m", goals=["g"], tenets=["t"], expectations=["e"], source="confirmed"
        ),
    )
    prompt = "can you please tell me again exactly how the quarterly report export works"
    _hook(prompt, project)
    result = _hook(prompt, project)
    data = json.loads(result.stdout)
    text = data["hookSpecificOutput"]["additionalContext"]
    assert text.startswith("Begin your reply with this exact line:")
    assert "similar to what you said" in text


def test_header_prompt_option_matches_the_hook(project: Path) -> None:
    hooked = json.loads(_hook(RESEARCH, project).stdout)
    first = hooked["hookSpecificOutput"]["additionalContext"].splitlines()[0]
    cli = _run(["header", "--prompt", RESEARCH], project)
    assert cli.returncode == 0, cli.stderr
    assert first.removeprefix("Begin your reply with this exact line: ") == cli.stdout.strip()
