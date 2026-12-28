"""Held-out routing: natural requests (3 per canonical skill) that were not used to
tune the intent phrases. The floor guards against overfitting the phrase lists:
at least 45 of 57 must route to the intended skill, and none may route with high
confidence to a different one (an ambiguous answer is allowed - it asks, it does
not misroute)."""

from __future__ import annotations

from pathlib import Path

import pytest

from awino.dispatch import decide
from awino.skill_catalog import SkillCatalog

ROOT = Path(__file__).resolve().parents[1]

HELD_OUT: dict[str, tuple[str, str, str]] = {
    "author-agent": (
        "write me a new subagent that reviews migrations",
        "I need an agent definition for a release checker",
        "make a specialist agent for security reviews",
    ),
    "author-tool": (
        "build a small CLI tool that the agent can call to lint yaml",
        "create an MCP tool for querying our issue tracker",
        "should this be a hook or a script? it needs to run before every commit",
    ),
    "bootstrap": (
        "set up awino in this project",
        "first time using awino here, get it ready",
        "the .awino folder is missing",
    ),
    "brain": (
        "help me think through a sponsor's problem in a field I don't know",
        "I need a proposal for the steering committee about this new space",
        "brain mode on this messy problem please",
    ),
    "critique": (
        "tighten up my status email to the program office, it rambles",
        "here is my abstract, tell me what is weak about it",
        "check my write-up before the review meeting tomorrow",
    ),
    "config-review": (
        "review my claude settings and hooks for risky permissions",
        "check our CI workflow and pyproject for drift",
        "audit the agent configuration in this repo",
    ),
    "consult": (
        "what is a harness, really",
        "how should I manage context on long tasks",
        "which agent pattern fits a multi-step research assistant",
    ),
    "debug": (
        "the login test fails with a KeyError",
        "fix this crash when uploading a file",
        "why does the build break on windows",
    ),
    "deepplan": (
        "let's plan the payment refactor properly before coding",
        "grill me on this feature idea first",
        "break this down by priority and put the steps in seeds",
    ),
    "delegate": (
        "split this work across several agents",
        "run these three independent tasks in parallel",
        "have workers each take one service and update it at the same time",
    ),
    "discover": (
        "I have an idea for an app that tracks plant watering",
        "this repo is empty, what should we build",
        "help me figure out what this project is for before we write a spec",
    ),
    "evidence": (
        "what does the literature say about spaced repetition, with sources",
        "is there enough evidence in these documents to answer the question",
        "make sure every claim in this answer is backed by the retrieved papers",
    ),
    "memory": (
        "remember that we always use uv here",
        "save this rule so you follow it next time",
        "what did we decide about the database last week",
    ),
    "ralph": (
        "keep trying until all the tests pass",
        "loop on this until lint is clean",
        "iterate until the benchmark check passes",
    ),
    "reproducibility": (
        "make sure someone else can rerun this experiment",
        "track run ids and config for every training run",
        "can this analysis be reproduced from scratch",
    ),
    "rpi": (
        "refactor the auth module into a package",
        "migrate the app from flask to fastapi",
        "implement CSV export for reports",
    ),
    "decide": (
        "should we hire a contractor or wait until spring",
        "i am torn between the two job offers",
        "help me choose a vendor for this",
    ),
    "kaizen": (
        "our release process is painful, where is the bottleneck",
        "what is slowing me down every week",
        "streamline how we do the monthly report workflow",
    ),
    "self-update": (
        "refresh your knowledge base",
        "update the chapter registry against upstream",
        "are you up to date",
    ),
    "triage": (
        "my agent keeps ignoring the instructions in CLAUDE.md",
        "claude keeps making things up in this repo",
        "the agent is bad at following the plan, what's wrong",
    ),
    "visualize": (
        "make a diagram of the architecture",
        "draw the data flow as a chart",
        "slides summarizing the release",
    ),
}

FLOOR = 50  # same 78% ratio as before, now of 63
CASES = [(f"awino-{skill}", text) for skill, texts in HELD_OUT.items() for text in texts]


@pytest.fixture(scope="module")
def catalog() -> SkillCatalog:
    return SkillCatalog(
        project_root=Path("/nonexistent"),
        global_root=Path("/nonexistent2"),
        bundled_root=ROOT / "skills",
    )


def test_held_out_set_covers_every_bundled_skill_three_times() -> None:
    assert len(CASES) == 63
    on_disk = {p.name for p in (ROOT / "skills").iterdir() if p.is_dir()}
    assert {skill for skill, _ in CASES} == on_disk


def test_held_out_requests_route_above_the_floor_with_no_confident_misroute(
    catalog: SkillCatalog,
) -> None:
    right: list[str] = []
    wrong: list[str] = []
    for expected, text in CASES:
        decision = decide(text, catalog)
        got = decision.skill.name if decision.skill else None
        if got == expected:
            right.append(text)
        elif decision.confidence == "high" and got is not None:
            wrong.append(f"{text!r}: expected {expected}, confidently routed to {got}")
    assert not wrong, "confident misroutes:\n" + "\n".join(wrong)
    assert len(right) >= FLOOR, f"only {len(right)}/{len(CASES)} routed right (floor {FLOOR})"


def test_before_we_write_a_spec_is_discovery_not_deepplan(catalog: SkillCatalog) -> None:
    decision = decide("help me figure out what this project is for before we write a spec", catalog)
    assert decision.skill is not None
    assert decision.skill.name == "awino-discover"
