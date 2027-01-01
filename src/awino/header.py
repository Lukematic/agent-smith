"""The A.W.I.N.O. status header, rendered from harness facts only.

One renderer serves the UserPromptSubmit hook, SessionStart, and
``awino header [--prompt TEXT]`` (for hosts without a hook). The model copies
the line verbatim; it never fills the placeholders itself.

    [A.W.I.N.O. | mode: <m> | loop: <l> | run: <r> | knowledge: <n>/3 | stance: <s>]

with ``| skill: <name>`` appended when the open run recorded one as loaded.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from pathlib import Path

from awino import stance
from awino.skill_catalog import STRONG_INTENT, SkillCatalog, intent_scores, mode_for_skill

BEGIN = "Begin your reply with this exact line: "

# Text the harness or the host wrote, which a human may paste back: status
# headers, skill names, pasted blocks and IDE context. Routing on it is how a
# quoted "awino-debug" sent a question about routing to the debug skill.
_QUOTED = re.compile(
    r"\[A\.W\.I\.N\.O\.[^\]\n]*\]"
    r"|\bawino:awino-[a-z][a-z-]*|\bawino-[a-z][a-z-]*"
    r"|<pasted_content\b[^>]*>.*?(?:</pasted_content[^>]*>|\Z)"
    r"|<ide_[a-z_]+>.*?(?:</ide_[a-z_]+>|\Z)",
    re.S | re.I,
)
# Prompts the host submits on the agent's behalf, never typed by the human.
_HOST_EVENTS = ("<task-notification",)


def strip_quoted(text: str) -> str:
    """``text`` without quoted harness output, pasted blocks or IDE context."""
    return _QUOTED.sub(" ", text or "")


def is_host_event(text: str) -> bool:
    """Whether a submitted prompt is a host event (a background task
    finishing), not something the human typed."""
    return (text or "").lstrip().startswith(_HOST_EVENTS)


@dataclass(frozen=True)
class HeaderFacts:
    mode: str = "direct"
    loop: str = "direct"
    run: str = "none"
    knowledge: int = 0
    stance: str = "advisor"
    skill: str | None = None
    alternatives: tuple[str, ...] = ()
    question: str | None = None
    detected_stance: bool = False
    # A skill the open run's ledger says was loaded; ``skill`` is only a hint.
    loaded: str | None = None


def facts(
    state_root: Path,
    project_root: Path,
    *,
    prompt: str | None = None,
    catalog: SkillCatalog | None = None,
    plan_id: str | None = None,
) -> HeaderFacts:
    from awino.controller import PlanController
    from awino.enforce import Ledger
    from awino.knowledge import KnowledgeStore, accounting_key_for
    from awino.paths import AwinoPaths

    run_id, loop = "none", "direct"
    ctl = None
    plan_skill: str | None = None
    current = stance.load_default(project_root)
    if plan_id:
        with contextlib.suppress(Exception):
            ctl = PlanController.load(state_root, plan_id)
    else:
        cur = Ledger(state_root).inspect_current()
        if cur.status == "active" and cur.run and cur.run.terminal_state != "paused":
            run_id, loop = cur.run.run_id, cur.run.loop
            with contextlib.suppress(Exception):
                ctl = PlanController.load(state_root, f"machine-{run_id}")
    if ctl is not None:
        snap = ctl.status_snapshot()
        if snap.get("stance_status"):
            current = snap["stance_status"]["stance"]
        if snap.get("skill_status"):
            plan_skill = snap["skill_status"]["skill"]

    mode, skill, alts, question, detected_flag = "direct", plan_skill, (), None, False
    text = (prompt or "").strip()
    if text:
        detected = stance.detect(text)
        if detected is not None:
            current, detected_flag = detected.name, True
        if catalog is not None:
            research_words = detected is not None and detected.name == "research-intake"
            mode, skill, alts, question = _route(
                strip_quoted(text), catalog, research_words, plan_skill
            )

    k_count = 0
    with contextlib.suppress(Exception):
        paths = AwinoPaths.discover(state_root.parent)
        # The same key `awino fetch` charges, so the count is what was opened
        # for this task (0.9.8 read a key nothing wrote, through len(int)).
        store = KnowledgeStore(paths, accounting_key=accounting_key_for(state_root))
        k_count = store.opened

    return HeaderFacts(
        mode, loop, run_id, k_count, current, skill, alts, question, detected_flag, plan_skill
    )


# Requests at or under this many words that tie with no intent phrase are
# small talk or a one-liner: answer directly. Longer ones are work.
SHORT_REQUEST_WORDS = 8
SHORTLIST = 3


def _short(text: str) -> bool:
    return len(text.split()) <= SHORT_REQUEST_WORDS


def _shortlist(alts: tuple[str, ...]) -> tuple[str, ...]:
    """Canonical awino-* skills first (stable order otherwise), at most three.

    Globally installed skills from other authors share words with almost any
    request; ahead of the canonical ones they turn a tie into noise."""
    ranked = sorted(alts, key=lambda name: not name.startswith("awino-"))
    return tuple(ranked[:SHORTLIST])


def _route(
    text: str, catalog: SkillCatalog, research_words: bool, plan_skill: str | None
) -> tuple[str, str | None, tuple[str, ...], str | None]:
    """(mode, skill, alternatives, question) for a request.

    A skill is routed only when intent backs it: one of its intent phrases,
    or the concrete-failure override (a traceback, an error name). Word
    overlap with skill descriptions alone routes nothing - measured on real
    requests in 0.9.9, it forced a wrong skill in 34 of 44."""
    scores = dict(intent_scores(text))
    if scores and max(scores.values()) < STRONG_INTENT:
        scores = {}
    if not scores:
        rec = catalog.recommend(text)
        if rec is not None and rec.score == 100:
            scores = {rec.skill.name: 100}
    if not scores:
        return ("research" if research_words else "direct"), plan_skill, (), None
    top = max(scores.values())
    best = tuple(name for name, score in scores.items() if score == top)
    if len(best) == 1:
        return mode_for_skill(best[0]), best[0], (), None
    alts = _shortlist(best)
    if research_words:
        narrowed = tuple(a for a in alts if mode_for_skill(a) == "research")
        if narrowed:
            return "research", plan_skill, narrowed, None
    return "ask", plan_skill, alts, f"This could be {', '.join(alts)}. Which fits?"


def line(f: HeaderFacts) -> str:
    tail = f" | skill: {f.loaded}" if f.loaded else ""
    return (
        f"[A.W.I.N.O. | mode: {f.mode} | loop: {f.loop} | run: {f.run} | "
        f"knowledge: {f.knowledge}/3 | stance: {f.stance}{tail}]"
    )


def render(
    state_root: Path,
    project_root: Path,
    *,
    prompt: str | None = None,
    catalog: SkillCatalog | None = None,
    plan_id: str | None = None,
) -> str:
    return line(facts(state_root, project_root, prompt=prompt, catalog=catalog, plan_id=plan_id))


# The keyword router reads words, not situations: through 0.9.13 it was told to
# be obeyed "or say why not", so replies opened with "no visualize skill needed".
# The model judges the situation; keywords are at most a quiet hint.
SITUATION = (
    "Read the situation first; the human may ramble or mistype, so go by what they mean. "
    "A 'how should we' question, a design, or a plan they are leaning towards: LOOK BEFORE YOU "
    "ANSWER. Their idea and your first idea are both guesses until the project agrees. Open the "
    "README, the docs, the code that already does part of this and a sample of the real data; find "
    "the goal, the limits (what may leave the machine, what is installed, size, who runs it) and "
    "what exists. Weigh two real approaches against those facts, one of them the smallest change "
    "to what is there, and try the pick on the real data when that takes a minute. Then answer: "
    "what they are really after, what you found that changes the answer, your pick and why it "
    "beats the other, where it could fail, the first step. If their idea does not fit, say so "
    "first. No praise. "
    "A messy problem, idea or confusion: understand before solving. Say the problem back in "
    "plain words, simplify it, break it into two to four parts, and ask the one question that "
    "matters most (awino:awino-brain helps); no plan or code yet. A clear task: do it, reading what "
    "exists first and making the smallest clean change to it before adding anything new, loading "
    "the one awino skill that truly fits, if any. A quick question: just answer. "
    "'What's next' or 'I'm back': do not ask, look (git state, open tasks, run the tests), then "
    "recommend the one next step and why. "
    "Choose silently: never mention skills, modes or routing you did not use. "
    "If you can see something they have not (a risk, a simpler way, a pattern), do what they asked, "
    "then say it in one line without waiting to be asked; never twice."
)


def guidance(f: HeaderFacts) -> list[str]:
    """The header instruction, how to read the situation, and the stance."""
    out = [BEGIN + line(f), SITUATION]
    hinted = (f.skill,) if f.skill else f.alternatives
    names = " or ".join(f"awino:{n}" if n.startswith("awino-") else n for n in hinted)
    if f.skill:
        # One skill backed by the human's own words. As a mere hint it was
        # never loaded, so its method never reached the work.
        out.append(
            f"SKILL FIT: {names}. Load it with the skill tool before you answer and work from "
            "it, unless their message is plainly about something else (then ignore this silently)."
        )
    elif hinted:
        out.append(f"Keyword hint, ignore it silently if it does not fit: {names}.")
    rules = stance.Stance.by_name(f.stance).rules.splitlines()
    out.append(f"stance {f.stance}: {' '.join(r.strip() for r in rules)}")
    return out
