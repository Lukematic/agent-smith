"""Reflection: replay what people actually asked through the router and say what to fix.

A.W.I.N.O. could not learn from its own routing misses because nothing measured
them. Every user turn the prompt hook sees is already in ``.awino/session/``;
this module replays those turns through the *current* router, counts how often
a mode fired, lists the misses that matter, and turns the counts into a short,
deterministic list of improvements. It never edits routing itself: a proposed
phrase goes through review and the held-out test like any other change.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from awino import header
from awino.skill_catalog import SkillCatalog

REFLECTIONS_DIR = "reflections"
TIE_RATE_ALERT = 0.25
CORRECTION_ALERT = 3


@dataclass(frozen=True)
class Replay:
    prompt: str
    mode: str
    skill: str | None
    alternatives: tuple[str, ...]

    @property
    def silent_miss(self) -> bool:
        """A long, actionable request that still produced no mode at all."""
        return self.mode == "direct" and not header._short(self.prompt)


def logged_turns(state_root: Path) -> tuple[list[str], list[str]]:
    """(user turns, corrections) from every session log under ``state_root``."""
    turns: list[str] = []
    corrections: list[str] = []
    for path in sorted((state_root / "session").glob("*.jsonl")):
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except OSError:
            continue
        for raw in lines:
            try:
                entry = json.loads(raw)
            except ValueError:
                continue
            text = str(entry.get("text") or "").strip()
            if not text:
                continue
            if entry.get("kind") == "user_turn":
                turns.append(text)
            elif entry.get("kind") == "correction":
                corrections.append(text)
    return turns, corrections


def replay(prompts: list[str], catalog: SkillCatalog, project: Path) -> list[Replay]:
    # A scratch state root keeps the replay from reading the live run's plan
    # skill, so it measures routing alone.
    scratch = project / ".awino-reflect-scratch-never-created"
    rows = []
    for prompt in prompts:
        f = header.facts(scratch, project, prompt=prompt, catalog=catalog)
        rows.append(Replay(prompt, f.mode, f.skill, f.alternatives))
    return rows


def proposals(rows: list[Replay], corrections: list[str]) -> list[str]:
    """Deterministic improvement list from the counts (most important first)."""
    out: list[str] = []
    if not rows:
        return ["No logged turns yet: use A.W.I.N.O. for a while, then reflect again."]
    misses = [r for r in rows if r.silent_miss]
    ties = [r for r in rows if r.mode == "ask"]
    if misses:
        out.append(
            f"{len(misses)} long request(s) produced no mode. Add intent phrases for them "
            "in skill_catalog.INTENT_PHRASES and a case in tests/test_routing_realistic.py."
        )
    if len(ties) / len(rows) > TIE_RATE_ALERT:
        out.append(
            f"Tie rate {len(ties) / len(rows):.0%} is above {TIE_RATE_ALERT:.0%}: the shortlisted "
            "skills below share too many words; sharpen their descriptions or phrases."
        )
    if len(corrections) >= CORRECTION_ALERT:
        out.append(
            f"{len(corrections)} corrections logged: run the awino-triage skill on the "
            "repeated ones; a repeated correction is a harness fix, not a prompt patch."
        )
    if not out:
        out.append("Routing looks healthy on logged turns; no change proposed.")
    return out


def _clip(text: str, n: int = 110) -> str:
    one = " ".join(text.split())
    return one if len(one) <= n else one[: n - 1] + "…"


def render(rows: list[Replay], corrections: list[str], now: datetime | None = None) -> str:
    now = now or datetime.now(UTC)
    total = len(rows) or 1
    routed = sum(1 for r in rows if r.skill)
    ties = sum(1 for r in rows if r.mode == "ask")
    misses = [r for r in rows if r.silent_miss]
    direct = sum(1 for r in rows if r.mode == "direct")
    lines = [
        f"# A.W.I.N.O. reflection {now:%Y-%m-%d}",
        "",
        f"Replayed {len(rows)} logged request(s) through the current router.",
        "",
        "| Outcome | Count | Share |",
        "| --- | --- | --- |",
        f"| routed to a skill | {routed} | {routed / total:.0%} |",
        f"| tie, model picks (ask) | {ties} | {ties / total:.0%} |",
        f"| direct (no mode) | {direct} | {direct / total:.0%} |",
        f"| of which silent misses (long requests) | {len(misses)} | {len(misses) / total:.0%} |",
        "",
        "## Proposed improvements",
        "",
        *[f"{i}. {p}" for i, p in enumerate(proposals(rows, corrections), 1)],
    ]
    if misses:
        lines += ["", "## Silent misses", ""]
        lines += [f"- {_clip(r.prompt)}" for r in misses[:15]]
    tied = [r for r in rows if r.mode == "ask"]
    if tied:
        lines += ["", "## Ties (what the model had to choose between)", ""]
        lines += [f"- {_clip(r.prompt)} -> {', '.join(r.alternatives)}" for r in tied[:15]]
    if corrections:
        lines += ["", "## Recent corrections", ""]
        lines += [f"- {_clip(c)}" for c in corrections[-10:]]
    return "\n".join(lines) + "\n"


REFLECT_EVERY_DAYS = 7
REFLECT_MIN_TURNS = 20


def due(state_root: Path, now: datetime | None = None) -> str | None:
    """A one-line nudge when a reflection is overdue, for the session-start hook.

    Due when the newest report is older than REFLECT_EVERY_DAYS (or none
    exists) and at least REFLECT_MIN_TURNS requests are logged - so a new
    project is not nagged before there is anything to learn from.
    """
    now = now or datetime.now(UTC)
    turns, _ = logged_turns(state_root)
    if len(turns) < REFLECT_MIN_TURNS:
        return None
    reports = sorted((state_root / REFLECTIONS_DIR).glob("*.md"))
    if reports:
        try:
            last = datetime.strptime(reports[-1].stem, "%Y-%m-%d").replace(tzinfo=UTC)
        except ValueError:
            last = None
        if last is not None and (now - last).days < REFLECT_EVERY_DAYS:
            return None
        since = reports[-1].stem
    else:
        since = "never"
    return f"REFLECT DUE  {len(turns)} requests logged, last reflection {since}; run: awino reflect"


def write(state_root: Path, text: str, now: datetime | None = None) -> Path:
    now = now or datetime.now(UTC)
    folder = state_root / REFLECTIONS_DIR
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{now:%Y-%m-%d}.md"
    path.write_text(text, encoding="utf-8")
    return path
