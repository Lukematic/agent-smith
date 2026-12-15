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
            f"{len(misses)} long request(s) produced no mode. Most real work needs none: "
            "score them with a labelled eval (awino reflect --labels) first, and add "
            "skill_catalog.INTENT_PHRASES only for ones labelled with a skill."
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


@dataclass(frozen=True)
class Scored:
    id: str
    split: str
    expected: tuple[str, ...]
    got: str
    correct: bool
    wrong_skill: bool


def score_labels(path: Path, catalog: SkillCatalog, project: Path) -> list[Scored]:
    """Score the router against a labelled JSONL file.

    Each line: ``{"id", "split", "expected": [skill or "direct", ...], "text"}``.
    A route is correct when its skill (or ``direct``) is expected; a tie is
    correct when any tied skill is expected. ``wrong_skill`` marks a route
    that pushed a skill the label does not allow - the costly error, because
    the model is told to load it."""
    rows = [r for r in replay_labelled(path) if r]
    replays = replay([r["text"] for r in rows], catalog, project)
    out: list[Scored] = []
    for row, rep in zip(rows, replays, strict=True):
        want = tuple(str(x) for x in row.get("expected") or ["direct"])
        if rep.mode == "ask" and rep.alternatives:
            got, good = (
                "ask:" + ",".join(rep.alternatives),
                any(a in want for a in rep.alternatives),
            )
        elif rep.skill:
            got, good = rep.skill, rep.skill in want
        else:
            got, good = "direct", "direct" in want
        out.append(
            Scored(
                str(row.get("id")),
                str(row.get("split") or "all"),
                want,
                got,
                good,
                got != "direct" and not good,
            )
        )
    return out


def replay_labelled(path: Path) -> list[dict]:
    out: list[dict] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if raw and not raw.startswith("#"):
            out.append(json.loads(raw))
    return out


def render_scores(scored: list[Scored]) -> str:
    lines = ["| Split | Correct | Wrong skill pushed |", "| --- | --- | --- |"]
    for split in [*sorted({s.split for s in scored}), "all"]:
        part = [s for s in scored if split in ("all", s.split)]
        if not part:
            continue
        ok = sum(s.correct for s in part)
        bad = sum(s.wrong_skill for s in part)
        lines.append(f"| {split} | {ok}/{len(part)} ({ok / len(part):.0%}) | {bad}/{len(part)} |")
    misses = [s for s in scored if not s.correct]
    if misses:
        lines += ["", "Misses (id: got -> expected):"]
        lines += [f"- {s.id}: {s.got} -> {' or '.join(s.expected)}" for s in misses]
    return "\n".join(lines) + "\n"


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
