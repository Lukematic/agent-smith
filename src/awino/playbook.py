"""Playbook: written orders that fire on session events.

The human should run one word, not remember forty commands. `awino best` runs
the `session-start` order; `gate close` fires `task-close`; `awino best --end`
fires `session-end`. The order per event is data, shipped with defaults and
overridable per project in `<state>/playbook.json`, so "what happens when" is a
file you can read and edit rather than a persona's habit.

Two steps carry the teaching methods the human asked for, wired to real work:

- `walkthrough` renders the most recently closed run as a teach-back page -
  what was asked, which files changed, which gates ran and what they proved,
  the lesson recorded - so understanding is offered every time work lands, not
  when someone remembers to ask.
- `grill-offer` derives three questions from that run (the "find my blind
  spots" method) and prints them; answering is the human's move.

`mission-refresh` regenerates MISSION.md from current answers and open Seeds,
which is what makes the Heilmeier document live rather than touched-once.

`mission-brief` revisits the live mission at session start -- objective plus
success criteria, with whether the mission is measurable -- so the session's
work stays measured against it from the first minute, not just at loop close.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path

from awino import heilmeier
from awino.enforce import Ledger
from awino.paths import project_state_dir

DEFAULT_PLAYBOOK: dict[str, list[str]] = {
    "session-start": ["start", "mission-brief", "mission-gap", "next-seed"],
    "task-close": ["walkthrough", "grill-offer", "mission-refresh"],
    "session-end": ["summary", "lesson-check", "mission-refresh"],
}

StepFn = Callable[["Context"], list[str]]

# Which canonical skill each step draws on. "direct" means the step is plain
# ledger/state reading with no skill procedure behind it. Validated by tests
# against the real catalog, so a step cannot claim a skill that does not exist.
STEP_SKILLS: dict[str, str] = {
    "start": "direct",
    "mission-brief": "direct",
    "mission-gap": "awino-discover",
    "next-seed": "direct",
    "walkthrough": "awino-consult",
    "grill-offer": "awino-consult",
    "mission-refresh": "awino-discover",
    "summary": "direct",
    "lesson-check": "awino-memory",
}

_CLASS_FOR_SKILL: dict[str, str] = {
    "awino-debug": "bugfix",
    "awino-triage": "bugfix",
    "awino-rpi": "code-change",
    "awino-delegate": "code-change",
    "awino-ralph": "code-change",
    "awino-author-agent": "authoring",
    "awino-author-tool": "authoring",
    "awino-consult": "question",
    "awino-evidence": "research",
    "awino-discover": "research",
    "awino-config-review": "research",
    "awino-visualize": "question",
    "awino-critique": "question",
    "awino-decide": "question",
    "awino-kaizen": "question",
    "awino-brain": "question",
    "awino-deepplan": "question",
    "awino-memory": "question",
    "awino-self-update": "question",
    "awino-reproducibility": "code-change",
    "awino-bootstrap": "code-change",
}


class Context:
    def __init__(self, state_root: Path, project: Path, ledger: Ledger, open_seeds: list[str]):
        self.state_root = state_root
        self.project = project
        self.ledger = ledger
        self.open_seeds = open_seeds


def _last_closed_run(ledger: Ledger) -> str | None:
    runs_dir = ledger.state_root / "run"
    if not runs_dir.is_dir():
        return None
    closed: list[tuple[str, str]] = []
    for meta in runs_dir.glob("*/run.json"):
        try:
            data = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if data.get("terminal_state") == "complete" or data.get("closed_at"):
            closed.append((str(data.get("closed_at") or data.get("opened_at")), data["run_id"]))
    if not closed:
        # fall back to the most recent run with any recorded evidence
        latest = sorted(runs_dir.glob("*/run.json"), key=lambda p: p.stat().st_mtime)
        return latest[-1].parent.name if latest else None
    return sorted(closed)[-1][1]


def walkthrough(ledger: Ledger, run_id: str) -> str:
    run = ledger.load(run_id)
    evidence = ledger.evidence(run_id)
    lines = [
        f"# Walkthrough - run {run_id}",
        "",
        f"**Asked:** {run.objective}",
        f"**Task class:** {run.task_class}",
        "",
        "## What changed",
        "",
    ]
    lines += [f"- `{p}`" for p in run.file_scope] or ["- (no files in scope)"]
    lines += ["", "## What was proven", ""]
    seen: set[str] = set()
    for item in evidence:
        if item.gate in seen:
            continue
        seen.add(item.gate)
        verdict = "passed" if item.passed else "FAILED"
        lines.append(f"- **{item.gate}** {verdict}: `{item.command[:90]}`")
    if not evidence:
        lines.append("- (no evidence recorded)")
    lessons = ledger.state_root / "memory" / "lessons.md"
    if lessons.is_file():
        last = [
            ln for ln in lessons.read_text(encoding="utf-8").splitlines() if ln.startswith("- [")
        ]
        if last:
            lines += ["", "## Lesson recorded", "", last[-1]]
    lines += ["", "## Grill me", ""]
    lines += [f"{i}. {q}" for i, q in enumerate(grill_questions(ledger, run_id), 1)]
    return "\n".join(lines) + "\n"


def grill_questions(ledger: Ledger, run_id: str) -> list[str]:
    """Three questions derived from the run - easy to hard - to expose gaps."""
    run = ledger.load(run_id)
    files = run.file_scope or ["the changed code"]
    first = files[0]
    gates = [str(g) for g in run.required] or ["the tests"]
    return [
        f"In one sentence, what was wrong before this change to {first}, and how would you have noticed it?",
        f"Which gate ({', '.join(gates)}) would fail first if this change were reverted, and why that one?",
        "What is the simplest input that would still pass every gate here but be wrong? If you cannot name one, which gate is missing?",
    ]


def _step_start(ctx: Context) -> list[str]:
    inspected = ctx.ledger.inspect_current()
    active = inspected.run_id if inspected.status == "active" else "none"
    return [f"active run: {active}", f"open seeds: {len(ctx.open_seeds)}"]


def _step_mission_gap(ctx: Context) -> list[str]:
    cat = heilmeier.load(ctx.state_root)
    gap = cat.next_gap()
    answered = sum(1 for q in heilmeier.QUESTIONS if cat.answers.get(q.key, "").strip())
    out = [f"heilmeier {answered}/8; exams wired: {len(cat.exam_commands_valid())}"]
    if gap is not None:
        out.append(f"QUESTION  [{gap.key}] {gap.text}  (stance: {gap.stance})")
        out.append(f'          awino mission --set "{gap.key}=<answer>"')
    return out


def _step_mission_brief(ctx: Context) -> list[str]:
    """Revisit the live mission at session start: objective, success
    criteria, and whether the mission is measurable.

    Compact -- one line per fact -- so the operator sees the goal and how
    it's measured before anything else runs. A session that cannot say how
    it will know it reached the goal is asked to fix the mission first.
    """
    cat = heilmeier.load(ctx.state_root)
    objective = cat.answers.get("objective", "").strip()
    criteria = heilmeier.success_criteria(cat)
    out = ["MISSION  (revisiting the live mission before work starts)"]
    out.append(f"  objective: {objective or '(none on file)'}")
    if criteria:
        out.append(f"  success criteria ({len(criteria)}):")
        out += [f"    - {criterion}" for criterion in criteria]
    else:
        out.append("  success criteria: (none -- the mission is not measurable yet)")
    missing = heilmeier.missing_mission_fields(cat)
    if missing:
        out.append(f"  measurable: no (missing: {', '.join(missing)})")
        out.append(
            '  fix: awino mission --set "objective=<one sentence>"; '
            'awino mission --set "exams=<claim> -> <verify command>"'
        )
    else:
        out.append("  measurable: yes")
    return out


def _step_next_seed(ctx: Context) -> list[str]:
    return [f"next: {ctx.open_seeds[0]}"] if ctx.open_seeds else ["next: no open seeds"]


def _step_walkthrough(ctx: Context) -> list[str]:
    run_id = _last_closed_run(ctx.ledger)
    if run_id is None:
        return ["no closed run to walk through"]
    path = ctx.state_root / "WALKTHROUGH.md"
    path.write_text(walkthrough(ctx.ledger, run_id), encoding="utf-8")
    return [f"walkthrough written: {path}", f"run: {run_id}"]


def _step_grill_offer(ctx: Context) -> list[str]:
    run_id = _last_closed_run(ctx.ledger)
    if run_id is None:
        return ["no closed run to grill on"]
    return ["Grill me (answer any, I stop you at the first gap):"] + [
        f"  {i}. {q}" for i, q in enumerate(grill_questions(ctx.ledger, run_id), 1)
    ]


def _step_mission_refresh(ctx: Context) -> list[str]:
    cat = heilmeier.load(ctx.state_root)
    path = heilmeier.render(ctx.state_root, cat, open_seeds=ctx.open_seeds)
    return [f"MISSION.md refreshed: {path}"]


def _step_summary(ctx: Context) -> list[str]:
    run_id = _last_closed_run(ctx.ledger)
    return [f"last run: {run_id or 'none'}", f"open seeds: {len(ctx.open_seeds)}"]


def _step_lesson_check(ctx: Context) -> list[str]:
    lessons = ctx.state_root / "memory" / "lessons.md"
    if not lessons.is_file():
        return ["no lessons file yet - if something durable was learned, write it now"]
    count = sum(
        1 for ln in lessons.read_text(encoding="utf-8").splitlines() if ln.startswith("- [")
    )
    return [
        f"lessons recorded: {count}. If nothing durable was learned this sitting, say so explicitly."
    ]


STEPS: dict[str, StepFn] = {
    "start": _step_start,
    "mission-brief": _step_mission_brief,
    "mission-gap": _step_mission_gap,
    "next-seed": _step_next_seed,
    "walkthrough": _step_walkthrough,
    "grill-offer": _step_grill_offer,
    "mission-refresh": _step_mission_refresh,
    "summary": _step_summary,
    "lesson-check": _step_lesson_check,
}


def load_playbook(state_root: Path) -> dict[str, list[str]]:
    book = {k: list(v) for k, v in DEFAULT_PLAYBOOK.items()}
    override = state_root / "playbook.json"
    if override.is_file():
        data = json.loads(override.read_text(encoding="utf-8"))
        for event, steps in data.items():
            for step in steps:
                if step not in STEPS:
                    raise ValueError(f"unknown step {step!r} in playbook event {event!r}")
            book[event] = list(steps)
    return book


def run_event(
    event: str, state_root: Path, project: Path, *, ledger: Ledger, open_seeds: list[str]
) -> list[str]:
    book = load_playbook(state_root)
    if event not in book:
        raise ValueError(f"unknown event {event!r}; known: {', '.join(book)}")
    ctx = Context(state_root, project, ledger, open_seeds)
    out: list[str] = []
    for step in book[event]:
        out.append(f"[{step}] skill={STEP_SKILLS.get(step, 'direct')}")
        out += [f"  {ln}" for ln in STEPS[step](ctx)]
    return out


def elevator(
    request: str,
    state_root: Path,
    project: Path,
    *,
    ledger: Ledger,
    catalog,
) -> list[str]:
    """The operator: take the human's words, name the floor, and guide them there.

    Locate (where are we), route (which skill, deterministically), stance
    (how the words ask to be answered), recall (what we learned doing this
    before), preflight (is it safe to go), then the exact next commands - or
    one question when routing is genuinely ambiguous. Nothing is spawned;
    this is the operator pointing, not pressing.
    """
    from awino import dispatch, recall, stance

    out: list[str] = []
    inspected = ledger.inspect_current()
    active = inspected.run_id if inspected.status == "active" else "none"
    out.append(f"HERE  project={project.name}  active_run={active}")

    current = stance.load_default(project)
    detected = stance.detect(request)
    if detected is not None and detected.name != current:
        out.append(f"STANCE  -> {detected.name} ({detected.trigger_description})")

    decision = dispatch.decide(request, catalog)
    if decision.confidence != "high" or decision.skill is None:
        out.append(f"QUESTION  {decision.question or decision.rationale}")
        return out
    skill = decision.skill.name
    out.append(f"FLOOR  {skill}  ({decision.rationale})")

    seen: set[str] = set()
    from awino.paths import AwinoPaths

    home_lessons = AwinoPaths.discover().root / "memory" / "lessons.md"
    for lessons in (
        state_root / "memory" / "lessons.md",
        project_state_dir(project) / "memory" / "lessons.md",
        home_lessons,
    ):
        for hit in recall.recall_lessons(lessons, request):
            if hit not in seen:
                seen.add(hit)
                out.append(f"RECALL  {hit[:140]}")

    task_class = _CLASS_FOR_SKILL.get(skill, "code-change")
    if task_class == "question":
        out.append(f"NEXT  load skill {skill} and answer directly; no run needed for a question")
        return out
    next_cmd = f'awino gate open {task_class} "<objective in your words>" --scope <files>'
    save_intent(state_root, request, skill, next_cmd)
    out.append(f"NEXT  {next_cmd}")
    out.append(f'      awino floor open "{request[:80]}" --scope <files>   # routes to {skill}')
    out.append("      (execute the printed prompt here, then) awino floor close")
    out.append("      awino gate close   # walks you through it and grills you")
    return out


# ── Intent memory: what the elevator last routed, carried across sittings ──
#
# Without this, `awino best "<request>"` names a floor and forgets it the moment
# the process exits; the next `awino best` starts from zero and the human
# re-explains. The intent is one small JSON file in the state root, written on a
# successful route, shown at session-start, and cleared when work lands.

_INTENT_FILE = "intent.json"


def save_intent(state_root: Path, request: str, floor: str, next_command: str) -> None:
    payload = {"request": request, "floor": floor, "next": next_command}
    state_root.mkdir(parents=True, exist_ok=True)
    (state_root / _INTENT_FILE).write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_intent(state_root: Path) -> dict[str, str] | None:
    path = state_root / _INTENT_FILE
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) and data.get("floor") else None


def clear_intent(state_root: Path) -> None:
    path = state_root / _INTENT_FILE
    if path.exists():
        path.unlink()


def _step_carry_intent(ctx: Context) -> list[str]:
    intent = load_intent(ctx.state_root)
    if intent is None:
        return ['no open intent - say what you want: awino best "<request>"']
    return [
        f"CARRYING  floor={intent['floor']}  request={intent['request'][:90]}",
        f"NEXT  {intent['next']}",
    ]


def _step_clear_intent(ctx: Context) -> list[str]:
    had = load_intent(ctx.state_root) is not None
    clear_intent(ctx.state_root)
    return ["intent cleared: work landed" if had else "no intent to clear"]


STEPS["carry-intent"] = _step_carry_intent
STEPS["clear-intent"] = _step_clear_intent
STEP_SKILLS["carry-intent"] = "direct"
STEP_SKILLS["clear-intent"] = "direct"
DEFAULT_PLAYBOOK["session-start"].insert(1, "carry-intent")
DEFAULT_PLAYBOOK["task-close"].append("clear-intent")


# ── memory-write: session-end working-memory deltas ──────────────────────────
#
# The session-end order writes the facts/decisions deltas: session notes
# recorded --as fact are promoted to .awino/facts.md (durable, append-only),
# and this session's corrections run through the user-model learning rules.
# Promotion is tracked in memory_promoted.json so a repeated session-end
# (buddy --fix catch-up, then best --end) never double-records.

_PROMOTED_FILE = "memory_promoted.json"


def _promoted_turns(state_root: Path) -> set[str]:
    path = state_root / _PROMOTED_FILE
    if not path.is_file():
        return set()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return set()
    promoted = data.get("promoted") if isinstance(data, dict) else None
    return set(promoted) if isinstance(promoted, list) else set()


def _save_promoted_turns(state_root: Path, promoted: set[str]) -> None:
    path = state_root / _PROMOTED_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"promoted": sorted(promoted)}, indent=2) + "\n",
        encoding="utf-8",
        newline="",
    )


def _step_memory_write(ctx: Context) -> list[str]:
    from awino import session_log, session_state, working_memory

    session = session_state.load(ctx.state_root)
    if session is None:
        return ["no active session: memory deltas skipped"]
    sid = session.session_id
    promoted = _promoted_turns(ctx.state_root)
    lines: list[str] = []

    store = working_memory.Facts(ctx.state_root)
    for ask in session_log.facts(ctx.state_root, sid):
        key = f"{sid}:{ask.turn}"
        if key in promoted:
            continue
        fact_id = store.append(ask.text)
        promoted.add(key)
        lines.append(f"fact recorded: {fact_id} -- {ask.text[:80]}")

    pending = [
        ask
        for ask in session_log.corrections(ctx.state_root, sid)
        if f"{sid}:{ask.turn}" not in promoted
    ]
    if pending:
        model = working_memory.UserModel.load()
        before = len(model.get("learned", []))
        if working_memory.UserModel.apply_corrections(model, [ask.text for ask in pending]):
            working_memory.UserModel.save(model)
            for entry in model.get("learned", [])[before:]:
                if entry.get("skipped"):
                    continue
                lines.append(f"user model: {entry['rule']} set {entry['field']}={entry['to']!r}")
        for ask in pending:
            promoted.add(f"{sid}:{ask.turn}")

    _save_promoted_turns(ctx.state_root, promoted)
    return lines or ["no memory deltas this session"]


STEPS["memory-write"] = _step_memory_write
STEP_SKILLS["memory-write"] = "direct"
DEFAULT_PLAYBOOK["session-end"].append("memory-write")
