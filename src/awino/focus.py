"""Focus: keep the agent and the human on the mission, every turn.

0.9.6 knew the mission, the open run and the next Seed, but printed them only
when the model chose to run ``awino best``. In 64 real requests it never did:
no mission was set, no task was tracked, no question was asked. This module
puts that state in front of every prompt and decides when the agent must ask
the human something, so focus no longer depends on the model remembering.

Two parts, both deterministic:

  - ``gather`` + ``block``: a FOCUS block of at most six short lines: the
    mission, the open run's objective, the in-progress and next tasks by
    priority, and the tracker state.
  - ``due``: at most ONE question trigger per turn, highest first:
    correction -> mission -> tracker -> plan -> cadence. Only
    "understand" (an open run waiting on its brief) holds the turn at Stop;
    the rest guide the reply without interrupting the conversation.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from awino import heilmeier, onboarding
from awino.seeds import Issue, Seeds

STATE_FILE = "focus-state.json"
# A checkpoint question after this many turns in which the agent asked nothing.
QUIZ_EVERY = 5
# Modes where the work is being shaped: a misunderstanding here costs the most.
PLAN_MODES = frozenset({"deep-plan", "build"})
# Modes where the human is still making sense of something. Their question must
# be about *their* problem, never about A.W.I.N.O.'s own setup.
UNDERSTAND_MODES = frozenset({"brain", "discover"})
NEXT_SHOWN = 3

# Anchored at the start: "no, ...", "that's not it", "I meant ...". Only the
# opening of a message reads as a correction; "no" mid-sentence does not.
_CORRECTION = re.compile(
    r"^\s*(no\b(?!\s*(problem|worries|rush|need|thanks|thank|idea|hurry|biggie|clue)\b)|"
    r"nope\b(?!,?\s*(all good|thanks|that'?s (it|all|fine|good)))|not (that|this|what)\b|"
    r"that'?s not\b|thats not\b|wrong\b|i (said|meant|asked)\b|"
    r"actually\b(?!,?\s*(that'?s|thats|this is|it'?s|its|i) (\w+ )?(great|good|fine|perfect|nice|love|like))|"
    r"stop (doing|saying|asking|adding|making|telling|using|that|it)\b|"
    r"you (missed|forgot|ignored|didn'?t)\b|that'?s wrong|not quite\b)",
    re.I,
)


@dataclass(frozen=True)
class Focus:
    mission: str = ""
    mission_confirmed: bool = False
    run_id: str = ""
    run_objective: str = ""
    tracker: bool = False
    tracker_note: str = ""
    now: tuple[Issue, ...] = ()
    next: tuple[Issue, ...] = ()
    open_count: int = 0
    mission_question: str = ""
    mission_record: str = ""
    # The active run's task brief (0.9.11): why and what it changes once
    # confirmed; otherwise the next question to ask, or ready to confirm.
    task_why: str = ""
    task_changes: str = ""
    brief_next: str = ""
    brief_heading: str = ""
    brief_ready: bool = False
    brief_path: str = ""
    # Unticked items in the project's own checklist, when Seeds is not used.
    checklist: str = ""
    todo: tuple[str, ...] = ()


@dataclass
class FocusState:
    session_id: str = ""
    turns_since_question: int = 0
    asked: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Quiz:
    trigger: str
    instruction: str

    def as_dict(self) -> dict:
        return {"trigger": self.trigger, "instruction": self.instruction}


def is_correction(text: str) -> bool:
    return bool(_CORRECTION.match(text or ""))


def _issue(issue: Issue) -> str:
    return f"{issue.id} P{issue.priority} {issue.title}"


CHECKLISTS = ("TODO.md", "BACKLOG.md", "TASKS.md", "PLAN.md", "docs/TODO.md")
_OPEN_ITEM = re.compile(r"^\s*[-*] \[ \] +(.+)$", re.M)


def checklist(project_root: Path) -> tuple[str, tuple[str, ...]]:
    """The first project checklist with unticked items, and those items."""
    for name in CHECKLISTS:
        try:
            text = (project_root / name).read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        items = tuple(m.strip() for m in _OPEN_ITEM.findall(text))
        if items:
            return name, items
    return "", ()


def gather(state_root: Path, project_root: Path, *, seeds: Seeds | None = None) -> Focus:
    """Read the mission, open run and tasks. Never raises: missing pieces are blank."""
    from awino.enforce import Ledger

    intent = None
    try:
        intent = onboarding.load(project_root)
    except Exception:
        intent = None
    confirmed = bool(intent and intent.source == "confirmed" and intent.confirmed_at)
    mission = ""
    try:
        mission = heilmeier.load(state_root).answers.get("objective", "").strip()
    except Exception:
        mission = ""
    if not mission and intent is not None:
        mission = (intent.mission or "").strip()

    question, record = "", ""
    if not confirmed:
        try:
            draft = intent or onboarding.ProjectIntent(mission=mission)
            frontier = onboarding.frontier(draft)
        except Exception:
            frontier = []
        if frontier:
            question = frontier[0].prompt
            record = f'awino onboard --set {frontier[0].key}="<their answer>"'
        else:
            record = "awino onboard --confirm"

    run_id = run_objective = ""
    brief: dict = {}
    try:
        ledger = Ledger(state_root)
        current = ledger.inspect_current()
        paused = current.run is not None and current.run.terminal_state == "paused"
        if current.status == "active" and current.run is not None and not paused:
            run_id, run_objective = current.run.run_id, current.run.objective
            brief = _brief_focus(ledger, current.run)
    except Exception:
        pass

    tracker = seeds if seeds is not None else Seeds(project_root)
    now: list[Issue] = []
    upcoming: list[Issue] = []
    open_count, present, note = 0, False, ""
    try:
        present = tracker.initialized
    except Exception:
        present = False
    if present:
        try:
            issues = [i for i in tracker.list_open(limit=50) if i.open]
            open_count = len(issues)
            ordered = sorted(issues, key=lambda i: (i.priority, i.id))
            now = [i for i in ordered if i.status == "in_progress"]
            upcoming = [i for i in ordered if i.status != "in_progress"][:NEXT_SHOWN]
        except Exception:
            note = "unavailable right now"
    listed, todo = ("", ()) if present else checklist(project_root)
    return Focus(
        checklist=listed,
        todo=todo,
        mission=mission,
        mission_confirmed=confirmed,
        run_id=run_id,
        run_objective=run_objective,
        tracker=present,
        tracker_note=note,
        now=tuple(now),
        next=tuple(upcoming),
        open_count=open_count,
        mission_question=question,
        mission_record=record,
        **brief,
    )


def brief_pending(state_root: Path) -> bool:
    """Whether the active run still waits on its task brief. Never raises."""
    from awino.enforce import Ledger

    try:
        ledger = Ledger(state_root)
        current = ledger.inspect_current()
        if current.status != "active" or current.run is None:
            return False
        if current.run.terminal_state == "paused":
            return False
        brief = _brief_focus(ledger, current.run)
    except Exception:
        return False
    return bool(brief.get("brief_heading") or brief.get("brief_ready"))


def _short(text: str, limit: int = 160) -> str:
    return text if len(text) <= limit else text[: limit - 3].rstrip() + "..."


def _brief_focus(ledger, run) -> dict:
    """What FOCUS shows about the active run's task brief."""
    from awino import mission_brief

    if "understood" not in run.required:
        return {}
    path = mission_brief.brief_path(ledger.run_dir(run.run_id))
    text = path.read_text(encoding="utf-8") if path.is_file() else ""
    confirmed = any(e.gate == "understood" and e.passed for e in ledger.evidence(run.run_id))
    if confirmed:
        why = mission_brief.field(text, "Why it matters") or mission_brief.field(text, "Goal")
        changes = mission_brief.field(text, "What solving it changes") or mission_brief.field(
            text, "Done when"
        )
        return {"task_why": _short(why), "task_changes": _short(changes)}
    nxt = mission_brief.next_missing(text, mission_brief.BRIEF)
    if nxt is None:
        return {"brief_ready": True, "brief_path": str(path)}
    return {"brief_next": nxt.question, "brief_heading": nxt.heading, "brief_path": str(path)}


def block(f: Focus) -> list[str]:
    """The FOCUS lines injected before every reply (at most six, plus one rule)."""
    if f.mission:
        mission = f"{f.mission} ({'confirmed' if f.mission_confirmed else 'not confirmed'})"
    else:
        mission = "none on file - read the project to see what it is for; do not ask unprompted"
    lines = [f"FOCUS  mission: {mission}"]
    lines.append(
        f"       plan:    {f'run {f.run_id}: {f.run_objective}' if f.run_id else 'no open run'}"
    )
    if f.task_why:
        lines.append(f"       why:     {f.task_why}")
    if f.task_changes:
        lines.append(f"       changes: {f.task_changes}")
    if f.brief_heading:
        lines.append(f"       brief:   not confirmed; next: {f.brief_heading}")
    elif f.brief_ready:
        lines.append("       brief:   complete, waiting for the human to confirm it")
    if f.tracker:
        if f.tracker_note:
            lines.append(f"       tasks:   Seeds {f.tracker_note}")
        else:
            now = "; ".join(_issue(i) for i in f.now) or "nothing in progress"
            upcoming = "; ".join(_issue(i) for i in f.next) or "nothing ready"
            lines.append(f"       now:     {now}")
            lines.append(f"       next:    {upcoming}  ({f.open_count} open)")
    elif f.todo:
        shown = "; ".join(_short(item, 60) for item in f.todo[:NEXT_SHOWN])
        lines.append(f"       tasks:   {len(f.todo)} open in {f.checklist}: {shown}")
    else:
        lines.append("       tasks:   not tracked (no Seeds tracker in this project)")
    if f.mission or f.run_id or f.now:
        lines.append(
            "Keep the reply moving this forward without announcing it. If the request clearly "
            "belongs elsewhere, offer to park it as a task. When a task is done and verified, "
            "close it (awino work-close <id>) and name the next one."
        )
    return lines


def load_state(state_root: Path, session_id: str) -> FocusState:
    try:
        raw = json.loads((state_root / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    if not isinstance(raw, dict) or raw.get("session_id") != session_id:
        return FocusState(session_id=session_id)
    return FocusState(
        session_id=session_id,
        turns_since_question=int(raw.get("turns_since_question") or 0),
        asked=[str(a) for a in raw.get("asked") or []],
    )


def save_state(state_root: Path, state: FocusState) -> None:
    try:
        state_root.mkdir(parents=True, exist_ok=True)
        (state_root / STATE_FILE).write_text(
            json.dumps(
                {
                    "session_id": state.session_id,
                    "turns_since_question": state.turns_since_question,
                    "asked": state.asked,
                }
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def due(text: str, mode: str, f: Focus, state: FocusState) -> Quiz | None:
    """The one question this turn must end with, or None. Highest trigger wins."""
    planning = mode in PLAN_MODES
    if is_correction(text):
        return Quiz(
            "correction",
            "The human just corrected you. Restate in one line what you now understand "
            "they want, then ask them to confirm that is right.",
        )
    if f.brief_heading:
        return Quiz(
            "understand",
            f'Task brief before the plan. Ask ONE question: "{f.brief_next}" Offer your '
            "proposed answer for them to correct, then write their answer under "
            f"'## {f.brief_heading}' in {f.brief_path}. Do not plan or build yet.",
        )
    if f.brief_ready:
        return Quiz(
            "understand",
            f"The task brief is complete ({f.brief_path}). Show it to the human in plain "
            "words and ask them to confirm or correct it; record their words with: "
            'awino understand confirm --by human --quote "<their words>"',
        )
    if planning and not f.mission_confirmed and "mission" not in state.asked and f.mission_question:
        return Quiz(
            "mission",
            f'This project\'s mission is not confirmed. Ask ONE question: "{f.mission_question}" '
            f"and record their answer with: {f.mission_record}",
        )
    if planning and not f.tracker and "tracker" not in state.asked:
        return Quiz(
            "tracker",
            'Multi-step work with no task tracker. Ask once: "Track these tasks in Seeds '
            'here so we can see what is done and what is next?" (yes -> awino work-init --confirm)',
        )
    if mode in UNDERSTAND_MODES:
        return Quiz(
            "problem",
            "They are working something out. End with the ONE question about their problem "
            "whose answer would change what you do next.",
        )
    if planning:
        return Quiz(
            "plan",
            "Planning turn. End with ONE question that checks you understood their goal: "
            "say back the outcome you are aiming for and ask what you have missed or got wrong.",
        )
    if state.turns_since_question >= QUIZ_EVERY:
        focus_on = f.now[0].title if f.now else (f.mission or "the current work")
        return Quiz(
            "cadence",
            f"Checkpoint: {state.turns_since_question} turns without a question. End with ONE "
            f'question: is "{focus_on}" still the top priority, or has something changed?',
        )
    return None


def note_prompt(state: FocusState, quiz: Quiz | None) -> FocusState:
    """Advance the per-session counters for a new prompt."""
    state.turns_since_question += 1
    if (
        quiz is not None
        and quiz.trigger in {"mission", "tracker"}
        and quiz.trigger not in state.asked
    ):
        state.asked.append(quiz.trigger)
    return state


def note_question(state: FocusState) -> FocusState:
    """The agent asked the human something: the cadence starts again."""
    state.turns_since_question = 0
    return state
