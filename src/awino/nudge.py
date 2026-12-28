"""Nudges: take the lead when the conversation shows something worth saying.

The prompt hook sees what the human types over time, which one reply does not:
the third complaint about the same thing, a choice going round in circles, a
hard-to-undo step taken lightly, a meeting tomorrow, a decision due for review.
``pick`` turns at most one of these into an instruction for the model.

A hint that comes too often is noise, so the limits are strict: never on a turn
that already has a question to settle, once per kind per session, several turns
apart, and a kind that keeps being ignored goes quiet for two weeks. "Stop the
hints" turns them off.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from awino import checkback, session_log

STATE_FILE = "nudges.json"
GAP_TURNS = 5
IGNORED_LIMIT = 3
REST_DAYS = 14
HISTORY_DAYS = 14
HISTORY_FILES = 20
# Question triggers that own the turn; a hint on top would be a second agenda.
_BUSY = frozenset({"correction", "understand", "mission", "tracker", "plan"})

_FRICTION = re.compile(
    r"\b(keeps? (on )?\w+ing|happen\w* again|stuck|fail(s|ed|ing|ures?)?|broken?|breaks|breaking|"
    r"crash(es|ed|ing)?|(is|are|was|goes|went|looks?|came out) wrong|"
    r"(not|isn'?t|aren'?t|stopped|quit) working|(doesn'?t|does not|won'?t|didn'?t) (work|run|load|open)|"
    r"still (not|broken|fail\w*|slow|doesn'?t|isn'?t|won'?t)|every (single )?(time|day|week|morning|month)|"
    r"takes? (me |us )?(forever|too long|ages|hours|all day)|(so|too|really) slow|"
    r"by hand|manually|tedious|same (error|problem|issue|mistake))\b",
    re.I,
)
_CHOICE = re.compile(
    r"\b(should (i|we)|torn between|not sure (if|whether|which)|can'?t decide|"
    r"which (one|option|is better)|on the other hand|maybe (i|we) should|or maybe)\b",
    re.I,
)
# Reaching for new before knowing what is already there.
_REBUILD = re.compile(
    r"\b(rewrit(e|ing) (everything|it all|(the|our|my) (whole|entire) \w+|"
    r"(the|our|my) (app|system|service|codebase|backend|frontend|module|tool|pipeline))|overhaul\w*|"
    r"(start|build|rebuild|redo|rewrite) (\w+ ){0,3}(from scratch|from zero)|start(ing)? over\b|"
    r"(build|create|make|write|develop) (me )?(our|my) own|"
    r"(build|create|make|develop) (me )?(a|another) (brand )?new (\w+ ){0,2}"
    r"(system|tool|app|service|pipeline|framework|platform|library|dashboard)|"
    r"replace (the|our|my) (whole|entire|existing|current))\b",
    re.I,
)
_STAKES = re.compile(
    r"\b(migrat(e|ing) (\w+ ){0,4}(to|from)|switch(ing)? (\w+ ){0,3}over to|go(ing)? live|"
    r"roll(ing)? (it |this )?out to (everyone|all|prod\w*|customers|users)|"
    r"(drop|delete|wipe) (\w+ ){0,3}(tables?|databases?|production|prod)|shut(ting)? (it |this )?down for good|"
    r"sign(ing)? the (contract|deal|agreement)|quit(ting)? my job)\b",
    re.I,
)
_EVENT = r"(meeting|demo|presentation|presenting|pitch|interview|briefing|talk|board review)"
_SOON = (
    r"(today|tonight|tomorrow|this (morning|afternoon|evening|week)|next week|"
    r"(on |this |next )?(mon|tues|wednes|thurs|fri)day|in (an?|\d+|a few|two) (hours?|days?|minutes?))"
)
_AUDIENCE = re.compile(rf"\b{_EVENT}\b.{{0,40}}\b{_SOON}\b|\b{_SOON}\b.{{0,40}}\b{_EVENT}\b", re.I)
_OFF = re.compile(
    r"\b(stop|no more|turn off|enough( with)?|quit)\b.{0,20}\b(hints?|nudg\w+|suggest\w+|tips)\b",
    re.I,
)
_YES = re.compile(
    r"^\s*(yes|yeah|yep|sure|ok(ay)?|please|go (ahead|for it)|do (it|that)|sounds good|"
    r"good (idea|point|catch)|let'?s|helpful)\b",
    re.I,
)
# Words that carry the complaint, not what it is about.
_NOT_A_SUBJECT = frozenset(
    [
        "again",
        "keep",
        "keeps",
        "still",
        "every",
        "time",
        "takes",
        "take",
        "forever",
        "long",
        "slow",
        "crash",
        "crashes",
        "crashed",
        "crashing",
        "working",
        "work",
        "stopped",
        "goes",
        "went",
        "look",
        "looks",
        "came",
        "error",
        "problem",
        "issue",
        "mistake",
        "same",
        "hours",
        "hand",
        "manually",
        "tedious",
        "this",
        "that",
        "with",
        "when",
        "have",
        "does",
        "what",
        "just",
        "really",
        "break",
        "breaks",
        "breaking",
        "broke",
        "broken",
        "fail",
        "fails",
        "failed",
        "failing",
        "happen",
        "happens",
        "happening",
        "wrong",
        "stuck",
        "from",
        "then",
        "them",
        "they",
        "there",
        "here",
        "been",
        "much",
        "always",
        "single",
        "week",
        "month",
        "morning",
        "doing",
        "getting",
        "going",
        "your",
        "make",
        "makes",
        "need",
        "needs",
        "isn",
        "doesn",
    ]
)

REBUILD = (
    "They are reaching for something new. Before building, look at what already does this job here, "
    "or in what they already use. Tell them in two or three sentences what exists, the actual gap, and "
    "the smallest change that closes it. Prefer fixing, then extending or integrating; recommend a "
    "rebuild only with a concrete reason the existing one cannot be fixed. If nothing exists yet or "
    "they have already weighed this, say nothing and go ahead."
)
LEAD = (
    "Do what they asked first. Then take the lead in one or two sentences: {act} "
    "Say it as your own observation, start the first small step rather than offering a menu, and "
    "drop it if they do not pick it up. If it plainly does not fit, stay silent."
)


@dataclass(frozen=True)
class Nudge:
    kind: str  # "stakes", or "recurring:export" when it is about one thing
    instruction: str

    @property
    def family(self) -> str:
        return self.kind.split(":")[0]


def _content_words(text: str) -> set[str]:
    text = re.sub(r"\S*[/\\]\S+|\b\w+\.\w+\b", " ", text)  # a file name is where, not what
    return {w for w in re.findall(r"[a-z]{4,}", text.lower()) if w not in _NOT_A_SUBJECT}


def recent_turns(state_root: Path, now: datetime) -> list[str]:
    """What the human typed lately, across this project's sessions."""
    folder = state_root / "session"
    since = (now - timedelta(days=HISTORY_DAYS)).isoformat()
    files = sorted(folder.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)[-HISTORY_FILES:]
    turns: list[str] = []
    for path in files:
        try:
            asks = session_log._read_all(path)
        except (OSError, ValueError, TypeError):
            continue
        turns.extend(a.text for a in asks if a.kind == "user_turn" and a.ts >= since)
    return turns


def recurring_subject(prompt: str, earlier: list[str]) -> str | None:
    """What they keep running into: a word shared with two earlier complaints."""
    if not _FRICTION.search(prompt):
        return None
    mine = _content_words(prompt)
    # Pasting the same message twice is one complaint, not two.
    before = {t.strip().lower() for t in earlier} - {prompt.strip().lower()}
    counts = Counter(w for t in before if _FRICTION.search(t) for w in _content_words(t) & mine)
    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    return ranked[0][0] if ranked and ranked[0][1] >= 2 else None


def _signals(
    prompt: str, skill: str | None, state_root: Path, session: list[str], now: datetime
) -> Iterator[Nudge]:
    """Everything worth saying now, most useful first."""
    item = checkback.due(state_root, now.date())
    if item is not None:
        yield Nudge(
            f"checkback:{item.id}",
            f'On {item.made} they made this {item.kind}: "{item.what}", expecting "{item.expect}". '
            "Today is the day to look. After doing what they asked, ask how it turned out, then record it: "
            f'awino checkback close {item.id} --verdict right|wrong|mixed --result "<their words>"',
        )
    if skill != "awino-kaizen":
        subject = recurring_subject(prompt, recent_turns(state_root, now))
        if subject:
            yield Nudge(
                f"recurring:{subject}",
                LEAD.format(
                    act=f'they have hit trouble with "{subject}" at least three times lately. Point out the '
                    "pattern, find the likeliest single cause in what exists, and propose the one smallest "
                    "change there that would stop it coming back, not something new (awino-kaizen)."
                ),
            )
    if _CHOICE.search(prompt) and sum(bool(_CHOICE.search(t)) for t in session) >= 2:
        yield Nudge(
            "circling",
            LEAD.format(
                act="they have been weighing this for several turns. Stop adding options: make the call you "
                "would make, give the main reason and the smallest test that would prove it wrong "
                "(awino-decide)."
            ),
        )
    if _REBUILD.search(prompt):
        yield Nudge("rebuild", REBUILD)
    if skill != "awino-decide" and _STAKES.search(prompt):
        yield Nudge(
            "stakes",
            LEAD.format(
                act="this step is hard to undo. Name the most likely way it goes wrong here and the cheapest "
                "safeguard or trial run before it (awino-decide has the fuller check)."
            ),
        )
    if skill not in {"awino-brain", "awino-critique"} and _AUDIENCE.search(prompt):
        yield Nudge(
            "audience",
            LEAD.format(
                act="they are about to face an audience. Give them the one sentence they should open with and "
                "the hardest question they are likely to get."
            ),
        )


def for_message(prompt: str, *, skill: str | None, mode: str, state_root: Path, project: Path):
    """The hint for a host with no hooks (Kilo, Cline, Codex, ...).

    Those agents run ``awino header --prompt`` on each message, so this also
    remembers the message, as the prompt hook does. They pass no session id: a
    day counts as one."""
    from awino import focus

    session_id = f"local-{datetime.now(UTC).date().isoformat()}"
    question = focus.due(
        prompt, mode, focus.gather(state_root, project), focus.load_state(state_root, session_id)
    )
    found = pick(
        prompt,
        skill=skill,
        quiz=question.trigger if question else None,
        state_root=state_root,
        session_id=session_id,
    )
    session_log.append(state_root, session_id, "user_turn", prompt)
    return found


def load(state_root: Path) -> dict:
    try:
        raw = json.loads((state_root / STATE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _save(state_root: Path, state: dict) -> None:
    state_root.mkdir(parents=True, exist_ok=True)
    (state_root / STATE_FILE).write_text(json.dumps(state, indent=2), encoding="utf-8")


def set_off(state_root: Path, off: bool) -> None:
    _save(state_root, {**load(state_root), "off": off})


def pick(
    prompt: str,
    *,
    skill: str | None,
    quiz: str | None,
    state_root: Path,
    session_id: str,
    now: datetime | None = None,
) -> Nudge | None:
    """The one hint for this turn, or None. Records what it showed."""
    now = now or datetime.now(UTC)
    state = load(state_root)
    if _OFF.search(prompt):
        _save(state_root, {**state, "off": True, "pending": None})
        return Nudge(
            "off", "Hints are now off. Say so in one line; 'awino nudge on' brings them back."
        )
    if state.get("off"):
        return None

    here = state.get("session") or {}
    if here.get("id") != session_id:
        here = {"id": session_id, "turn": 0, "last": None, "shown": []}
    here["turn"] += 1
    ignored = dict(state.get("ignored") or {})
    rest = dict(state.get("rest") or {})
    pending = state.get("pending")
    if pending:  # how did the last hint land?
        ignored[pending] = 0 if _YES.search(prompt) else ignored.get(pending, 0) + 1
        if ignored[pending] >= IGNORED_LIMIT:
            ignored[pending] = 0
            rest[pending] = (now.date() + timedelta(days=REST_DAYS)).isoformat()

    found = None
    spaced = here["last"] is None or here["turn"] - here["last"] >= GAP_TURNS
    if spaced and quiz not in _BUSY:
        path = session_log.log_path(state_root, session_id)
        session = [a.text for a in session_log._read_all(path) if a.kind == "user_turn"]
        today = now.date().isoformat()
        for signal in _signals(prompt, skill, state_root, session, now):
            if signal.kind not in here["shown"] and rest.get(signal.family, "") <= today:
                found = signal
                break
    if found:
        here["last"] = here["turn"]
        here["shown"].append(found.kind)
    # A due check-back is the human's own promise, so it never goes quiet.
    waiting = found.family if found and found.family != "checkback" else None
    _save(
        state_root,
        {"off": False, "session": here, "ignored": ignored, "rest": rest, "pending": waiting},
    )
    return found
