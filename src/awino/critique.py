"""Writing critique signals and audience guides (0.9.12, mission first).

The human asked A.W.I.N.O. to critique their writing so they improve each
time. Judgement (what is unclear, the rewrite, why it is better) is the
model's job. Counting is not: long sentences, undefined acronyms, hedges and
passive voice are measured here, so the critique quotes real evidence and the
human can see the numbers fall over time.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

LONG_SENTENCE = 25
HISTORY_FILE = "critiques.jsonl"

_SENTENCE_END = re.compile(r"(?<=[.!?])\s+|\n{2,}")
_WORD = re.compile(r"[A-Za-z0-9][A-Za-z0-9'\u2019-]*")
_ACRONYM = re.compile(r"\b[A-Z][A-Z0-9]{1,5}s?\b")
_DEFINED = re.compile(r"\(([A-Z][A-Z0-9]{1,5})s?\)")
_HEDGE = re.compile(
    r"\b(maybe|perhaps|might|sort of|kind of|i think|i feel|basically|just|very|really|"
    r"somewhat|quite|fairly|probably|hopefully|in order to)\b",
    re.I,
)
_PASSIVE = re.compile(r"\b(is|are|was|were|be|been|being)\s+(\w+ly\s+)?\w+(ed|en)\b", re.I)
# Acronyms everyone reads without a definition.
_COMMON = frozenset(
    {"I", "OK", "US", "USA", "UK", "AI", "PDF", "URL", "CEO", "FAQ", "ID", "IDS", "TV", "PM", "AM"}
)


@dataclass(frozen=True)
class Audience:
    key: str
    reader: str
    lead_with: str
    cut: str
    length: str


AUDIENCES: dict[str, Audience] = {
    "manager": Audience(
        "manager",
        "your manager or task lead",
        "the outcome and what it unblocks, then risks and the one thing you need from them",
        "tool names, method detail, and anything they cannot act on",
        "five sentences or fewer",
    ),
    "sponsor": Audience(
        "sponsor",
        "the sponsor who funds the work",
        "their problem in their words, then what changes for them and when",
        "internal process, jargon, and every acronym they did not coin",
        "three sentences, then offer detail",
    ),
    "peer": Audience(
        "peer",
        "a technical colleague",
        "the approach and why it beat the alternatives, then what you noticed",
        "background they already share",
        "as long as the detail earns, with the claim first",
    ),
    "general": Audience(
        "general",
        "someone outside the field",
        "why anyone should care, with one concrete example",
        "every term you would have to define",
        "a short paragraph",
    ),
}


@dataclass(frozen=True)
class Signals:
    words: int
    sentences: int
    long_sentences: tuple[str, ...]
    undefined_acronyms: tuple[str, ...]
    hedges: tuple[str, ...]
    passive: tuple[str, ...]

    def as_record(self) -> dict:
        data = asdict(self)
        data["long_sentences"] = len(self.long_sentences)
        data["undefined_acronyms"] = len(self.undefined_acronyms)
        data["hedges"] = len(self.hedges)
        data["passive"] = len(self.passive)
        return data


def _sentences(text: str) -> list[str]:
    flat = re.sub(r"[ \t]+", " ", text.strip())
    return [s.strip() for s in _SENTENCE_END.split(flat) if _WORD.search(s or "")]


def _short(sentence: str, limit: int = 90) -> str:
    one = " ".join(sentence.split())
    return one if len(one) <= limit else one[: limit - 3].rstrip() + "..."


def signals(text: str) -> Signals:
    """What can be counted in a piece of writing. Never judges; only measures."""
    sentences = _sentences(text)
    long = tuple(_short(s) for s in sentences if len(_WORD.findall(s)) > LONG_SENTENCE)
    defined: set[str] = set()
    undefined: list[str] = []
    for match in re.finditer(rf"{_DEFINED.pattern}|{_ACRONYM.pattern}", text):
        token = match.group(0)
        if token.startswith("("):
            defined.add(match.group(1))
            continue
        bare = token.rstrip("s") if token.endswith("s") and token[:-1].isupper() else token
        if bare in _COMMON or bare in defined or bare in undefined:
            continue
        following = text[match.end() : match.end() + 2]
        if following.startswith(" ("):
            continue  # "ABC (the thing)" defines it in place
        undefined.append(bare)
    hedges = tuple(m.group(0).lower() for m in _HEDGE.finditer(text))
    passive = tuple(m.group(0) for m in _PASSIVE.finditer(text))
    return Signals(
        words=len(_WORD.findall(text)),
        sentences=len(sentences),
        long_sentences=long,
        undefined_acronyms=tuple(undefined),
        hedges=hedges,
        passive=passive,
    )


def history(state_root: Path) -> list[dict]:
    path = state_root / HISTORY_FILE
    if not path.is_file():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def remember(state_root: Path, found: Signals, audience: str) -> dict | None:
    """Append this critique's counts; return the previous one for comparison."""
    previous = history(state_root)
    row = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "audience": audience}
    row.update(found.as_record())
    try:
        state_root.mkdir(parents=True, exist_ok=True)
        with (state_root / HISTORY_FILE).open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
    except OSError:
        pass
    return previous[-1] if previous else None


def per_hundred(row: dict, key: str) -> float:
    words = max(int(row.get("words") or 0), 1)
    return round(100 * int(row.get(key) or 0) / words, 1)
