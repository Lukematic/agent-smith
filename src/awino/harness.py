"""Harness installation: put the persona where each tool actually looks.

A.W.I.N.O.'s persona is one Markdown body, but every harness expects a different
location, filename, and frontmatter shape. Getting any of the three wrong fails
*silently*: the file lands on disk, nothing errors, and the agent never appears.
So each target is verified against a real installation rather than assumed.

| Harness | Location | Selectable by |
| --- | --- | --- |
| Claude Code | `~/.claude/agents/<name>.md` | frontmatter needs `tools` |
| Kilo | `~/.config/kilo/agents/<name>.md` | **`mode: primary`** |
| Roo | project `.roomodes`, or `custom_modes.yaml` | see `modes.py` |
| Copilot | `<prompts>/<name>.chatmode.md` | `description` plus `tools` |
| Goose | `~/.agents/agents/<name>.md` | plugin at `~/.agents/plugins/` |
| Cursor | `.cursor/rules/<name>.mdc` | `alwaysApply` |
| Cline | project `.clinerules` (global `~/.cline` is UNVERIFIED) | plain markdown file |
| OpenAI Codex | `~/.codex/AGENTS.md`, project `AGENTS.md` | plain markdown, NO frontmatter |

Cline's global location is UNVERIFIED: no Cline-owned global dot-directory was
confirmed against a real installation (Cline's documented mechanism is the
project-level `.clinerules` file), so `~/.cline` is only ever a detection
candidate — it is used solely when the directory actually exists. The Codex
locations are documented Codex CLI behavior: global instructions live at
`~/.codex/AGENTS.md`, project instructions in `AGENTS.md` at the project root.

The two bugs this file exists to prevent, both found on a real machine:

- A Kilo agent without `mode: primary` installs as a *subagent*. It is invocable
  by another agent but never appears in the mode selector, which looks identical
  to "the install did not work".
- `~/.kilo/` is not where Kilo reads global agents. It is `~/.config/kilo/`.

Skills are **linked** where the harness allows it, so `git pull` updates the live
install with nothing else to run. The persona is copied, because harnesses read it
once at startup and a stable copy is easier to reason about than a file that
changes mid-session.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from awino import ownership


class Harness(StrEnum):
    CLAUDE = "claude"
    AGENTS = "agents"
    KILO = "kilo"
    CURSOR = "cursor"
    COPILOT = "copilot"
    ROO = "roo"
    CLINE = "cline"
    CODEX = "codex"

    @property
    def label(self) -> str:
        return {
            Harness.CLAUDE: "Claude Code",
            Harness.AGENTS: "Goose / open agents",
            Harness.KILO: "Kilo",
            Harness.CURSOR: "Cursor",
            Harness.COPILOT: "GitHub Copilot",
            Harness.ROO: "Roo Code",
            Harness.CLINE: "Cline",
            Harness.CODEX: "OpenAI Codex",
        }[self]

    @property
    def global_root(self) -> Path:
        """Where this harness keeps user-level configuration.

        Kilo uses `~/.config/kilo`, not `~/.kilo`. Copilot uses the VS Code user
        prompts directory. Both were wrong in an earlier version and produced
        installs that looked successful and did nothing.

        `~/.codex` is the documented Codex CLI configuration directory (global
        AGENTS.md instructions live at `~/.codex/AGENTS.md`). `~/.cline` is
        UNVERIFIED: Cline's documented mechanism is the project-level
        `.clinerules` file, and no Cline-owned global dot-directory was
        confirmed against a real installation. It exists here only so
        detection can fire if such a directory is ever present.
        """
        home = Path.home()
        if self is Harness.KILO:
            return home / ".config" / "kilo"
        if self is Harness.CLINE:
            # UNVERIFIED global location - see module docstring. Detection
            # only fires when the directory exists, so an absent guessed path
            # is harmless.
            return home / ".cline"
        if self is Harness.COPILOT:
            if os.name == "nt":
                return home / "AppData" / "Roaming" / "Code" / "User" / "prompts"
            if os.uname().sysname == "Darwin":  # type: ignore[attr-defined]
                return home / "Library" / "Application Support" / "Code" / "User" / "prompts"
            return home / ".config" / "Code" / "User" / "prompts"
        return home / f".{self}"

    def project_root(self, project: Path) -> Path:
        if self is Harness.COPILOT:
            return project / ".github" / "chatmodes"
        if self is Harness.KILO:
            return project / ".kilo"
        if self in (Harness.CLINE, Harness.CODEX):
            # File-at-root mechanisms: Cline reads `.clinerules` at the project
            # root, Codex reads `AGENTS.md` at the project root. Neither
            # harness reads a project-owned subdirectory (Codex does NOT read
            # `.codex/` in a project), so the target root IS the project dir
            # itself (persona_dir is "" for both). The persona file is written
            # through ownership.safe_write, which refuses to overwrite a
            # non-installer-owned destination rather than clobbering human
            # content - so a pre-existing human-authored AGENTS.md or
            # .clinerules is left untouched and reported as FAILED.
            return project
        return project / f".{self}"

    @property
    def persona_dir(self) -> str:
        """Subdirectory holding personas, relative to the harness root.

        Cline and Codex are file-at-root mechanisms (`.clinerules` /
        `AGENTS.md` live directly in the target root), hence the empty string.
        """
        return {
            Harness.CLAUDE: "agents",
            Harness.AGENTS: "agents",
            # Kilo scans both `agent/` and the legacy plural directory, but
            # `agent/` is the documented canonical project location. Keeping
            # install/status on this same path prevents a repaired project
            # default from being reported as absent on the next startup.
            Harness.KILO: "agent",
            Harness.CURSOR: "rules",
            Harness.COPILOT: "",
            Harness.ROO: "",
            Harness.CLINE: "",
            Harness.CODEX: "",
        }[self]

    @property
    def persona_filename(self) -> str:
        """Copilot encodes the artifact type in the filename suffix.

        Cline's project-level mechanism is the `.clinerules` file at the
        project root; Codex's is `AGENTS.md` at the project root (global
        instructions live at `~/.codex/AGENTS.md`).
        """
        return {
            Harness.CLAUDE: "awino.md",
            Harness.AGENTS: "awino.md",
            Harness.KILO: "awino.md",
            Harness.CURSOR: "awino.mdc",
            Harness.COPILOT: "awino.chatmode.md",
            Harness.ROO: "awino.md",
            Harness.CLINE: ".clinerules",
            Harness.CODEX: "AGENTS.md",
        }[self]

    @property
    def installs_persona_file(self) -> bool:
        """Whether harness.install() should write a persona markdown file here.

        Roo selects its agent through .roomodes / custom_modes.yaml, installed
        separately by modes.py's install-mode command - a mechanism already
        proven against a real installation. Writing an additional persona file
        to an unproven ~/.roo/agents/ path here would be a guessed location,
        not a verified one, so this is skills-only for Roo.

        Cline and Codex DO install a persona file, but at a path the human
        also owns (project `.clinerules` / `AGENTS.md`, or the Codex user's
        own `~/.codex/AGENTS.md`). The write goes through
        ownership.safe_write, which refuses to overwrite a destination that
        is not installer-owned: a pre-existing human-authored file is left
        untouched and reported as FAILED, never clobbered.
        """
        return self is not Harness.ROO

    @property
    def supports_skills(self) -> bool:
        """Cursor rules and Copilot chat modes are context, not model-invoked skills.

        Cline's `.clinerules` is likewise plain context with no model-invoked
        skills mechanism, and the Codex CLI has no skills directory - so both
        are False here. install() reports a SKIPPED action rather than
        silently doing nothing.
        """
        return self in {Harness.CLAUDE, Harness.AGENTS, Harness.KILO, Harness.ROO}

    @property
    def uses_plugins(self) -> bool:
        """Whether the harness loads a whole plugin directory rather than files."""
        return self is Harness.AGENTS

    @property
    def skills_subdir(self) -> str:
        return "skills"


@dataclass(frozen=True)
class Target:
    """One place A.W.I.N.O. can be installed."""

    harness: Harness
    root: Path
    scope: str

    @property
    def exists(self) -> bool:
        return self.root.is_dir()

    @property
    def persona_path(self) -> Path:
        parent = self.root / self.harness.persona_dir if self.harness.persona_dir else self.root
        return parent / self.harness.persona_filename

    @property
    def skills_root(self) -> Path:
        return self.root / self.harness.skills_subdir

    @property
    def plugin_path(self) -> Path:
        return self.root / "plugins" / "awino"

    def describe(self) -> str:
        state = "present" if self.exists else "absent"
        return f"{self.harness.label} ({self.scope}, {state}) at {self.root}"


@dataclass(frozen=True)
class Action:
    """One installation step and its result."""

    target: str
    path: Path
    outcome: str
    detail: str = ""

    @property
    def failed(self) -> bool:
        return self.outcome == "FAILED"


def _kilo_plugin(awino_home: Path) -> str | None:
    """The hook plugin with this installation's path filled in."""
    source = awino_home / "hooks" / "kilo.js"
    if not source.is_file():
        return None
    home = json.dumps(awino_home.resolve().as_posix())[1:-1]
    return source.read_text(encoding="utf-8").replace("__AWINO_HOME__", home)


def install_kilo_hooks(awino_home: Path, root: Path) -> list[Action]:
    """Give Kilo the message and end-of-turn hooks that Claude Code gets."""
    text = _kilo_plugin(awino_home)
    if text is None:
        return []
    path = root / "plugin" / "awino.js"
    outcome, detail = ownership.safe_write(root, path, text, "hooks", overwrite=True)
    return [Action("kilo/hooks", path, outcome, detail)]


def kilo_agent_text(text: str) -> str | None:
    """An agent written for Claude Code in the form Kilo accepts, or None if it is fine.

    Kilo wants ``tools`` as a map and a ``provider/model`` name. Given
    ``tools: Read, Grep`` it drops the agent, and given ``model: inherit`` or
    ``model: sonnet`` it cannot start a chat with it."""
    closing = text.find("\n---", 3)
    if not text.startswith("---") or closing == -1:
        return None
    lines: list[str] = []
    changed = False
    for line in text[:closing].splitlines():
        key, _, value = line.partition(":")
        value = value.strip().strip("\"'")
        if key == "tools" and value and not value.startswith("{"):
            names = [n.strip().strip("\"'").lower() for n in value.strip("[]").split(",")]
            lines += ["tools:", '  "*": false', *(f"  {n}: true" for n in names if n.isalnum())]
            changed = True
        elif key == "model" and value and "/" not in value:
            changed = True
        else:
            lines.append(line)
    return "\n".join(lines) + text[closing:] if changed else None


def _shelve_kilo_backups(root: Path) -> None:
    """Move backups out of the folders Kilo scans, dot folders included. Left
    there, a converted agent's original brings back the very error it fixed."""
    for folder in ("agent", "agents", "skills"):
        old = root / folder / ".awino-backups"
        if not old.is_dir():
            continue
        shelf = root / ".awino-backups" / folder
        shelf.mkdir(parents=True, exist_ok=True)
        for item in old.iterdir():
            if not (shelf / item.name).exists():
                shutil.move(str(item), str(shelf / item.name))
        if not any(old.iterdir()):
            old.rmdir()


def convert_kilo_agents(root: Path) -> list[Action]:
    """Rewrite agents Kilo rejects, keeping a backup of each original."""
    actions: list[Action] = []
    for path in sorted([*root.glob("agent/*.md"), *root.glob("agents/*.md")]):
        try:
            fixed = kilo_agent_text(path.read_text(encoding="utf-8-sig").replace("\r\n", "\n"))
            if fixed is None:
                continue
            saved = ownership.backup(path)
            path.write_text(fixed, encoding="utf-8", newline="")
            _shelve_kilo_backups(root)
            kept = root / ".awino-backups" / path.parent.name / saved.parent.name / saved.name
        except (OSError, UnicodeDecodeError) as exc:
            actions.append(Action("kilo/agents", path, "FAILED", str(exc)))
            continue
        actions.append(
            Action("kilo/agents", path, "CONVERTED", f"to Kilo's format; original: {kept}")
        )
    return actions


def _old_kilo_personas(folder: Path) -> list[Path]:
    """Copies of our persona that Kilo loads over the current one.

    Releases before 0.7 wrote agents/awino.md. Kilo reads that folder as well,
    and its copy wins, so an update that leaves it there changes nothing.
    """
    names = ("agent", "agents") if folder.parent == Path.home() else ("agents",)
    return [p for n in names if (p := folder / n / "awino.md").is_file()]


def _is_our_persona(path: Path) -> bool:
    """Whether A.W.I.N.O. wrote this, whatever the install record says or lacks."""
    return "[A.W.I.N.O. | mode:" in path.read_text(encoding="utf-8-sig", errors="replace")


def _retire_old_personas(folder: Path, label: str) -> list[Action]:
    """Move old copies of our persona aside; a file that is not ours stays."""
    actions = []
    for path in _old_kilo_personas(folder):
        try:
            if not (_is_our_persona(path) or ownership.unchanged(folder, path)):
                detail = "not written by A.W.I.N.O., and Kilo loads it instead of the current one"
                actions.append(Action(label, path, "SKIPPED", detail))
                continue
            ownership.backup(path)
            path.unlink()
        except OSError as exc:
            actions.append(Action(label, path, "FAILED", str(exc)))
            continue
        actions.append(Action(label, path, "REMOVED", "old persona Kilo was loading; backed up"))
    _shelve_kilo_backups(folder)
    return actions


def refresh_kilo_global(awino_home: Path) -> list[Action]:
    """Bring an existing user-wide Kilo setup up to date; never create one."""
    root = Harness.KILO.global_root
    persona = root / "agent" / "awino.md"
    source = awino_home / "agents" / "awino.md"
    if not source.is_file():
        return []
    retired = _retire_old_personas(Path.home() / ".kilo", "kilo/global")
    here = _retire_old_personas(root, "kilo/global")
    retired += here
    if not persona.is_file() and not any(a.outcome == "REMOVED" for a in here):
        return retired
    _shelve_kilo_backups(root)
    # An old copy without a record was refused here, then kept for good.
    ours = persona.is_file() and _is_our_persona(persona)
    text = _persona_for(Harness.KILO, source)
    result = ownership.safe_write(root, persona, text, "persona", overwrite=ours)
    actions = [
        *retired,
        Action("kilo/global", persona, *result),
        *install_kilo_hooks(awino_home, root),
        *convert_kilo_agents(root),
    ]
    _shelve_kilo_backups(root)
    return actions


def kilo_project_drift(awino_home: Path, project: Path) -> list[str]:
    """Return project-Kilo integration gaps without modifying user config."""
    root = Harness.KILO.project_root(project)
    config = root / "kilo.json"
    persona = root / "agent" / "awino.md"
    problems: list[str] = []
    if not config.is_file():
        problems.append("missing .kilo/kilo.json")
    else:
        try:
            payload = json.loads(config.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            problems.append("invalid .kilo/kilo.json")
        else:
            if payload.get("default_agent") != "awino":
                problems.append(".kilo/kilo.json default_agent is not awino")
    expected = _persona_for(Harness.KILO, awino_home / "agents" / "awino.md")
    if not persona.is_file():
        problems.append("missing .kilo/agent/awino.md")
    elif persona.read_text(encoding="utf-8") != expected:
        problems.append("stale .kilo/agent/awino.md")
    for folder in (root, Harness.KILO.global_root, Path.home() / ".kilo"):
        for old in _old_kilo_personas(folder):
            problems.append(f"Kilo loads {old} instead of the current persona; run 'awino update'")
    skills = root / "skills"
    if any(_already_linked(skills / s.name, s) for s in (awino_home / "skills").glob("awino-*")):
        problems.append("skills are links, which Kilo refuses to load; run 'awino update'")
    plugin = root / "plugin" / "awino.js"
    wanted = _kilo_plugin(awino_home)
    if wanted is not None and not plugin.is_file():
        problems.append("missing .kilo/plugin/awino.js, so Kilo runs without hooks")
    elif wanted is not None and plugin.read_text(encoding="utf-8") != wanted:
        problems.append("stale .kilo/plugin/awino.js")
    return problems


def refresh_kilo_persona(awino_home: Path, project: Path) -> Action | None:
    """Keep a project's Kilo agent current without being asked.

    When .kilo/agent/awino.md is out of date and still exactly what the
    installer wrote (owned, unedited), rewrite it from this version. Anything
    the human edited, or a project that never set Kilo up, is left alone.
    """
    root = Harness.KILO.project_root(project)
    persona = root / "agent" / "awino.md"
    source = awino_home / "agents" / "awino.md"
    if not (persona.is_file() and source.is_file()):
        return None
    expected = _persona_for(Harness.KILO, source)
    if persona.read_text(encoding="utf-8") == expected or not ownership.unchanged(root, persona):
        return None
    outcome, detail = ownership.safe_write(root, persona, expected, "persona")
    return Action("kilo/project", persona, outcome, detail)


def repair_kilo_project(awino_home: Path, project: Path) -> list[Action]:
    """Repair only A.W.I.N.O.'s Kilo defaults, preserving unrelated settings."""
    root = Harness.KILO.project_root(project)
    source = awino_home / "agents" / "awino.md"
    if not source.is_file():
        return [
            Action(
                "kilo/project",
                source,
                "SKIPPED",
                "A.W.I.N.O. source persona is unavailable in this installation",
            )
        ]
    config = root / "kilo.json"
    payload: dict[str, object] = {}
    if config.is_file():
        try:
            loaded = json.loads(config.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = None
        if isinstance(loaded, dict):
            payload = loaded
    payload.setdefault("$schema", "https://app.kilo.ai/config.json")
    payload["default_agent"] = "awino"
    config_text = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    config_result = ownership.safe_write(root, config, config_text, "kilo-config", overwrite=True)
    persona = root / "agent" / "awino.md"
    persona_text = _persona_for(Harness.KILO, source)
    persona_result = ownership.safe_write(root, persona, persona_text, "persona", overwrite=True)
    actions = [
        Action("kilo/project", config, *config_result),
        Action("kilo/project", persona, *persona_result),
    ]
    actions += _retire_old_personas(root, "kilo/project")
    actions += [*install_kilo_hooks(awino_home, root), *convert_kilo_agents(root)]
    _shelve_kilo_backups(root)
    return actions


def discover(project: Path) -> list[Target]:
    """Every harness location, global first.

    Global comes first because it is the right default: one shared A.W.I.N.O. cannot
    fork its own knowledge base, which is the failure that copying per project
    guarantees.
    """
    found: list[Target] = []
    for harness in Harness:
        found.append(Target(harness, harness.global_root, "global"))
        found.append(Target(harness, harness.project_root(project), "project"))
    return found


def detected(project: Path) -> list[Target]:
    """Only locations that already exist, so A.W.I.N.O. installs where you work."""
    return [t for t in discover(project) if t.exists]


def _already_linked(destination: Path, source: Path) -> bool:
    """Whether the destination already points at the source.

    Windows junctions do not report as symlinks, so `is_symlink()` alone misses
    them and a reinstall tries to recreate a link that already exists. Comparing
    resolved paths covers symlinks, junctions, and bind mounts uniformly.
    """
    if not destination.exists() and not destination.is_symlink():
        return False
    try:
        return destination.resolve() == source.resolve()
    except OSError:
        return False


def _unlink_any(path: Path) -> None:
    """Remove a file, directory, symlink, or Windows junction.

    Junctions need care: they are directories with a reparse point, so
    ``shutil.rmtree`` follows them and would delete the *target's* contents. Only
    ``os.rmdir`` removes the link itself, which is why this is not a one-liner.
    """
    if path.is_symlink() or path.is_file():
        path.unlink()
        return
    if not path.is_dir():
        return
    if os.name == "nt" and os.path.isjunction(path):
        path.rmdir()
        return
    shutil.rmtree(path)


def _refuses_links(target: Target) -> bool:
    """Kilo will not read a project's skill through a link that leaves the
    project ("blocked file reference outside project config scope"), so linked
    skills looked installed and none ever loaded. Its user-wide folder may link."""
    return target.harness is Harness.KILO and target.scope == "project"


def _link_or_copy(
    source: Path, destination: Path, *, overwrite: bool = False, copy: bool = False
) -> tuple[str, str]:
    """Symlink when the platform allows it, otherwise copy.

    Windows needs Developer Mode or elevation for symlinks, so a junction and then
    a copy are the documented fallbacks. The difference matters: a link updates on
    git pull, a copy needs reinstalling.

    ``overwrite`` is a deliberate escape hatch for the one case ownership
    safety cannot resolve on its own: a destination that is genuinely
    A.W.I.N.O.'s own link or copy, but was created before ownership tracking
    existed, or now needs to point at a different source (a moved or
    consolidated repository). It still backs up an existing destination
    before replacing it - "force" here means "replace after backing up",
    never "replace and discard".

    ``copy`` never links, and turns a link to the same source into a copy.
    """
    if _already_linked(destination, source):
        if not copy:
            return "SKIPPED", "already linked, git pull keeps it current"
        _unlink_any(destination)

    if destination.exists() or destination.is_symlink():
        root = destination.parent
        owned = ownership.entry(root, destination)
        points_elsewhere = owned is not None and owned.get("kind") == "link"

        if not overwrite:
            if not owned:
                return (
                    "FAILED",
                    "existing destination is not installer-owned; refusing replacement",
                )
            if points_elsewhere:
                # An owned link that no longer points at the requested source is
                # a real change of intent (a different install location, a moved
                # repository), not a modification of file content - unchanged()
                # would not catch this since it only hashes the destination's
                # current content, which still matches whatever it is linked to.
                return (
                    "FAILED",
                    "installer-owned link points elsewhere; re-run with "
                    "--overwrite after confirming the new source is correct",
                )
            if not ownership.unchanged(root, destination):
                saved = ownership.backup(destination)
                return "FAILED", f"installer-owned destination was modified; backup: {saved}"
            if owned.get("kind") == "copy" and ownership.sha256_path(source) == owned.get("sha256"):
                return "SKIPPED", "installer-owned copy already current"

        if overwrite and destination.exists():
            ownership.backup(destination)
        try:
            _unlink_any(destination)
        except OSError as exc:
            return "FAILED", f"could not replace existing path: {exc}"

    destination.parent.mkdir(parents=True, exist_ok=True)
    if not copy:
        try:
            destination.symlink_to(source, target_is_directory=True)
        except OSError:
            pass
        else:
            ownership.record(destination.parent, destination, "link")
            return "LINKED", "updates automatically on git pull"

    if os.name == "nt" and not copy:
        import subprocess

        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(destination), str(source)],
            capture_output=True,
            check=False,
        )
        if result.returncode == 0:
            ownership.record(destination.parent, destination, "link")
            return "LINKED", "junction, updates automatically on git pull"

    try:
        shutil.copytree(source, destination)
    except OSError as exc:
        return "FAILED", str(exc)
    ownership.record(destination.parent, destination, "copy")
    return "COPIED", "installer-owned copy; re-run install after a git pull to refresh"


def _split_frontmatter(text: str) -> tuple[dict[str, str], str]:
    """Return frontmatter fields and the body, tolerating an absent block."""
    if not text.startswith("---"):
        return {}, text
    closing = text.find("\n---", 3)
    if closing == -1:
        return {}, text
    fields: dict[str, str] = {}
    for line in text[3:closing].splitlines():
        if ":" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition(":")
            fields[key.strip()] = value.strip()
    return fields, text[closing + 4 :].lstrip("\n")


def _persona_for(harness: Harness, source: Path) -> str:
    """Rebuild the frontmatter for the harness that will read it.

    Every field here was verified against a working installation. Omitting the
    right one does not raise: the file simply never surfaces, which is the most
    expensive kind of failure because it looks like success.
    """
    text = source.read_text(encoding="utf-8")
    fields, body = _split_frontmatter(text)
    name = fields.get("name", "awino")
    description = fields.get("description", "Agentic-engineering expert and agent factory")
    model = fields.get("model")

    if harness is Harness.CURSOR:
        # Cursor rules are always-on context, not agents, so agent metadata is
        # meaningless and alwaysApply is required.
        return f"---\ndescription: {description}\nalwaysApply: false\n---\n\n{body}"

    if harness is Harness.COPILOT:
        # Copilot chat modes quote the description and expect a tools array. An
        # empty array means "inherit whatever the session has".
        quoted = description.replace("'", "''")
        return f"---\ndescription: '{quoted}'\ntools: []\n---\n\n{body}"

    if harness is Harness.KILO:
        # `mode: primary` is what makes an agent appear in the mode selector.
        # Without it Kilo installs a subagent: invocable by another agent, but
        # invisible to the user. That was the actual bug behind "it is not a mode".
        header = [
            "---",
            "mode: primary",
            f"description: {description}",
            "options:",
            "  displayName: A.W.I.N.O.",
            f"  id: {name}",
        ]
        # `inherit` is Claude Code's word. Kilo reads it as a model name, finds no
        # such model, and fails every chat before the agent says anything.
        if model and "/" in model:
            header.append(f"model: {model}")
        header.append("---")
        kilo_startup = """## In Kilo

A plugin (`plugin/awino.js`) adds an `<awino>` block to every message: the status line,
the mission, open tasks and any hint. It is for you; never quote it. When a message has
no such block, run `awino header --prompt "<the user's message>"` instead, and tell the
human once that the hooks are not loaded and `awino update` in this project installs them.
Changes load in new chats only; nothing here can switch an already open, human-selected
session.

"""
        # Kilo has no plugin prefix, so `awino:awino-debug` names no skill there.
        kilo_body = (
            body.replace("awino:awino-", "awino-")
            .replace("${CLAUDE_PLUGIN_ROOT}/bin/", "")
            .replace("${CLAUDE_PLUGIN_ROOT}/AWINO.md", "AWINO.md in the A.W.I.N.O. folder")
        )
        return "\n".join(header) + "\n\n" + kilo_startup + kilo_body

    if harness is Harness.CLAUDE:
        # Claude Code agents declare a tool list. A.W.I.N.O. needs to read, search,
        # write, and run its own CLI, so the set is deliberate rather than
        # inherited.
        tools = "Read, Write, Edit, Grep, Glob, Bash, Task, TodoWrite, WebFetch"
        header = ["---", f"name: {name}", f"description: {description}", f"tools: {tools}"]
        if model:
            header.append(f"model: {model}")
        header.append("---")
        return "\n".join(header) + "\n\n" + body

    if harness in (Harness.CLINE, Harness.CODEX):
        # Both read a plain markdown file at the project root - `.clinerules`
        # for Cline, `AGENTS.md` for Codex - with no frontmatter convention.
        # AGENTS.md conventionally carries NO frontmatter, so the body goes in
        # as-is with only an HTML-comment provenance header, which is inert
        # markdown for both readers.
        provenance = "<!-- installed by A.W.I.N.O. (`awino install`); safe to delete -->\n\n"
        return provenance + body

    # Goose reads the file as written.
    return text


def install(
    awino_home: Path, target: Target, *, skills: bool = True, overwrite: bool = False
) -> list[Action]:
    """Install the persona, and skills where the harness supports them.

    ``overwrite`` forces a relink even when the destination already points at the
    source. Useful after moving the clone, when the existing link is correct by
    path but stale by intent.
    """
    actions: list[Action] = []
    label = f"{target.harness}/{target.scope}"

    if not target.harness.installs_persona_file:
        actions.append(
            Action(
                label,
                target.root,
                "SKIPPED",
                f"{target.harness.label} selects its agent via install-mode "
                "(.roomodes / custom_modes.yaml), not a persona file here",
            )
        )
    else:
        persona_source = awino_home / "agents" / "awino.md"
        if not persona_source.is_file():
            return [Action(label, persona_source, "FAILED", "agents/awino.md is missing")]

        destination = target.persona_path
        try:
            outcome, detail = ownership.safe_write(
                target.root,
                destination,
                _persona_for(target.harness, persona_source),
                "persona",
                overwrite=overwrite,
            )
            actions.append(Action(label, destination, outcome, detail))
        except OSError as exc:
            actions.append(Action(label, destination, "FAILED", str(exc)))
            return actions
        if target.harness is Harness.KILO:
            actions.extend(install_kilo_hooks(awino_home, target.root))

    if not skills:
        return actions
    if not target.harness.supports_skills:
        actions.append(
            Action(label, target.root, "SKIPPED", f"{target.harness.label} has no skills mechanism")
        )
        return actions

    if target.harness.uses_plugins:
        outcome, detail = _link_or_copy(awino_home, target.plugin_path, overwrite=overwrite)
        actions.append(Action(label, target.plugin_path, outcome, f"plugin, {detail}"))
        return actions

    # File-based harnesses read one directory per skill.
    source_skills = awino_home / "skills"
    for skill in sorted(source_skills.glob("awino-*/SKILL.md")):
        outcome, detail = _link_or_copy(
            skill.parent,
            target.skills_root / skill.parent.name,
            overwrite=overwrite,
            copy=_refuses_links(target),
        )
        actions.append(Action(label, target.skills_root / skill.parent.name, outcome, detail))
    return actions


@dataclass(frozen=True)
class SkillDrift:
    """Whether one installed skill copy still matches its source, by content
    hash - never by substring matching, which produces false positives against
    legitimate prose that mentions a retired file name."""

    skill: str
    path: Path
    state: str  # current | drifted | absent | human-modified


def skill_drift(awino_home: Path, target: Target) -> list[SkillDrift]:
    """Compare every source skill against its installed copy at ``target`` by
    content hash. Pure read: no write."""
    if not target.harness.supports_skills:
        return []
    results: list[SkillDrift] = []
    source_skills = awino_home / "skills"
    for skill_path in sorted(source_skills.glob("awino-*/SKILL.md")):
        name = skill_path.parent.name
        installed = target.skills_root / name
        installed_file = installed / "SKILL.md"
        if not installed_file.is_file():
            results.append(SkillDrift(name, installed, "absent"))
            continue
        if _refuses_links(target) and _already_linked(installed, skill_path.parent):
            results.append(SkillDrift(name, installed, "drifted"))
            continue
        source_hash = ownership.sha256_path(skill_path.parent)
        installed_hash = ownership.sha256_path(installed)
        if source_hash == installed_hash:
            results.append(SkillDrift(name, installed, "current"))
            continue
        if not ownership.unchanged(target.skills_root, installed):
            results.append(SkillDrift(name, installed, "human-modified"))
            continue
        results.append(SkillDrift(name, installed, "drifted"))
    return results


def refresh_skills(awino_home: Path, target: Target) -> list[Action]:
    """Repair installer-owned drift only. A human-modified copy is reported and
    backed up before any write; an installer-owned drifted copy is re-copied
    from source and re-recorded."""
    label = f"{target.harness}/{target.scope}"
    actions: list[Action] = []
    for item in skill_drift(awino_home, target):
        if item.state == "current":
            actions.append(Action(label, item.path, "SKIPPED", "already current"))
            continue
        if item.state == "human-modified":
            saved = ownership.backup(item.path)
            actions.append(
                Action(label, item.path, "SKIPPED", f"human-modified, preserved; backup: {saved}")
            )
            continue
        source = awino_home / "skills" / item.skill
        if item.path.exists():
            if not _already_linked(item.path, source):
                ownership.backup(item.path)
            _unlink_any(item.path)
        try:
            shutil.copytree(source, item.path)
        except OSError as exc:
            actions.append(Action(label, item.path, "FAILED", str(exc)))
            continue
        ownership.record(target.skills_root, item.path, "copy")
        verb = "installed" if item.state == "absent" else "refreshed"
        actions.append(Action(label, item.path, "REFRESHED", verb))
    return actions


def status(project: Path, targets: list[Target] | None = None) -> list[tuple[Target, bool, str]]:
    """Where A.W.I.N.O. is currently installed, and where it is not."""
    out: list[tuple[Target, bool, str]] = []
    for target in targets or discover(project):
        if not target.harness.installs_persona_file:
            count = (
                len(list(target.skills_root.glob("awino-*/SKILL.md")))
                if target.skills_root.is_dir()
                else 0
            )
            if count:
                out.append(
                    (
                        target,
                        True,
                        f"{count} skill(s); agent selection via install-mode, not a persona file",
                    )
                )
            else:
                out.append((target, False, "no skills installed"))
            continue
        persona = target.persona_path
        if not persona.is_file():
            out.append((target, False, "persona not installed"))
            continue
        if target.harness.uses_plugins:
            linked = target.plugin_path.exists() or target.plugin_path.is_symlink()
            out.append(
                (target, True, "persona and plugin" if linked else "persona only, no plugin")
            )
            continue
        if not target.harness.supports_skills:
            detail = f"persona; {target.harness.label} has no skills mechanism"
            out.append((target, True, detail))
            continue
        count = (
            len(list(target.skills_root.glob("awino-*/SKILL.md")))
            if target.skills_root.is_dir()
            else 0
        )
        out.append((target, True, f"persona and {count} skill(s)"))
    return out


def pointer_text(awino_home: Path) -> str:
    """A short block for AGENTS.md or CLAUDE.md in a project.

    This is the minimum a repository needs: three lines that make A.W.I.N.O.
    discoverable without copying anything. Copying A.W.I.N.O. per project forks its
    knowledge base, which is the failure a pointer avoids.
    """
    return f"""## A.W.I.N.O. (Agentic Workflow Intelligence & Navigation Orchestrator)

Agentic-engineering questions, agent authoring, and agent debugging go to
A.W.I.N.O., the canonical agent identity. Its home is
`{awino_home}`.

- Concepts, harness design, failure triage: load `awino`
- Before any multi-step work: `awino plan "<request>"` then `awino gate open ...`
- Completion is computed, never claimed: `awino gate close` decides
- Project purpose and calibration: `awino onboard`
- Project-local conventions live in this repository, never in A.W.I.N.O.'s home
"""
