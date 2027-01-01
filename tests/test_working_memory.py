"""Working memory: the mind to the ledger's court record.

Unit coverage for facts, decisions and the user model, plus the session-end
hooks that feed them. The user model reads ~/.awino/profile.yaml, so every
test that touches it runs with an isolated HOME.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from awino import playbook, session_log, session_state, working_memory
from awino.enforce import Ledger


@pytest.fixture()
def state_root(tmp_path: Path) -> Path:
    return tmp_path / ".awino"


@pytest.fixture()
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Isolate ~/.awino so user-model tests never touch the real profile."""
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setenv("HOME", str(fake_home))
    return fake_home


# ── facts ────────────────────────────────────────────────────────────────────


def test_facts_append_and_correct_preserves_history(state_root: Path) -> None:
    facts = working_memory.Facts(state_root)
    old_id = facts.append("deploys run on docker compose v2")
    assert old_id == "F-0001"
    new_id = facts.correct(old_id, "deploys run on docker compose v2.24+", note="version pinned")
    assert new_id == "F-0002"

    raw = facts.path.read_text(encoding="utf-8")
    # The old entry is marked, never rewritten: dated pointer + intact body.
    assert "SUPERSEDED by F-0002 on" in raw
    assert "deploys run on docker compose v2\n" in raw or "deploys run on docker compose v2" in raw
    # The new entry points back and carries the correction note.
    assert "(supersedes F-0001)" in raw
    assert "Correction note: version pinned" in raw

    entries = facts.entries()
    old = facts.get(old_id)
    assert old is not None and old.superseded_by == "F-0002"
    new = facts.get(new_id)
    assert new is not None and new.supersedes == "F-0001"
    assert len(entries) == 2


def test_facts_correct_refuses_to_bury_the_latest(state_root: Path) -> None:
    facts = working_memory.Facts(state_root)
    old_id = facts.append("first claim")
    facts.correct(old_id, "second claim")
    with pytest.raises(ValueError, match="already superseded"):
        facts.correct(old_id, "third claim")


# ── decisions ────────────────────────────────────────────────────────────────


def test_decisions_record_why_and_mark_missing_why(state_root: Path) -> None:
    decisions = working_memory.Decisions(state_root)
    kept = decisions.record(
        decision="use postgres for the queue",
        why="sqlite locked under concurrent writers",
        source="pair-planning in loop rpi-1 (by human)",
        key="rpi-1:q1",
    )
    entry = decisions.by_key("rpi-1:q1")
    assert entry is not None
    assert entry.id == kept
    assert entry.why == "sqlite locked under concurrent writers"

    decisions.record(
        decision="ship the beta friday",
        why="",
        source="loop approve --by lead for loop rpi-1",
        key="rpi-1:approval",
    )
    unexplained = decisions.by_key("rpi-1:approval")
    assert unexplained is not None
    assert unexplained.why == working_memory.WHY_MISSING


def test_decisions_rerecord_supersedes_not_rewrites(state_root: Path) -> None:
    decisions = working_memory.Decisions(state_root)
    first = decisions.record("scope: honda", "as asked", "pair", key="rpi-1:scope")
    second = decisions.record("scope: big", "customer needs more", "pair", key="rpi-1:scope")

    current = decisions.by_key("rpi-1:scope")
    assert current is not None and current.id == second
    old = decisions.get(first)
    assert old is not None and old.superseded_by == second
    assert "honda" in decisions.path.read_text(encoding="utf-8")  # old text kept


# ── user model ───────────────────────────────────────────────────────────────


def test_user_model_defaults_are_unknown_not_assumed(home: Path) -> None:
    model = working_memory.UserModel.load()
    assert model["wants_challenges"] is None
    assert model["preferred_stance"] is None
    assert model["narration_verbosity"] == "normal"
    assert model["recommendation_scope"] == "honda-first"
    assert working_memory.UserModel.calibration_line(model) is None


def test_learning_rules_never_touch_explicit_fields(home: Path) -> None:
    model = working_memory.UserModel.load()
    model["options_style"] = "standard"
    model["explicit"] = ["options_style"]
    working_memory.UserModel.save(model)

    reloaded = working_memory.UserModel.load()
    changed = working_memory.UserModel.apply_corrections(reloaded, ["give me fewer options"])
    # The rule fired but the explicit field stands; the skip is audited.
    assert not changed
    assert reloaded["options_style"] == "standard"
    skipped = reloaded["learned"][-1]
    assert skipped["skipped"] == "explicit"
    assert skipped["rule"] == "RULE-OPTIONS-FEW"


def test_corrections_learn_explicitly_not_by_vibes(home: Path) -> None:
    model = working_memory.UserModel.load()
    changed = working_memory.UserModel.apply_corrections(
        model,
        [
            "good challenge, be blunt next time",
            "too many options, give me fewer options",
        ],
    )
    assert changed
    assert model["wants_challenges"] is True
    assert model["options_style"] == "few"
    rules = [entry["rule"] for entry in model["learned"]]
    assert "RULE-CHALLENGE-WANT" in rules
    assert "RULE-OPTIONS-FEW" in rules

    # Text that matches no rule changes nothing.
    unchanged = dict(model)
    assert not working_memory.UserModel.apply_corrections(model, ["thanks, looks fine"])
    assert model["learned"] == unchanged["learned"]


def _project(tmp_path: Path) -> Path:
    project = tmp_path / "proj"
    (project / ".git").mkdir(parents=True)
    return project


# ── session end: facts promoted, corrections learned ─────────────────────────


def test_session_end_writes_memory_deltas(tmp_path: Path, state_root: Path, home: Path) -> None:
    project = _project(tmp_path)
    session_state.start(state_root, "sess-1")
    session_log.append(state_root, "sess-1", "fact", "deploys run on docker compose v2")
    session_log.append(state_root, "sess-1", "correction", "be blunt, push back more")
    lines = playbook.run_event(
        "session-end", state_root, project, ledger=Ledger(state_root), open_seeds=[]
    )
    assert any("memory-write" in line for line in lines)
    assert any("fact recorded: F-0001" in line for line in lines)
    assert any("user model" in line and "RULE-CHALLENGE-WANT" in line for line in lines)

    facts = working_memory.Facts(state_root)
    assert facts.get("F-0001") is not None
    assert "docker compose v2" in facts.get("F-0001").text

    model = working_memory.UserModel.load()
    assert model["wants_challenges"] is True

    # Re-running session-end is idempotent: no double promotion.
    again = playbook.run_event(
        "session-end", state_root, project, ledger=Ledger(state_root), open_seeds=[]
    )
    assert not any("fact recorded" in line for line in again)
    assert len(facts.entries()) == 1


def test_session_end_without_session_skips_memory_deltas(tmp_path: Path, state_root: Path) -> None:
    lines = playbook.run_event(
        "session-end",
        state_root,
        _project(tmp_path),
        ledger=Ledger(state_root),
        open_seeds=[],
    )
    assert any("no active session: memory deltas skipped" in line for line in lines)
