"""Design questions get answered from the project, not from the first idea.

Asked "how should we...", a model tends to answer from general knowledge while
a file in the project rules that answer out. Telling it to look first was not
enough in Kilo. So the prompt hook names the files worth opening, and the stop
hook sends the turn back once if none were opened in this chat.
"""

from __future__ import annotations

import contextlib
import re
import subprocess
from pathlib import Path

_DESIGN = re.compile(
    r"\bhow (?:should|would|could|do|can) (?:we|i|you) (?:best )?(?:do|build|design|structure|set|"
    r"handle|approach|store|split|organi[sz]e|group|detect|scale|make|prevent|solve|implement|model)\b"
    r"|\b(?:best|right|better|smartest) (?:way|approach|design|architecture|solution)\b"
    r"|\b(?:thinking|leaning|planning|considering) (?:of |about |on |to |towards? )?(?:\w+ing|using|a|the)\b"
    r"|\bthinking \w+ .{0,60}\band then\b"
    r"|\bwhat (?:approach|architecture|design|solution)\b"
    r"|\bdoes (?:this|that|it|my \w+) (?:\w+ )?make sense\b"
    r"|\bshould (?:we|i) (?:use|build|move|switch|store|split|rewrite|replace|migrate)\b",
    re.I,
)
# About a person, a message or a meal, the project has nothing to say.
_NOT_THE_PROJECT = re.compile(
    r"\b(?:boss|manager|colleague|coworker|email|e-mail|lunch|dinner|weekend|vacation|holiday)\b",
    re.I,
)
LOOKED_FILE = "looked-session.txt"
_MIN_WORDS = 8
_MAX_FILES = 8
_SKIP = {"agents.md", "claude.md", "brain.md", "changelog.md", "license.md", "todo.md"}
_WORTH = re.compile(
    r"\.(?:md|txt|rst|py|js|ts|tsx|go|rs|java|cs|rb|sql|ps1|sh|toml|ya?ml|json|csv)$"
)
_READS = frozenset({"read", "grep", "bash", "powershell", "task", "agent", "notebookread"})
_AWINO = re.compile(r"\s*(?:\S*[/\\])?awino\b")
_LONG_REPLY_WORDS = 90


def is_design_question(prompt: str) -> bool:
    text = re.sub(r"```.*?```", " ", prompt, flags=re.S)
    return (
        len(text.split()) >= _MIN_WORDS
        and bool(_DESIGN.search(text))
        and not _NOT_THE_PROJECT.search(text)
    )


def _tracked(project: Path) -> list[str]:
    try:
        found = subprocess.run(
            ["git", "ls-files", "-co", "--exclude-standard"],
            cwd=project,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
            check=False,
        )
        if found.returncode == 0:
            return found.stdout.splitlines()
    except (OSError, subprocess.SubprocessError):
        pass
    near = [*project.glob("*"), *project.glob("*/*")]
    return [p.relative_to(project).as_posix() for p in near if p.is_file()]


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]{4,}", text.lower())}


def worth_opening(project: Path, prompt: str = "") -> list[str]:
    """README and docs, which hold the goal and limits, then files the message names."""
    files = [
        f
        for f in _tracked(project)
        if _WORTH.search(f)
        and not any(part.startswith(".") for part in f.split("/"))
        and f.rsplit("/", 1)[-1].lower() not in _SKIP
    ]
    asked = _words(prompt)

    def rank(f: str) -> tuple[int, int, str] | None:
        name = f.rsplit("/", 1)[-1].lower()
        overlap = len(asked & _words(f))
        if name.startswith("readme") and "/" not in f:
            return (0, 0, f)
        if f.lower().startswith("docs/") or ("/" not in f and name.endswith(".md")):
            return (1, -overlap, f)
        return (2, -overlap, f) if overlap else None

    ranked = sorted(r for f in files if (r := rank(f)))
    docs = [r[2] for r in ranked if r[0] < 2][: _MAX_FILES // 2]
    named = [r[2] for r in ranked if r[0] == 2][: _MAX_FILES - len(docs)]
    return docs + named


def instruction(files: list[str]) -> str:
    return (
        f"LOOK FIRST: this is a design question about a real project. Before you write any answer, "
        f"open {', '.join(files)}. They hold the goal, the limits and what already exists, and they "
        "may rule the first idea out."
    )


def looked(blocks: list[dict]) -> bool:
    """Whether the agent opened anything; listing names or running awino is not looking."""
    for block in blocks:
        if block.get("type") != "tool_use" or str(block.get("name")).lower() not in _READS:
            continue
        if not _AWINO.match(str((block.get("input") or {}).get("command") or "")):
            return True
    return False


def note_looked(state_root: Path, session_id: str) -> None:
    """Files opened earlier in a chat still count for its next question."""
    with contextlib.suppress(OSError):
        (state_root / LOOKED_FILE).write_text(session_id, encoding="utf-8")


def looked_earlier(state_root: Path, session_id: str) -> bool:
    try:
        return (state_root / LOOKED_FILE).read_text(encoding="utf-8") == session_id
    except (OSError, UnicodeDecodeError):
        return False


def unread(payload: dict, routed: dict | None, blocks: list[dict]) -> dict | None:
    """Send a design answer back once when nothing in the project was opened."""
    files = (routed or {}).get("look") or []
    if payload.get("stop_hook_active") or not files or looked(blocks):
        return None
    session = str(payload.get("session_id") or "")
    if session and (routed or {}).get("session_id") not in (session, "unknown"):
        return None
    reply = " ".join(str(b.get("text") or "") for b in blocks if b.get("type") == "text")
    if len(reply.split()) < _LONG_REPLY_WORDS:
        return None  # a short reply or a question back is a conversation, not a design
    return {
        "decision": "block",
        "reason": (
            "[awino] You answered a design question without opening the project, so that answer is "
            f"a guess. Open {', '.join(files)} now and check your answer against the goal, the "
            "limits and what already exists. Then give the human the full answer again: what they "
            "are really after, what you found that changes it, your pick and why it beats the "
            "alternative, where it could fail, the first step. Do not mention this check."
        ),
    }
