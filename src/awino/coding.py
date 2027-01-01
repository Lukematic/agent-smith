"""How we write code: the few lines a coding request needs, and a check on the result.

The principles live in ``agents/awino.md``. The prompt hook repeats only the
part that fits the request. The stop hook reads what was written this turn and
sends it back once for what code can judge: unfinished code, swallowed errors and
deep nesting in the functions that were touched, and a file that only ever grows.
"""

from __future__ import annotations

import ast
import contextlib
import json
import re
from pathlib import Path

GROWTH_FILE = "code-growth.json"
ADD_ONLY_TURNS = 3
MAX_NESTING = 2

_CHANGE = re.compile(
    r"\b(?:drop(?:ped)?|remove|no longer|don'?t need|anymore|instead|rename|replace|not .{1,20} but|"
    r"change|now be|should (?:also|now))\b",
    re.I,
)
_CLEANUP = re.compile(
    r"\b(?:refactor|clean (?:it |this |that )?up|simplify|spaghetti|untangle)\b", re.I
)
_BUILD = re.compile(
    r"\b(?:add|build|create|implement|write|make|give|show|count|skip|support)\b", re.I
)
_CODE = re.compile(
    r"\w+\(\w*\)|\w+\.(?:py|js|ts|tsx|go|rs|java|cs|rb|sql|ps1|sh)\b|\w+_\w+|"
    r"\b(?:function|method|class|script|endpoint|api|code|module|column|button|page|test|bug|"
    r"feature|cli|flag|query|report|summary|total)s?\b",
    re.I,
)

_LINES = {
    "cleanup": "CODE  Cleanup: same behaviour, less to read. Flatten nesting, inline what is used "
    "once, delete dead code and comments that repeat the code. End with fewer lines.",
    "change": "CODE  This changes something that exists. Rewrite it as if it had always been this "
    "way and delete what it replaces: old branches, options, names, tests, comments.",
    "build": "CODE  Simplest working version first: a plain function, the standard library, the "
    "file and style already there. Nothing that was not asked for.",
}


def guidance(prompt: str) -> str | None:
    """The one line of coding principle this request needs, or None."""
    if _CLEANUP.search(prompt):
        return _LINES["cleanup"]
    if not _CODE.search(prompt):
        return None
    if _CHANGE.search(prompt):
        return _LINES["change"]
    return _LINES["build"] if _BUILD.search(prompt) else None


_PLACEHOLDER = re.compile(
    r"(?:#|//|/\*|--)\s*(?:TODO|FIXME|XXX)\b|"
    r"(?:#|//)\s*(?:your|add|rest of|remaining|implement)\b.{0,30}\b(?:here|code|logic)\b|"
    r"raise NotImplementedError|throw new Error\([\"']not implemented",
    re.I,
)
_SWALLOWED = re.compile(
    r"except(?: (?:Base)?Exception)?(?: as \w+)?:\s*(?:#[^\n]*\n\s*)?pass\b|"
    r"catch\s*(?:\([^)]*\))?\s*\{\s*\}"
)
_SOURCE = re.compile(
    r"\.(?:py|js|jsx|ts|tsx|mjs|go|rs|java|kt|rb|php|cs|c|cc|cpp|h|swift|scala|sh|ps1|sql|vue|svelte)$",
    re.I,
)


def _edits(blocks: list[dict]) -> dict[str, list[tuple[str, str]]]:
    """What each source file lost and gained this turn, as (old, new) pairs."""
    found: dict[str, list[tuple[str, str]]] = {}
    for block in blocks:
        data = block.get("input") or {}
        path = str(data.get("file_path") or "")
        if block.get("type") != "tool_use" or not _SOURCE.search(path):
            continue
        parts = data.get("edits") if isinstance(data.get("edits"), list) else [data]
        for part in parts:
            old = str(part.get("old_string") or part.get("oldString") or "")
            new = str(part.get("new_string") or part.get("newString") or part.get("content") or "")
            if new or old:
                found.setdefault(path, []).append((old, new))
    return found


def _count(pattern: re.Pattern[str], pairs: list[tuple[str, str]]) -> int:
    """How many more matches there are after the edits than before them."""
    return sum(len(pattern.findall(new)) - len(pattern.findall(old)) for old, new in pairs)


_BLOCKS = (ast.If, ast.For, ast.While, ast.AsyncFor)


def _depth(node: ast.AST) -> int:
    deepest = 0
    for name, value in ast.iter_fields(node):
        for child in value if isinstance(value, list) else [value]:
            if not isinstance(child, ast.AST):
                continue
            # An elif is an If alone in its parent's else: same level, not one deeper.
            chained = name == "orelse" and isinstance(child, ast.If) and len(value) == 1
            deepest = max(deepest, _depth(child) + (isinstance(child, _BLOCKS) and not chained))
    return deepest


def _touched(path: Path, pairs: list[tuple[str, str]]) -> list[tuple[ast.AST, str]]:
    """Python functions this turn's edits landed in, with their source."""
    if path.suffix != ".py":
        return []
    try:
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
    except (OSError, SyntaxError, ValueError):
        return []
    spans = []
    for _old, new in pairs:
        start = source.find(new) if new.strip() else -1
        if start >= 0:
            first = source.count("\n", 0, start) + 1
            spans.append((first, first + new.rstrip("\n").count("\n")))
    lines = source.splitlines()
    return [
        (node, "\n".join(lines[node.lineno - 1 : node.end_lineno]))
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and any(first <= node.end_lineno and last >= node.lineno for first, last in spans)
    ]


def _lines(text: str) -> int:
    return sum(bool(line.strip()) for line in text.splitlines())


def _only_adds(old: str, new: str) -> bool:
    """Whether every old line is still there, in order, among more lines."""
    after = iter(new.splitlines())
    return _lines(new) > _lines(old) and all(line in after for line in old.splitlines())


def _only_grows(
    state_root: Path, session: str, edits: dict[str, list[tuple[str, str]]]
) -> list[str]:
    """Files that gained lines and lost none in several turns of this chat."""
    store = state_root / GROWTH_FILE
    turns: dict[str, int] = {}
    with contextlib.suppress(OSError, ValueError, AttributeError):
        saved = json.loads(store.read_text(encoding="utf-8"))
        if saved.get("session") == session:
            turns = saved["turns"]
    grown = []
    for path, pairs in edits.items():
        gained = all(_only_adds(old, new) for old, new in pairs)
        turns[path] = turns.get(path, 0) + 1 if gained else 0
        if turns[path] >= ADD_ONLY_TURNS:
            grown.append(path)
            turns[path] = 0
    with contextlib.suppress(OSError):
        store.write_text(json.dumps({"session": session, "turns": turns}), encoding="utf-8")
    return grown


def messy(payload: dict, blocks: list[dict], state_root: Path, project: Path) -> str | None:
    """What to fix in the code written this turn, or None."""
    if payload.get("stop_hook_active"):
        return None
    edits = _edits(blocks)
    problems = []
    for path, pairs in edits.items():
        name = re.split(r"[/\\]", path)[-1]
        if _count(_PLACEHOLDER, pairs) > 0:
            problems.append(f"{name} has unfinished code (a TODO or placeholder): finish it.")
        hidden = _count(_SWALLOWED, pairs) > 0
        for node, source in _touched(project / path, pairs):
            hidden = hidden or bool(_SWALLOWED.search(source))
            if _depth(node) > MAX_NESTING:
                problems.append(f"{node.name}() in {name} nests too deep: use early returns.")
        if hidden:
            problems.append(f"{name} hides errors with an empty handler: let them show.")
    for path in _only_grows(state_root, str(payload.get("session_id") or ""), edits):
        name = re.split(r"[/\\]", path)[-1]
        problems.append(
            f"{name} has only grown over your last {ADD_ONLY_TURNS} changes: read all of it, fold "
            "repeated logic together and delete what later requests made pointless."
        )
    if not problems:
        return None
    return (
        "[awino] Before you finish, tidy the code you touched. "
        + " ".join(problems)
        + " While there, inline wrappers and classes used once and delete comments that repeat "
        "the code. Keep the behaviour, run the tests again, then give the human the full reply. If one of "
        "these is right as it is, leave it. Do not mention this check."
    )
