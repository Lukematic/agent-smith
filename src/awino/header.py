"""The A.W.I.N.O. status header, rendered from harness facts only.

One renderer serves the UserPromptSubmit hook, SessionStart, and
``awino header [--prompt TEXT]`` (for hosts without a hook). The model copies
the line verbatim; it never fills the placeholders itself.

    [A.W.I.N.O. | mode: <m> | loop: <l> | run: <r> | knowledge: <n>/3 | stance: <s>]

with ``| skill: <name>`` appended when a skill is routed.
"""

from __future__ import annotations

import contextlib
from dataclasses import dataclass
from pathlib import Path

from awino import dispatch, stance
from awino.skill_catalog import SkillCatalog, intent_scores, mode_for_skill

BEGIN = "Begin your reply with this exact line: "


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
    from awino.knowledge import KnowledgeStore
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
            decision = dispatch.decide(text, catalog)
            if decision.confidence == "high" and decision.skill is not None:
                skill = decision.skill.name
                mode = mode_for_skill(skill)
                # A route won only by a word in the skill's name ("agents" ->
                # author-agent) is weaker than research language in the
                # request: report research and claim no skill. An intent
                # phrase or concrete failure vocabulary still wins.
                if (
                    research_words
                    and mode != "research"
                    and not _phrase_backed(text, skill, catalog)
                ):
                    mode, skill = "research", plan_skill
            elif decision.confidence == "ambiguous":
                alts = tuple(s.name for s in decision.alternatives)
                question = decision.question
                mode = "ask"
                # Research language in the words is a second, independent signal:
                # it settles the mode when the tied skills include research ones,
                # or when no tied skill has an intent phrase behind it.
                if research_words:
                    narrowed = tuple(a for a in alts if mode_for_skill(a) == "research")
                    if narrowed:
                        mode, alts = "research", narrowed
                    elif not any(_phrase_backed(text, a, catalog) for a in alts):
                        mode, alts, question = "research", (), None
                # A short tie on shared words alone ("what can you do?") names
                # no workflow: answer directly instead of asking which skill.
                # A longer request that ties is real work the router could not
                # settle - dropping it to "direct" is how modes silently never
                # fired (0.9.6). Keep it as "ask" and let the model pick.
                if mode == "ask" and not intent_scores(text) and _short(text):
                    mode, alts, question = "direct", (), None
                if mode == "ask":
                    alts = _shortlist(alts)

    k_count = 0
    with contextlib.suppress(Exception):
        paths = AwinoPaths.discover(state_root.parent)
        store = KnowledgeStore(paths, accounting_key=f"plan-{ctl.plan_id}" if ctl else "default")
        k_count = len(store.opened)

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
            f"mode {f.mode}: load skill awino:{f.skill} with the Skill tool and follow it. "
            "The Stop hook checks that it was loaded."
        )
    else:
        out.append("mode direct: no skill routed; answer directly.")
    rules = stance.Stance.by_name(f.stance).rules.splitlines()
    out.append(f"stance {f.stance}: {' '.join(r.strip() for r in rules)}")
    return out
