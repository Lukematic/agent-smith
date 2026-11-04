"""The hand-written routing tables in AWINO.md and agents/awino.md must name every
bundled skill and nothing else, so a new skill cannot ship unroutable."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SKILLS = sorted(p.name for p in (ROOT / "skills").iterdir() if p.is_dir())

TABLES = {
    "AWINO.md": (ROOT / "AWINO.md", re.compile(r"^\|[^|\n]*\|\s*`(awino-[\w-]+)`\s*\|", re.M)),
    "agents/awino.md": (
        ROOT / "agents" / "awino.md",
        re.compile(r"^\|[^|\n]*\|\s*`awino:(awino-[\w-]+)`\s*\|", re.M),
    ),
}


@pytest.mark.parametrize("name", TABLES)
def test_every_skill_has_a_row_and_no_row_names_a_missing_skill(name: str) -> None:
    path, pattern = TABLES[name]
    named = set(pattern.findall(path.read_text(encoding="utf-8")))
    assert not set(SKILLS) - named, f"{name} has no routing row for: {sorted(set(SKILLS) - named)}"
    assert not named - set(SKILLS), (
        f"{name} routes to unknown skills: {sorted(named - set(SKILLS))}"
    )
