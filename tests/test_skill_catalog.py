from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner

from awino import cli
from awino.skill_catalog import SkillCatalog, describe


def write_skill(root: Path, name: str, description: str) -> Path:
    path = root / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"---\nname: {name}\ndescription: {description}\n---\n",
        encoding="utf-8",
    )
    return path


def test_discovery_precedence_and_canonical_aliases(tmp_path: Path) -> None:
    project, global_, bundled = (tmp_path / name for name in ("project", "global", "bundled"))
    project_path = write_skill(project, "awino-rpi", "project research planning")
    write_skill(global_, "awino-rpi", "global copy")
    write_skill(bundled, "smith-rpi", "legacy copy")
    write_skill(bundled, "awino-rpi", "bundled copy")

    catalog = SkillCatalog(project, global_, bundled)

    assert [skill.name for skill in catalog.skills] == ["awino-rpi"]
    assert catalog.skills[0].path == project_path.resolve()
    alias = catalog.resolve("smith-rpi")
    assert alias is not None
    assert alias.skill.name == "awino-rpi"
    assert alias.deprecated_alias


def test_recommendation_is_positive_deterministic_and_inspectable(tmp_path: Path) -> None:
    roots = [tmp_path / name for name in ("project", "global", "bundled")]
    write_skill(roots[0], "awino-rpi", "research plan implementation for complex changes")
    write_skill(roots[0], "awino-memory", "persist durable knowledge")
    catalog = SkillCatalog(*roots)

    recommendation = catalog.recommend("Please research and plan this complex change")

    assert recommendation is not None
    assert recommendation.skill.name == "awino-rpi"
    assert recommendation.score > 0
    assert "research" in recommendation.matched_description
    assert catalog.recommend("xyzzy plugh") is None


def test_legacy_persona_is_not_exposed_as_a_skill(tmp_path: Path) -> None:
    roots = [tmp_path / name for name in ("project", "global", "bundled")]
    write_skill(roots[0], "agent-smith", "Agentic engineering persona")
    write_skill(roots[0], "awino-rpi", "research plan implementation")
    catalog = SkillCatalog(*roots)
    assert [skill.name for skill in catalog.skills] == ["awino-rpi"]


def test_every_shipped_skill_has_purpose_and_when_to_use() -> None:
    """The registry parses purpose/when-to-use for all real skills."""
    from awino.cli import _skill_catalog as _real_catalog

    catalog = _real_catalog()
    assert len(catalog.skills) >= 16
    undocumented = [skill.name for skill in catalog.skills if not describe(skill).documented]
    assert undocumented == [], f"skills missing purpose/when-to-use: {undocumented}"
    for skill in catalog.skills:
        doc = describe(skill)
        assert doc.purpose, skill.name
        assert doc.when_to_use, skill.name


def test_fixture_skill_discovered_dynamically(tmp_path: Path) -> None:
    """A new SKILL.md directory appears in the registry with no hardcoding."""
    skills_dir = tmp_path / "skills"
    (skills_dir / "demo").mkdir(parents=True)
    (skills_dir / "demo" / "SKILL.md").write_text(
        "---\ndescription: Demo skill for registry tests.\n---\n"
        "# demo\n\nUse this skill when testing the registry discovery.\n",
        encoding="utf-8",
    )
    catalog = SkillCatalog(tmp_path, tmp_path, skills_dir)
    (item,) = catalog.skills
    doc = describe(item)
    assert doc.name == "demo"
    assert doc.documented
    assert "testing the registry" in doc.when_to_use.lower()


def test_skill_without_doc_sections_is_flagged(tmp_path: Path) -> None:
    """A SKILL.md with no frontmatter description is honestly undocumented."""
    skills_dir = tmp_path / "skills"
    (skills_dir / "vague").mkdir(parents=True)
    (skills_dir / "vague" / "SKILL.md").write_text(
        "# vague\n\nSome rambling text without structure.\n", encoding="utf-8"
    )
    catalog = SkillCatalog(tmp_path, tmp_path, skills_dir)
    (item,) = catalog.skills
    doc = describe(item)
    assert not doc.documented


def test_awino_skills_shows_when_to_use(monkeypatch: pytest.MonkeyPatch) -> None:
    """`awino skills` lists every skill with its one-line when-to-use."""
    for var in ("AWINO_HOME", "SMITH_HOME", "AWINO_PROJECT", "SMITH_PROJECT"):
        monkeypatch.delenv(var, raising=False)
    result = CliRunner().invoke(cli.app, ["skills"])
    assert result.exit_code == 0, result.output
    assert "when-to-use" in result.output
    assert "awino-debug" in result.output
    assert "awino-ralph" in result.output
    assert "(no purpose/when-to-use documented in SKILL.md)" not in result.output
