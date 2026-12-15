"""The A.W.I.N.O. status header, rendered from harness facts only.

One renderer serves the UserPromptSubmit hook, SessionStart, and
``awino header [--prompt TEXT]`` (for hosts without a hook). The model copies
the line verbatim; it never fills the placeholders itself.

    [A.W.I.N.O. | mode: <m> | loop: <l> | run: <r> | knowledge: <n>/3 | stance: <s>]

with ``| skill: <name>`` appended when a skill is routed.
"""

from __future__ import annotations

import contextlib
import re
from dataclasses import dataclass
from pathlib import Path

from awino import stance
from awino.skill_catalog import SkillCatalog, intent_scores, mode_for_skill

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
        if cur.status == "active" and cur.run:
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

    return HeaderFacts(mode, loop, run_id, k_count, current, skill, alts, question, detected_flag)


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


def _phrase_backed(text: str, skill: str, catalog: SkillCatalog) -> bool:
    """Whether more than a shared name word routed `text` to `skill`: one of
    the skill's intent phrases fired, or the concrete-intent override did."""
    if intent_scores(text).get(skill):
        return True
    rec = catalog.recommend(text)
    return rec is not None and rec.score == 100 and rec.skill.name == skill


def line(f: HeaderFacts) -> str:
    tail = f" | skill: {f.skill}" if f.skill else ""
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


def guidance(f: HeaderFacts) -> list[str]:
    """The header instruction plus one line each on what mode and stance mean."""
    out = [BEGIN + line(f)]
    if f.mode == "ask":
        out.append(
            f"mode ask: routing tied between {', '.join(f.alternatives)}. Pick the best fit, "
            "name it in one line, then load it with the Skill tool and follow it. Ask the "
            "human which one only if none of them fits."
        )
    elif f.alternatives:
        names = ", ".join(a.removeprefix("awino-") for a in f.alternatives)
        out.append(
            f"mode {f.mode}: load the best fit of awino:{names.replace(', ', ', awino:')}"
            " and say which."
        )
    elif f.skill:
        out.append(
            f"mode {f.mode}: load skill awino:{f.skill} with the Skill tool and follow it, "
            "or say in one line why it does not apply (a skipped skill is logged)."
        )
    else:
        out.append("mode direct: no skill routed; answer directly.")
    rules = stance.Stance.by_name(f.stance).rules.splitlines()
    out.append(f"stance {f.stance}: {' '.join(r.strip() for r in rules)}")
    return out
