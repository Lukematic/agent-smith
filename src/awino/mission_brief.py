"""The task brief and the closing explanation (0.9.11, mission first).

The mission: understand the problem before planning it, choose the simplest
approach, and explain the result afterwards. Each real task therefore carries
two short Markdown files in its run directory:

* ``brief.md`` - written before the plan, one question per turn, confirmed
  in the human's own words. Satisfies the ``understood`` gate.
* ``explanation.md`` - written at the end. Satisfies the ``explained`` gate.

This module is pure: section definitions, parsing and validation. The CLI
and the ledger decide when the files are required.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Section:
    key: str
    heading: str
    question: str


BRIEF: tuple[Section, ...] = (
    Section(
        "problem",
        "Problem",
        "What is the problem, in one plain sentence, and how is it handled today?",
    ),
    Section(
        "why",
        "Why it matters",
        "Why does this matter to the sponsor or task lead?",
    ),
    Section(
        "changes",
        "What solving it changes",
        "If we solve it, what changes, and for whom?",
    ),
    Section(
        "approach",
        "Approach",
        "How will we solve it?",
    ),
    Section(
        "smallest",
        "Why this is the smallest change",
        "What already exists that we could fix or extend? Why is this the smallest change that works?",
    ),
    Section(
        "check",
        "How we will know",
        "How will we know it worked? Name a check someone else could run or see.",
    ),
)

EXPLANATION: tuple[Section, ...] = (
    Section("did", "What we did", "What did we do, in plain words?"),
    Section("why", "Why", "Why this, and how does it serve the problem in the brief?"),
    Section(
        "noticed",
        "What we noticed",
        "What else did we notice that could come next?",
    ),
    Section(
        "short",
        "30-second version",
        "How would you say it to your manager in 30 seconds?",
    ),
)

MIN_WORDS = 4
_PLACEHOLDER = re.compile(r"\b(tbd|todo|tk|fill (this )?in|xxx)\b|\?\?\?|<[^>]+>", re.I)


def parse(text: str) -> dict[str, str]:
    """Map each ``## Heading`` (lowercased) to its body text.

    HTML comments (the scaffold's questions) are dropped first, so a filled-in
    section may keep its question comment and an unfilled one counts as empty.
    """
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    out: dict[str, str] = {}
    current: str | None = None
    lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("## "):
            if current is not None:
                out[current] = "\n".join(lines).strip()
            current = line[3:].strip().lower()
            lines = []
        elif current is not None:
            lines.append(line)
    if current is not None:
        out[current] = "\n".join(lines).strip()
    return out


def _problem(section: Section, body: str | None) -> str | None:
    if body is None:
        return f"missing section '## {section.heading}'"
    if _PLACEHOLDER.search(body):
        return f"'{section.heading}' still has a placeholder"
    if len(re.findall(r"[\w'-]+", body)) < MIN_WORDS:
        return f"'{section.heading}' needs at least {MIN_WORDS} words"
    return None


def problems(text: str, sections: tuple[Section, ...]) -> list[str]:
    """Everything that keeps the document from counting, in section order."""
    parsed = parse(text)
    found = [_problem(s, parsed.get(s.heading.lower())) for s in sections]
    return [p for p in found if p]


def next_missing(text: str, sections: tuple[Section, ...]) -> Section | None:
    """The first section that does not count yet: the one question to ask next."""
    parsed = parse(text)
    for section in sections:
        if _problem(section, parsed.get(section.heading.lower())):
            return section
    return None


def field(text: str, heading: str) -> str:
    """One section's body, flattened to a single line."""
    return " ".join(parse(text).get(heading.lower(), "").split())


def scaffold(sections: tuple[Section, ...], title: str) -> str:
    """An empty document: each heading followed by its question as a comment."""
    lines = [f"# {title}", ""]
    for section in sections:
        lines += [f"## {section.heading}", "", f"<!-- {section.question} -->", ""]
    return "\n".join(lines)


def brief_path(run_dir: Path) -> Path:
    return run_dir / "brief.md"


def explanation_path(run_dir: Path) -> Path:
    return run_dir / "explanation.md"
