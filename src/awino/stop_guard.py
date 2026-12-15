"""Stop-hook guard: what the prompt hook asked for must actually happen.

Through 0.9.6 the prompt hook only *suggested* "load skill X". Nothing checked,
so whether a mode fired depended on the model noticing one injected line. This
module makes two checks mechanical:

  - skill: a routed skill (or one of a tie) was loaded with the Skill tool;
  - quiz: when a question trigger was due (see ``awino.focus``), the reply
    asked the human something.

Three hard limits keep it from becoming worse than the problem it fixes:

  - it blocks at most once per turn (``stop_hook_active`` is honoured);
  - it acts only on what the prompt hook recorded for *this* session;
  - any error reading state or the transcript allows the stop (fail open).
"""

from __future__ import annotations

import json
from pathlib import Path

ROUTED_FILE = "routed-skill.json"
# How far back from the end of the reply a question still counts as "asked".
QUESTION_TAIL_CHARS = 600


def record(
    state_root: Path,
    session_id: str,
    skills: list[str],
    mode: str,
    *,
    quiz: dict | None = None,
) -> None:
    """Remember what the prompt hook asked for this turn (or that nothing was).

    ``skills`` is the one routed skill, or the shortlist for a tie (mode ask):
    the turn must load at least one of them. ``quiz`` is the due question
    trigger, ``{"trigger": ..., "instruction": ...}``, or None."""
    try:
        state_root.mkdir(parents=True, exist_ok=True)
        (state_root / ROUTED_FILE).write_text(
            json.dumps(
                {"session_id": session_id, "skills": list(skills), "mode": mode, "quiz": quiz}
            ),
            encoding="utf-8",
        )
    except OSError:
        pass


def load(state_root: Path) -> dict | None:
    try:
        data = json.loads((state_root / ROUTED_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _is_human_turn(entry: dict) -> bool:
    if entry.get("type") != "user":
        return False
    # Harness-written user entries (a loaded skill's text, hook feedback) carry
    # isMeta; they sit inside the turn, they do not start one.
    if entry.get("isMeta"):
        return False
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        return any(isinstance(b, dict) and b.get("type") == "text" for b in content) and not any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in content
        )
    return False


def turn_blocks(transcript: Path) -> list[dict]:
    """Every assistant content block after the last human turn, in order."""
    entries = []
    for raw in transcript.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if raw:
            entries.append(json.loads(raw))
    start = 0
    for index, entry in enumerate(entries):
        if _is_human_turn(entry):
            start = index
    blocks: list[dict] = []
    for entry in entries[start:]:
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            blocks.extend(b for b in content if isinstance(b, dict))
    return blocks


def _names_skill(block: dict, skill: str) -> bool:
    if block.get("type") != "tool_use":
        return False
    data = block.get("input") or {}
    if block.get("name") == "Skill":
        named = str(data.get("skill") or data.get("name") or "")
        return named.split(":")[-1] == skill
    # A ledger receipt counts too: `awino gate skill <name>` from a shell.
    command = str(data.get("command") or "")
    return "gate skill" in command and skill in command


def skill_loaded(blocks: list[dict], skills: list[str]) -> bool:
    return any(_names_skill(b, s) for b in blocks for s in skills)


def canonical_skill_loaded(blocks: list[dict]) -> bool:
    """Whether any canonical ``awino-*`` skill was loaded with the Skill tool."""
    for block in blocks:
        if block.get("type") != "tool_use" or block.get("name") != "Skill":
            continue
        data = block.get("input") or {}
        named = str(data.get("skill") or data.get("name") or "")
        if named.split(":")[-1].startswith("awino-"):
            return True
    return False


def skill_loaded_this_turn(transcript: Path, skills: list[str]) -> bool:
    """Whether a Skill call (or skill receipt) for any of ``skills`` follows the
    last human turn."""
    return skill_loaded(turn_blocks(transcript), skills)


def question_asked(blocks: list[dict]) -> str | None:
    """The question the reply put to the human this turn, or None.

    Counts a question tool (AskUserQuestion, or a wrap-up tool's ``ask``) or
    a question mark near the end of the reply's final text."""
    for block in blocks:
        if block.get("type") != "tool_use":
            continue
        name = str(block.get("name") or "")
        data = block.get("input") or {}
        if name == "AskUserQuestion":
            questions = data.get("questions") or []
            first = questions[0] if questions and isinstance(questions[0], dict) else {}
            return str(first.get("question") or "asked with AskUserQuestion")
        if name.endswith("wrap_up") and str(data.get("ask") or "").strip():
            return str(data["ask"]).strip()
    texts = [str(b.get("text") or "") for b in blocks if b.get("type") == "text"]
    if not texts:
        return None
    tail = texts[-1].rstrip()[-QUESTION_TAIL_CHARS:]
    if "?" not in tail:
        return None
    # The reply must END on the question: "Is it A? Here is the plan." asked
    # nothing the human is expected to answer. Trailing markup is allowed.
    after = tail[tail.rindex("?") + 1 :]
    if any(mark in after for mark in ".!") and len(after.strip()) > 3:
        return None
    sentence = tail[: tail.rindex("?") + 1].replace("\n", " ")
    for stop in (". ", "! ", ": "):
        if stop in sentence:
            sentence = sentence.rsplit(stop, 1)[-1]
    return sentence.strip() or "?"


def decide(
    payload: dict,
    routed: dict | None,
    blocks: list[dict] | None = None,
    *,
    strict: bool = False,
) -> dict | None:
    """The Stop-hook JSON to emit, or None to let the turn end.

    The routed-skill check blocks only when ``strict``. Since 0.9.9 the hook
    runs it advisory (see ``skill_missed``): measured on real requests, a
    blocking check enforced wrong routes far more often than right ones."""
    if payload.get("stop_hook_active") or not routed:
        return None
    session = str(payload.get("session_id") or "")
    if session and routed.get("session_id") not in (session, "unknown"):
        return None
    skills = [str(s) for s in routed.get("skills") or [] if s]
    quiz = routed.get("quiz") if isinstance(routed.get("quiz"), dict) else None
    if not skills and not quiz:
        return None
    if blocks is None:
        transcript = payload.get("transcript_path")
        if not transcript:
            return None
        try:
            blocks = turn_blocks(Path(transcript))
        except Exception:
            return None
    # A tie (mode ask) is the router saying "not sure": the model may pick a
    # better fit than the shortlist, so any canonical skill load satisfies it.
    tie_resolved = routed.get("mode") == "ask" and canonical_skill_loaded(blocks)
    if strict and skills and not tie_resolved and not skill_loaded(blocks, skills):
        named = ", ".join(f"awino:{s}" if s.startswith("awino-") else s for s in skills)
        what = f"routed to {named}" if len(skills) == 1 else f"a tie between {named}"
        return {
            "decision": "block",
            "reason": (
                f"[awino] This turn was {what} (mode {routed.get('mode')}), but no routed "
                "skill was loaded. Load the best fit with the Skill tool and follow it, or "
                "state in one line why none applies to this request."
            ),
        }
    if quiz and question_asked(blocks) is None:
        return {
            "decision": "block",
            "reason": (
                f"[awino] A question was due this turn (trigger: {quiz.get('trigger')}) and "
                f"the reply asked none. {quiz.get('instruction')} Add that ONE question at "
                "the end of your reply."
            ),
        }
    return None


def skill_missed(routed: dict | None, blocks: list[dict]) -> str | None:
    """The routed skill(s) this turn did not load, for the session log, or None."""
    if not routed:
        return None
    skills = [str(s) for s in routed.get("skills") or [] if s]
    if not skills or skill_loaded(blocks, skills):
        return None
    if routed.get("mode") == "ask" and canonical_skill_loaded(blocks):
        return None
    return ", ".join(skills)
