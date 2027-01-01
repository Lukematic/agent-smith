"""Deterministic discovery and routing for skills visible to A.W.I.N.O."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import yaml

_WORDS = re.compile(r"[a-z0-9]+")
_STOP_WORDS = {
    "a",
    "into",
    "onto",
    "my",
    "its",
    "an",
    "and",
    "for",
    "from",
    "in",
    "is",
    "of",
    "on",
    "or",
    "the",
    "to",
    "use",
    "when",
    "with",
}


@dataclass(frozen=True)
class Skill:
    """One canonical skill selected according to source precedence."""

    name: str
    description: str
    path: Path
    source: str
    precedence: int


@dataclass(frozen=True)
class Resolution:
    """The canonical result of resolving a requested skill name."""

    skill: Skill
    requested: str
    deprecated_alias: bool


@dataclass(frozen=True)
class Recommendation:
    """An inspectable positive lexical match against a request."""

    skill: Skill
    score: int
    matched_name: tuple[str, ...]
    matched_description: tuple[str, ...]


class SkillCatalog:
    """Canonical skills from project, global, then bundled roots."""

    def __init__(self, project_root: Path, global_root: Path, bundled_root: Path) -> None:
        self.roots = (
            ("project", project_root, 0),
            ("global", global_root, 1),
            ("bundled", bundled_root, 2),
        )
        self._skills = self._discover()

    @property
    def skills(self) -> tuple[Skill, ...]:
        return tuple(sorted(self._skills.values(), key=lambda skill: skill.name))

    def resolve(self, name: str) -> Resolution | None:
        requested = name.strip()
        skill = self._skills.get(requested)
        if skill is not None:
            return Resolution(skill, requested, False)
        if requested.startswith("smith-"):
            canonical = f"awino-{requested.removeprefix('smith-')}"
            skill = self._skills.get(canonical)
            if skill is not None:
                return Resolution(skill, requested, True)
        return None

    def recommend(self, request: str) -> Recommendation | None:
        words = _tokens(_DECLINED.sub(" ", request))
        if not words:
            return None
        preferred = clear_intent(request, set(self._skills)) or _intent_skill(words)
        if preferred is not None and preferred in self._skills:
            skill = self._skills[preferred]
            description_matches = tuple(sorted(words & _tokens(skill.description)))
            return Recommendation(skill, 100, (), description_matches)
        ranked: list[Recommendation] = []
        for skill in self.skills:
            name_matches = tuple(sorted(words & _tokens(skill.name)))
            description_matches = tuple(sorted(words & _tokens(skill.description)))
            score = 3 * len(name_matches) + len(description_matches)
            if score:
                ranked.append(Recommendation(skill, score, name_matches, description_matches))
        if not ranked:
            return None
        return min(
            ranked,
            key=lambda item: (-item.score, item.skill.precedence, item.skill.name),
        )

    def _discover(self) -> dict[str, Skill]:
        discovered: dict[str, Skill] = {}
        for source, root, precedence in self.roots:
            if not root.is_dir():
                continue
            for path in sorted(root.glob("*/SKILL.md")):
                skill = _read_skill(path, source, precedence)
                if skill is not None and skill.name not in discovered:
                    discovered[skill.name] = skill

        # A.W.I.N.O. names are canonical. Former Smith names remain resolvable aliases.
        for name in tuple(discovered):
            if name.startswith("smith-") and f"awino-{name.removeprefix('smith-')}" in discovered:
                del discovered[name]
        # Older project installs could place the former persona in the skills
        # directory. A persona is not a routable workflow capability.
        discovered.pop("agent-smith", None)
        return discovered


@dataclass(frozen=True)
class SkillDoc:
    """A skill's documentation: purpose and when to use it, parsed from SKILL.md.

    ``purpose`` is the frontmatter description. ``when_to_use`` is the
    one-line answer to "when do I reach for this skill", parsed from an
    explicit section or use-line, falling back to the description's first
    sentence. A doc with neither is undocumented -- the registry says so
    and buddy's docs-coverage flags it.
    """

    name: str
    path: Path
    source: str
    purpose: str
    when_to_use: str

    @property
    def documented(self) -> bool:
        return bool(self.purpose or self.when_to_use)


_USE_HEADING_RE = re.compile(r"(?im)^#{1,4}\s*(when to use|use this skill when|usage)\s*$")
_USE_LINE_RE = re.compile(
    r"(?m)^(Use this skill [^.\n]*\.?|Use when [^.\n]*\.?|Use for [^.\n]*\.?)\s*$"
)


def _one_line(text: str, limit: int = 140) -> str:
    line = re.sub(r"\s+", " ", text).strip().rstrip(".")
    return line if len(line) <= limit else line[: limit - 3].rstrip() + "..."


def _when_to_use(text: str, purpose: str) -> str:
    body = text.split("---", 2)[2] if text.startswith("---") else text
    heading = _USE_HEADING_RE.search(body)
    if heading:
        for line in body[heading.end() :].splitlines():
            stripped = line.strip()
            if stripped and not stripped.startswith("#"):
                return _one_line(stripped)
    line = _USE_LINE_RE.search(body)
    if line:
        return _one_line(line.group(1))
    if purpose:
        return _one_line(purpose.split(". ")[0])
    return ""


def describe(skill: Skill) -> SkillDoc:
    """Parse a skill's SKILL.md into its registry entry. Never hardcoded."""
    try:
        text = skill.path.read_text(encoding="utf-8")
    except OSError:
        return SkillDoc(skill.name, skill.path, skill.source, "", "")
    purpose = skill.description.strip()
    return SkillDoc(
        name=skill.name,
        path=skill.path,
        source=skill.source,
        purpose=purpose,
        when_to_use=_when_to_use(text, purpose),
    )


def _stem(word: str) -> str:
    """Conservative English stemming: plurals and common verb endings only.

    Routing compares a human's words against skill descriptions written by
    someone else; "refactor" must meet "refactors" and "migration" must meet
    "migrations" or ordinary phrasing goes ambiguous. Deliberately shallow - a
    Porter stemmer would merge words that should stay apart.
    """
    if len(word) <= 3:
        return word
    for suffix, replacement in (
        ("ations", "ation"),
        ("ations", "ate"),
        ("ings", ""),
        ("ing", ""),
        ("ies", "y"),
        ("es", "e"),
        ("ss", "ss"),
        ("s", ""),
    ):
        if suffix == "ss":
            if word.endswith("ss"):
                return word
            continue
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            stem = word[: -len(suffix)] + replacement
            # "splitting" -> "splitt" -> "split": undo consonant doubling.
            if len(stem) >= 4 and stem[-1] == stem[-2] and stem[-1] not in "aeiouls":
                stem = stem[:-1]
            return stem
    return word


def _tokens(value: str) -> set[str]:
    return {_stem(word) for word in _WORDS.findall(value.lower()) if word not in _STOP_WORDS}


# ── intent phrases: how people actually ask for each skill ──────────────────
#
# Word overlap with skill descriptions alone routed 13 of 36 realistic requests
# (tests/test_routing_intents.py); most of the rest came back "ambiguous" and
# stopped the human with a "which one?" question. These phrases are checked on
# the raw request first. A strong phrase (10) settles it unless another
# skill's strong phrase also fires; a weak one (4) only tips the balance.
_STRONG, _WEAK = 10, 4
STRONG_INTENT = _STRONG  # below this a phrase only tips a balance, it settles nothing
_ERRORISH = r"\w+(error|exception)|traceback|stack ?trace|segfault|crash(es|ed|ing)?"
INTENT_PHRASES: dict[str, tuple[tuple[str, int], ...]] = {
    "awino-debug": (
        (rf"\b({_ERRORISH})\b", _STRONG),
        (r"\b(bug|failing|fails|failed|broken|regression|not working|doesn'?t work)\b", _STRONG),
        (r"\b(fix|debug|reproduce|flaky)\b", _WEAK),
    ),
    "awino-triage": (
        (
            r"\b((my|the|our|this|an?)\s+(\w+\s+)?(agents?|model|assistant)|claude|kilo|cursor|"
            r"copilot|codex|roo|cline|gemini|gpt)\b.{0,40}\b(keeps?|ignor\w*|hallucinat\w*|"
            r"loops?|looping|stuck|forgets?|wrong|misbehav\w*|refus\w*|skips?|lies|fabricat\w*)",
            _STRONG + 6,
        ),
        (r"\bwhy (does|did|is) (my|the|our) (\w+ )?agent\b", _STRONG + 6),
        # "the modes never fire", "skills aren't loading": the harness itself
        # misbehaving is a triage job, not a request to author a new tool.
        (
            r"\b(modes?|skills?|hooks?|rout(er|ing)|persona)\b.{0,40}\b(never|not|isn'?t|aren'?t|"
            r"don'?t|doesn'?t|won'?t|stopped)\b.{0,20}\b(fir\w*|trigger\w*|load\w*|kick\w* in|"
            r"rout\w*|activat\w*)",
            _STRONG + 6,
        ),
        (
            r"\b(never|not|isn'?t|aren'?t|stopped) (\w+ ){0,1}(fir\w*|trigger\w*|load\w*|activat\w*) "
            r"(\w+ ){0,2}(modes?|skills?|hooks?|router|persona)\b",
            _STRONG + 6,
        ),
        # "make sure the modes are firing": checking the harness works.
        (
            r"\b(make sure|check|verify|confirm)( that)? (the |our |its )?(modes?|skills?|hooks?|"
            r"router|routing) (are |is )?(actually )?(fir\w*|trigger\w*|load\w*|work\w*)",
            _STRONG + 6,
        ),
    ),
    "awino-consult": (
        (
            r"^\s*(what('?s| is| are)|how (should|do|does|can) (i|we|you)|which|why (should|would)|"
            r"when (should|do)|is it better|explain)\b",
            _WEAK,
        ),
        (
            r"\b(harness|context (window|management|engineering)|manage context|prompt caching|"
            r"multi-agent pattern|agent pattern|tool design|subagents? vs|orchestration pattern)\b",
            _STRONG,
        ),
        # Choosing between options is a consult, not a request to build one.
        (
            r"\b(compare (these|those|some|a few|two|the two) (\w+ )?(frameworks?|options|tools|"
            r"librar(y|ies)|approaches|agents|models|patterns)|pros and cons|trade-?offs? (of|between)|"
            r"which (\w+ ){0,2}(frameworks?|librar(y|ies)|tools?|approach(es)?|patterns?) "
            r"(should|to|would|could|fits?|is best)|what (frameworks?|tools?|libraries) could help)\b",
            _STRONG,
        ),
    ),
    "awino-discover": (
        (
            r"\b(i have an idea|an idea for|new (app|product|project|startup) idea|"
            r"(repo|project|folder) is (empty|new)|what (are|should) we (be )?building|"
            r"figure out what we('?re| are) building|not sure what (to build|this project is)|"
            r"requirements for|who is (it|this) for|build something|"
            r"(don'?t|do not) know what (to build|yet|it should be)|not sure what (to build|it should do))\b",
            _STRONG,
        ),
        # Outranks Deep Plan's generic "before we write ..." when the thing being
        # settled is what the project is for, i.e. before there is a spec at all.
        (
            r"\b(what (this|the|our) (project|repo|codebase|app) is (for|supposed to)|"
            r"before (we|i|you) write (a|the) (spec|requirements?|prd))\b",
            _STRONG + 12,
        ),
    ),
    "awino-rpi": (
        (
            r"\b(refactor\w*|migrat\w*|restructur\w*|rewrite|re-architect\w*|port (it|this|the)|"
            r"across (all )?(the )?(services|modules|files|codebase|repo)|"
            r"(move|switch|convert) (the |our |this )?[\w-]+( [\w-]+)? (from|to) [\w-]+|"
            r"replace [\w-]+ with [\w-]+)\b",
            _STRONG,
        ),
        # A whole-repo analysis is RPI research, not a one-file answer.
        (
            r"\banaly[sz]e (this|the|our|my) (repo|repository|codebase)\b",
            _STRONG,
        ),
        (
            r"\b(add|implement|build|introduce)\b.{0,40}\b(endpoint|feature|support|module|api|page)\b",
            _STRONG,
        ),
    ),
    "awino-author-agent": (
        (
            r"\b(build|create|make|write|design|set up|spin up)( me)? (an?|the|new|my|our) "
            r"(\w+ )?(sub-?agent|agent|assistant|bot)\b",
            _STRONG,
        ),
        (
            r"\b(create|write|design|improve|fix|review)( me)? (an?|the|this|my|our) "
            r"(\w+ ){0,2}prompt\b",
            _STRONG,
        ),
    ),
    "awino-author-tool": (
        (
            r"\b(i need|build|make|create|write)( me)? (an?|the) (\w+ )?(tool|script|hook|"
            r"mcp server|cli command|recipe|linter)\b",
            _STRONG,
        ),
        (
            r"\b(hook or (a )?skill|skill or (a )?hook|should (this|it) be an? (hook|skill|script|tool|mcp))",
            _STRONG,
        ),
    ),
    "awino-memory": (
        (
            r"(^\s*remember\b|\bremember (that|this)\b|\bdon'?t forget\b|\bkeep in mind\b|"
            r"\bnote (that|for later)\b|\bwhat (did|have) we (decide|agree|choose)\w*|"
            r"\bwhat was decided\b|\bwhy did we (choose|decide|pick)\b)",
            _STRONG,
        ),
    ),
    "awino-self-update": (
        (
            r"\b(update yourself|update awino|upgrade (yourself|awino)|refresh (your|the) knowledge|"
            r"self[- ]update|are you up to date|latest version of awino|update the knowledge|"
            r"(upgrade|update) (the|this|our) plugin|newest version|check for (\w+ )?updates?\s*$|"
            r"is there an update|any updates)\b",
            _STRONG,
        ),
    ),
    # Mission first (0.9.12): the human's own writing or reasoning, to improve
    # it. Weighted above Brain's "sponsor" so "review my draft before I send it
    # to the sponsor" is a critique, not a brainstorm.
    "awino-critique": (
        (
            r"\b(critique|critici[sz]e|proofread|wordsmith|tighten|polish)\b.{0,30}\b(my|this|the|our)\b|"
            r"\b(review|check|look over|feedback on|edit)\s+(my|this)\s+(\w+ ){0,2}(draft|email|summary|"
            r"writing|abstract|paragraph|memo|message|update|write-?up|wording|sentence|intro\w*)\b|"
            r"\bmake (this|my|the) (\w+ )?(paragraph|email|summary|draft|text|sentence|abstract|"
            r"wording|message|update|intro\w*) (\w+ )?(clearer|better|tighter|shorter|more concise|"
            r"more readable)\b|"
            r"\bhow does (this|my) (\w+ )?(read|sound)\b|"
            r"\bis my (reasoning|argument|logic|thinking) (\w+ )?(sound|right|solid|valid)\b|"
            r"\bpoke holes in my\b|\bcritique my\b",
            _STRONG + 12,
        ),
    ),
    # A choice between real options, or whether to do a thing at all.
    "awino-decide": (
        (
            r"\b(torn between|can'?t decide|(going|go) back and forth|(going )?(round|around) in circles|(help me|need to) (decide|choose|make a decision)|"
            r"should (i|we) [^.?!]{3,90}\bor (not|just|wait|stay|keep|should|stick|\w+ \w+)\b|"
            r"pros and cons|is it worth (it|\w+ing)|which (option|one) should (i|we)|"
            r"(hard|tough|big) decision|second[- ]order (effects?|thinking|consequences)|mental models?|"
            r"what would you do in my (place|position|shoes))\b",
            _STRONG + 5,
        ),
    ),
    # How the work gets done, not one bug in it.
    "awino-kaizen": (
        (
            r"\b(kaizen|continuous(ly)? improve\w*|bottlenecks?|"
            r"what('?s| is) (slowing (me|us|this|it|things|everything) down|taking (me |us )?so long)|"
            r"(speed up|streamline|improve) (my|our|the|this|how (i|we)) (\w+ ){0,3}(process|workflow|routine|work)|"
            r"(process|workflow|routine) (is|takes|feels|has become) (\w+ )?(slow|long|forever|painful|clunky|tedious|messy)|"
            r"(process|workflow|routine) (so|too) (slow|long|painful|clunky|tedious|messy)|"
            r"streamline (it|my|our|how (i|we))|"
            r"(my|our) (\w+ ){1,3}(takes?|is taking|eats?) (me |us |up )?(forever|ages|too long|all day|hours)|"
            r"wast(e|es|ing) (so much |too much |a lot of )?time)\b",
            _STRONG + 5,
        ),
    ),
    "awino-visualize": (
        # Asking for a picture, not mentioning one: "the plot looks wrong" and
        # "whats in the deck folder" are not requests to draw anything.
        (
            r"\b(draw|make|create|build|design|generate|sketch|show|give|need|want|prepare|"
            r"produce|add|put together|turn (this|it|these|that|my|the \w+)|convert|improve|audit|review)\b.{0,40}"
            r"\b(dia?grams?|daigrams?|charts?|graphs?|plots?|visuali[sz]ations?|dashboards?|schematics?|"
            r"flow ?charts?|slides?|slide decks?|decks?|infographics?|mermaid|picture|image)\b|"
            r"^\s*(a |an )?(diagram|chart|graph|plot|flowchart|schematic|infographic) (of|for|showing)\b|"
            r"^\s*(please |can you )?(plot|chart|graph|diagram) \w+|"
            r"\b(draw|sketch) (me |out )?(a|an|the|this|it|how)\b|"
            r"\bvisu?a?li[sz]e\b",
            _STRONG,
        ),
    ),
    "awino-config-review": (
        (
            r"\b(review|audit|check|sanity[- ]check|look over)\b.{0,50}\b(config\w*|pyproject|toml|"
            r"ci|workflows?|justfile|makefile|lockfile|dependencies|settings|pre-commit)\b",
            _STRONG,
        ),
    ),
    "awino-bootstrap": (
        (
            r"\b(set ?up (this|the|a|my|our)? ?(project|repo|environment|venv|toolchain|dev env\w*)|"
            r"scaffold\w*|bootstrap\w*|initiali[sz]e (the |this )?(project|repo)|create a venv|"
            r"install (the )?dependencies|set ?up awino|(first time|new to) (using )?awino|"
            r"awino (folder|dir\w*) is (missing|gone)|get (it|this|the project) ready)\b",
            _STRONG,
        ),
    ),
    "awino-evidence": (
        (
            r"\b(evidence|citations?|cite|with sources|literature|peer[- ]reviewed|"
            r"systematic review|meta-analys\w*|what does the research say|papers? on)\b",
            _STRONG,
        ),
    ),
    "awino-reproducibility": (
        (
            r"\b(reproducib\w*|run ids?|snapshots?|provenance|audit trail|"
            r"experiment tracking|rerun\w* (it|the|this)|re-?run (this|the|an?) (experiment|analysis)|"
            r"reproduced? from scratch|data pipeline|re-?run (\w+ ){0,3}(experiment|analysis|pipeline)|"
            r"same seeds)\b",
            _STRONG,
        ),
    ),
    "awino-ralph": (
        (
            r"\b(until (all |every |the )*tests? pass\w*|keep (iterating|retrying|(trying|going)(?= (until|till|on (it|this))\b|[\s.!]*$))|"
            r"retry until|loop until|iterate until|until (it|they) (pass|work)|as many attempts)",
            _STRONG + 6,
        ),
    ),
    "awino-delegate": (
        (
            r"\b(in parallel|parallel (agents|workers|workstreams)|split (this|it|the work) "
            r"(across|between|into|among)|fan (it )?out|several agents|multiple agents|"
            r"independent (workstreams|parts|pieces)|"
            r"across (two|three|four|\d+|several|multiple|separate) (sub-?)?agents)\b",
            _STRONG + 6,
        ),
    ),
    "awino-brain": (
        (
            r"\b(sponsors?|white ?papers?|proposal|brain mode|problem space|"
            r"new to (this|the) (domain|field|space)|where (i|we) (could|can|might) help|"
            r"decision makers?)\b",
            _STRONG + 6,
        ),
        # Alone, "brainstorm" means Brain; next to a planning phrase, Deep Plan wins.
        # Typed fast it comes out "brainstrom", "brain storm" or "brain nic".
        (
            r"\bbr(ai|ia)n[\s-]?(st?[ro]{1,2}m|storm|strom|nic|dump)\w*\b|\bbounce (an |some )?ideas?\b",
            _STRONG,
        ),
        # Stuck, unclear or tangled: understanding is the work.
        (
            r"\bsimplif\w*\b.{0,30}\b(problem|this|it)\b|"
            r"\b(don'?t|dont|not) (really |even |quite )?(know|sure|understand|get)\b.{0,20}\bproblem\b|"
            r"\bhelp me (think|understand|make sense)\b|\bi'?m (so )?(stuck|lost|confused)\b(?! on (this|the|an?) \w*(error|exception|bug|test))|"
            r"\bunderstand(ing)? the problem\b",
            _STRONG + 9,
        ),
        # Mission first (0.9.11): understanding and explaining the human's own
        # work. Measured on the labelled eval before and after.
        (
            r"\b(understand|articulate|make sense of)\b.{0,40}\b(task|project|problem|mission|"
            r"results?|findings|what (i|we)('m| am| are|'re) (doing|working on|solving))\b|"
            r"\bwhy (am i|are we|do i|do we) (doing|working on|building|solving)\b|"
            r"\b(the )?(real |actual )?problem (we|i)('re| are| am)? (actually )?solving\b|"
            r"\bwhat('?s| is) the (real |actual )?problem\b|\bheilmeier\b|"
            r"\b(bigger|big) picture\b|\b(the )?impact of (this|the|our|my)\b|"
            r"\bso (that )?(i|we) (can )?understand\b",
            _STRONG + 6,
        ),
        (
            r"\b(explain|present|pitch|describe|walk)\b.{0,50}\b(manager|boss|task lead|sponsors?|"
            r"stakeholders?|leadership|non-?technical|audience|program manager)\b|"
            r"\btell (the|our|a) story\b|\b(30|thirty)[- ]second (version|pitch|summary)\b|"
            r"\belevator pitch\b|\bget better at (explaining|presenting|articulating)\b|"
            r"\bwhat (did we do|we did)\b.{0,60}\b(notice\w*|next)\b",
            _STRONG + 6,
        ),
    ),
    "awino-deepplan": (
        (
            r"\b(deep ?plan\w*|in[- ]depth plan\w*|plan\w* (\w+ ){0,3}(in depth|in detail|"
            r"properly|carefully|thoroughly)|planning mode|grill (me|us|this|the plan)|"
            r"before (we|i|you) (build|execute|start|code|implement|write)\w*( anything)?|"
            r"break (this|it|the problem|the work) (down|into)|think (this|it) through|"
            r"let'?s plan|plan (it|this) out|what steps (we|do we) need|"
            r"define the problem|how (will|do|would) we know (it'?s|its|we'?re|it is) done|"
            r"what needs to (get )?(be )?done|(break|split) (\w+ ){0,2}by priority|"
            r"prioriti[sz]e (the |these |our )?(steps|work|tasks)|planning session|"
            r"thinking (and|&) plann\w*|(steps|plan) (into|in) seeds|"
            r"(make|create|write|draft|come up with) (me )?(a|the) (\w+ )?plan\b|"
            r"plan and (then )?execute|stress[- ]?test (it|the plan|this plan|my plan))\b",
            _STRONG + 6,
        ),
    ),
}
_INTENT_RE = {
    skill: tuple((re.compile(pattern, re.I), weight) for pattern, weight in phrases)
    for skill, phrases in INTENT_PHRASES.items()
}


# "we don't need to visualize anything": naming a thing to decline it.
_DECLINED = re.compile(
    r"\b(no need (to|for)|(don'?t|dont|do not|didn'?t) (need|want)( to)?|"
    r"(don'?t|dont|do not|stop|without|instead of|skip)( the)? "
    r"(\w+ing|make|draw|create|build|add|show))\b[^,.;!?\n]*?"
    r"\b(visuali[sz]\w*|diagrams?|charts?|graphs?|plots?|dashboards?|slides?|decks?|pictures?|images?)\b",
    re.I,
)


def intent_scores(request: str) -> dict[str, int]:
    """Phrase scores per canonical skill for a raw request (nonzero only)."""
    text = _DECLINED.sub(" ", request or "")
    scores: dict[str, int] = {}
    for skill, phrases in _INTENT_RE.items():
        score = sum(weight for pattern, weight in phrases if pattern.search(text))
        if score:
            scores[skill] = score
    return scores


def clear_intent(request: str, available: set[str] | None = None) -> str | None:
    """The one skill the phrases settle on, or None when nothing strong fires or
    two skills are within a weak phrase of each other."""
    scores = {
        k: v for k, v in intent_scores(request).items() if available is None or k in available
    }
    if not scores:
        return None
    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    top, score = ranked[0]
    if score < _STRONG:
        return None
    if len(ranked) > 1 and score - ranked[1][1] < _WEAK:
        return None
    return top


def _intent_skill(words: set[str]) -> str | None:
    # Compared against stemmed tokens, so listed in stemmed form.
    concrete_failure = {"bug", "error", "exception", "fail", "failure", "pytest"}
    vague_agent = {"agent", "misbehav", "behav", "badly", "keep", "ignor", "wrong"}
    presentation = {
        "presentation",
        "slide",
        "pitch",
        "persuad",
        "persuas",
        "slogan",
        "spis",
    }
    # Brain mode first: "prepare a sponsor presentation" is a thinking job
    # that ends in slides, not a request for a slide.
    brain = {"brain", "brainstorm", "sponsor", "whitepaper", "proposal"}
    if words & brain:
        return "awino-brain"
    if words & presentation:
        return "awino-visualize"
    if words & concrete_failure:
        return "awino-debug"
    if "agent" in words and len(words & vague_agent) >= 2:
        return "awino-triage"
    return None


def _read_skill(path: Path, source: str, precedence: int) -> Skill | None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        return Skill(path.parent.name, "", path.resolve(), source, precedence)
    parts = text.split("---", 2)
    if len(parts) < 3:
        return None
    metadata = yaml.safe_load(parts[1]) or {}
    name = str(metadata.get("name") or path.parent.name).strip()
    description = str(metadata.get("description") or "").strip()
    if not name:
        return None
    return Skill(name, description, path.resolve(), source, precedence)


# Short, stable status-header label per canonical skill. The header's ``mode``
# field comes from this table (via the routed skill), never from the model.
SKILL_MODES: dict[str, str] = {
    "awino-author-agent": "author",
    "awino-author-tool": "author",
    "awino-bootstrap": "bootstrap",
    "awino-brain": "brain",
    "awino-config-review": "config-review",
    "awino-consult": "consult",
    "awino-critique": "critique",
    "awino-debug": "debug",
    "awino-decide": "decide",
    "awino-deepplan": "deep-plan",
    "awino-delegate": "build",
    "awino-discover": "discover",
    "awino-evidence": "research",
    "awino-kaizen": "improve",
    "awino-memory": "memory",
    "awino-ralph": "build",
    "awino-reproducibility": "research",
    "awino-rpi": "build",
    "awino-self-update": "self-update",
    "awino-triage": "debug",
    "awino-visualize": "visualize",
}


def mode_for_skill(name: str) -> str:
    """The header mode label for a routed skill (the bare name if unmapped)."""
    return SKILL_MODES.get(name, name.removeprefix("awino-"))
