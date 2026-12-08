"""Stop-hook guard: a routed skill must actually be loaded before the turn ends.

Through 0.9.6 the prompt hook only *suggested* "load skill X". Nothing checked,
so whether a mode fired depended on the model noticing one injected line. This
module makes the check mechanical, with three hard limits so it can never
become worse than the problem it fixes:

  - it blocks at most once per turn (``stop_hook_active`` is honoured);
  - it blocks only for the skill the prompt hook recorded for *this* session;
  - any error reading state or the transcript allows the stop (fail open).
"""

from __future__ import annotations

import json
from pathlib import Path

ROUTED_FILE = "routed-skill.json"


def record(state_root: Path, session_id: str, skills: list[str], mode: str) -> None:
    """Remember what the prompt hook routed this turn (or that nothing was).

    ``skills`` is the one routed skill, or the shortlist for a tie (mode ask):
    the turn must load at least one of them."""
    try:
        state_root.mkdir(parents=True, exist_ok=True)
        (state_root / ROUTED_FILE).write_text(
            json.dumps({"session_id": session_id, "skills": list(skills), "mode": mode}),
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
    content = (entry.get("message") or {}).get("content")
    if isinstance(content, str):
        return bool(content.strip())
    if isinstance(content, list):
        return any(isinstance(b, dict) and b.get("type") == "text" for b in content) and not any(
            isinstance(b, dict) and b.get("type") == "tool_result" for b in content
        )
    return False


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


def skill_loaded_this_turn(transcript: Path, skills: list[str]) -> bool:
    """Whether a Skill call (or skill receipt) for any of ``skills`` follows the
    last human turn."""
    entries = []
    for raw in transcript.read_text(encoding="utf-8").splitlines():
        raw = raw.strip()
        if raw:
            entries.append(json.loads(raw))
    start = 0
    for index, entry in enumerate(entries):
        if _is_human_turn(entry):
            start = index
    for entry in entries[start:]:
        if entry.get("type") != "assistant":
            continue
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list) and any(
            isinstance(b, dict) and _names_skill(b, s) for b in content for s in skills
        ):
            return True
    return False


def decide(payload: dict, routed: dict | None) -> dict | None:
    """The Stop-hook JSON to emit, or None to let the turn end."""
    if payload.get("stop_hook_active"):
        return None
    skills = [str(s) for s in (routed or {}).get("skills") or [] if s]
    if not skills:
        return None
    session = str(payload.get("session_id") or "")
    if session and routed.get("session_id") not in (session, "unknown"):
        return None
    transcript = payload.get("transcript_path")
    if not transcript:
        return None
    try:
        if skill_loaded_this_turn(Path(transcript), skills):
            return None
    except Exception:
        return None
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
