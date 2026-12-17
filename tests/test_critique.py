"""0.9.12 critique, audiences and teach-back (mission first, P2).

The human asked to have their writing critiqued so they improve each time.
These pin the measured half (signals, progress across critiques), the
audience guides, the teach-back step after an explanation, and that
critique requests route to the critique skill.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

from awino import critique, header

ROOT = Path(__file__).resolve().parents[1]

ROUGH = (
    "We done the pipeline and it work good now for the sponsor. The ETL was basically "
    "refactored by the team in order to support the new NDVI feeds, which I think should "
    "maybe be faster now because the data was being loaded twice previously and that caused "
    "a lot of slowness for everyone involved. The Cyber Threat Intelligence (CTI) dashboards "
    "use CTI data."
)
CLEAN = "The pipeline now loads each feed once. Reports finish in four minutes instead of nine."


def _awino(project: Path, *args: str, stdin: str | None = None):
    return subprocess.run(
        [sys.executable, "-m", "awino.cli", *args],
        cwd=project,
        input=stdin,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src"), "AWINO_PROJECT": str(project)},
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
        timeout=120,
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "proj"
    (root / ".git").mkdir(parents=True)
    return root


# ── what is counted ────────────────────────────────────────────────────────


def test_signals_quote_the_evidence() -> None:
    found = critique.signals(ROUGH)
    assert len(found.long_sentences) == 1 and found.long_sentences[0].startswith("The ETL")
    assert found.undefined_acronyms == ("ETL", "NDVI")
    assert {"basically", "in order to", "i think", "maybe"} <= set(found.hedges)
    assert "was basically refactored" in found.passive


def test_a_defined_acronym_is_not_flagged() -> None:
    assert (
        critique.signals("Use the Bill of Materials (BOM). The BOM is short.").undefined_acronyms
        == ()
    )
    assert (
        critique.signals("The SBOM (software bill of materials) is short.").undefined_acronyms == ()
    )


def test_clean_writing_has_nothing_to_count() -> None:
    found = critique.signals(CLEAN)
    assert not (found.long_sentences or found.undefined_acronyms or found.hedges or found.passive)


def test_every_audience_has_a_complete_guide() -> None:
    assert set(critique.AUDIENCES) == {"manager", "sponsor", "peer", "general"}
    for guide in critique.AUDIENCES.values():
        assert guide.reader and guide.lead_with and guide.cut and guide.length


# ── the command ────────────────────────────────────────────────────────────


def test_critique_prints_signals_audience_and_protocol(project: Path) -> None:
    draft = project / "draft.md"
    draft.write_text(ROUGH, encoding="utf-8")
    out = _awino(project, "critique", "draft.md", "--for", "sponsor")
    assert out.returncode == 0, out.stdout + out.stderr
    assert "for the sponsor who funds the work" in out.stdout
    assert "undefined acronyms (2): ETL, NDVI" in out.stdout
    assert '"The ETL was basically refactored' in out.stdout
    assert "Say back in one line" in out.stdout
    assert "rewrite one sentence themselves" in out.stdout


def test_second_critique_shows_progress(project: Path) -> None:
    assert _awino(project, "critique", "--text", ROUGH).returncode == 0
    out = _awino(project, "critique", "--text", CLEAN)
    assert "SINCE LAST" in out.stdout
    assert "hedges" in out.stdout and "(better)" in out.stdout


def test_critique_reads_stdin_and_refuses_nothing(project: Path) -> None:
    piped = _awino(project, "critique", "--no-remember", stdin=CLEAN)
    assert piped.returncode == 0 and "SINCE LAST" not in piped.stdout
    empty = _awino(project, "critique", "--text", "   ")
    assert empty.returncode == 2 and "nothing to critique" in empty.stdout
    bad = _awino(project, "critique", "--text", CLEAN, "--for", "everyone")
    assert bad.returncode == 2


# ── critique requests route to the critique skill ──────────────────────────


@pytest.mark.parametrize(
    "prompt",
    [
        "critique my writing: we done the pipeline and it work good",
        "can you make this paragraph clearer for my task lead",
        "review my draft summary before I send it to the sponsor",
        "how does this email read",
        "is my reasoning sound here",
    ],
)
def test_critique_requests_route_to_critique(prompt: str) -> None:
    from awino.cli import _skill_catalog

    facts = header.facts(ROOT / ".awino", ROOT, prompt=prompt, catalog=_skill_catalog())
    assert facts.skill == "awino-critique", (prompt, facts)


def test_reviewing_config_still_routes_to_config_review() -> None:
    from awino.cli import _skill_catalog

    facts = header.facts(
        ROOT / ".awino",
        ROOT,
        prompt="review my pyproject config for drift",
        catalog=_skill_catalog(),
    )
    assert facts.skill == "awino-config-review"
