"""Realistic routing: requests as a real user typed them (typos and run-ons kept).

0.9.6 sent every one of the long requests below to ``mode: direct`` - the
router tied, no intent phrase fired, and the header dropped the tie. These
pin two properties instead of a single winner where a winner is debatable:

  - a phrase now settles the clear cases (``ROUTED``);
  - a long actionable request is never silently ``direct`` (``NEVER_DIRECT``).

Held-out accuracy (tests/test_routing_heldout.py) is the overfitting guard.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from awino import header
from awino.dispatch import decide
from awino.skill_catalog import SkillCatalog

ROOT = Path(__file__).resolve().parents[1]

ROUTED: dict[str, str] = {
    "its supposed to follow and execute agents/awino.md but it fills like its never "
    "firing the modes like it should": "awino-triage",
    "the skills aren't loading when I ask for things": "awino-triage",
    "make a plan stress test it and then make the updates": "awino-deepplan",
    "make it plan and execute on its own": "awino-deepplan",
    "can you compare these frameworks for me": "awino-consult",
    "which agent framework should we use for this": "awino-consult",
    "upgrade the plugin to the newest version": "awino-self-update",
    "check for updates": "awino-self-update",
    # Found by the 0.9.7 replay simulation; identical misroutes in 0.9.6.
    "split the docs rewrite and the test cleanup across two agents": "awino-delegate",
    "rerun last week's experiment with the same seeds and config": "awino-reproducibility",
    "draw me the flow from prompt hook to stop hook": "awino-visualize",
}

NEVER_DIRECT = (
    "we need to do the latest update to it please analyze it and make sure the modes are "
    "firing it should be able to reason on its own and thhenn follow plans autonomously as "
    "a helper do you havbe any frameworks to assist or improve it",
    "ok make a plan stress test it and then make the uopdates and then run simulations and "
    "make sure that wits opeating and make it work as well as check for updaes aoften and "
    "then also have it reflect and see what it can improve on",
    "analyze this repo end to end and tell me what we should improve first and why",
)


@pytest.fixture
def catalog(tmp_path: Path) -> SkillCatalog:
    return SkillCatalog(tmp_path / "p", tmp_path / "g", ROOT / "skills")


@pytest.mark.parametrize(("request_text", "skill"), sorted(ROUTED.items()))
def test_realistic_request_routes(catalog: SkillCatalog, request_text: str, skill: str) -> None:
    decision = decide(request_text, catalog)
    assert decision.confidence == "high", decision
    assert decision.skill is not None and decision.skill.name == skill, decision


@pytest.mark.parametrize("request_text", NEVER_DIRECT)
def test_long_actionable_request_is_never_silently_direct(
    tmp_path: Path, catalog: SkillCatalog, request_text: str
) -> None:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    facts = header.facts(project / ".awino", project, prompt=request_text, catalog=catalog)
    assert facts.mode != "direct", facts
    if facts.mode == "ask":
        assert 2 <= len(facts.alternatives) <= header.SHORTLIST, facts


def test_shortlist_puts_canonical_skills_first() -> None:
    alts = ("agent-rag", "awino-consult", "rag-patterns", "awino-rpi", "awino-brain")
    assert header._shortlist(alts) == ("awino-consult", "awino-rpi", "awino-brain")


def test_guidance_leaves_the_choice_to_the_model_and_keeps_it_quiet() -> None:
    facts = header.HeaderFacts(
        "ask", "direct", "none", 0, "advisor", None, ("awino-rpi", "awino-deepplan"), "q", False
    )
    text = "\n".join(header.guidance(facts))
    assert "ignore it silently if it does not fit: awino:awino-rpi or awino:awino-deepplan" in text
    assert "never mention skills, modes or routing you did not use" in text
    # 0.9.13 told the model to say why a skill did not apply, so it did, every turn.
    assert "why it does not apply" not in text
