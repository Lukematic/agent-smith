"""Filesystem layout for A.W.I.N.O.

Two roots, deliberately separated:

- **A.W.I.N.O. home** holds knowledge, skills, doctrine, and cross-project lessons.
  It is shared and must never be forked per project.
- **Target project** holds the run ledger, plans, and project-local memory. It is
  whatever repository the work is actually about.

Conflating them causes the two symmetric failures: writing a project's ledger into
A.W.I.N.O. pollutes the shared install, and copying A.W.I.N.O. into each project forks the
knowledge base. One place knows the difference, and that is this module.

``IdentityMap`` is the unified identity record: source (runtime home), target
(project), state (state root), interpreter, and plugin artifact in one place,
so startup, migration, and exams cannot disagree about which installation
they are running from.
"""

from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from pathlib import Path

HOME_MARKERS = ("plugin.json", "knowledge")
PROJECT_MARKERS = (
    ".git",
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    ".seeds",
    ".goosehints",
)


LEGACY_STATE_DIR = ".smith"
STATE_DIR = ".awino"


def migrate_legacy_dir(old: Path, new: Path) -> Path:
    """Rename a legacy ``.smith`` directory to ``.awino`` on first use.

    The rename is atomic (same filesystem), so there is no window where data
    is half-moved and no bytes are copied: zero data loss by construction.
    It runs lazily, at path-resolution time, so every command that touches
    project or user state migrates exactly once, on first run after upgrade.

    If ``.awino`` already exists the legacy directory is left untouched.
    ``.awino`` wins for reads and writes; the old directory is never deleted
    or merged silently, because guessing at a merge could destroy user data.

    Returns ``new`` if migration succeeded or ``.awino`` already existed,
    or ``old`` if migration failed, so callers have a working path.
    """
    if old.is_dir() and not new.exists():
        import shutil
        import time

        for attempt in range(5):
            try:
                old.rename(new)
                break
            except OSError:
                if attempt < 4:
                    time.sleep(0.05 * (attempt + 1))
                else:
                    try:
                        shutil.move(str(old), str(new))
                    except OSError:
                        return old
    return new if new.exists() or not old.exists() else old


def _user_home() -> Path:
    """Resolve the user's home directory portably across POSIX and Windows."""
    env_home = os.environ.get("HOME") or os.environ.get("USERPROFILE")
    if env_home:
        return Path(env_home).expanduser().resolve()
    return Path.home()


def project_state_dir(project_root: Path) -> Path:
    """The project's state directory, migrating ``.smith/`` to ``.awino/`` once.

    Existing projects keep working: the first command that resolves state
    transparently renames their ``.smith/`` to ``.awino/`` before returning.
    """
    return migrate_legacy_dir(project_root / LEGACY_STATE_DIR, project_root / STATE_DIR)


def user_config_dir() -> Path:
    """The per-user config directory, migrating ``~/.smith`` to ``~/.awino`` once."""
    home = _user_home()
    return migrate_legacy_dir(home / LEGACY_STATE_DIR, home / STATE_DIR)


@dataclass(frozen=True)
class IdentityMap:
    """One record naming source, target, state, interpreter, and plugin.

    Every identity-sensitive operation (startup reporting, the journaled
    ``.smith`` -> ``.awino`` cutover, exams) builds this from the same
    resolvers, so two commands cannot disagree about which installation,
    which project, or which interpreter they are running as.
    """

    runtime_home: Path
    """Source: the A.W.I.N.O. installation this process is running from."""
    target_project: Path
    """Target: the project the work is about (may equal the home root)."""
    state_root: Path
    """State: the canonical state directory for the target project."""
    interpreter: str
    """Python interpreter executing this process (``sys.executable``)."""
    plugin_artifact: Path | None
    """The Claude plugin artifact, when this installation ships one."""

    @classmethod
    def capture(
        cls,
        runtime_home: Path,
        target_project: Path,
        state_root: Path,
        plugin_artifact: Path | None = None,
    ) -> IdentityMap:
        return cls(
            runtime_home=runtime_home,
            target_project=target_project,
            state_root=state_root,
            interpreter=sys.executable,
            plugin_artifact=plugin_artifact,
        )

    def as_dict(self) -> dict[str, str]:
        """JSON-serialisable form for journals and reports."""
        return {
            "runtime_home": str(self.runtime_home),
            "target_project": str(self.target_project),
            "state_root": str(self.state_root),
            "interpreter": self.interpreter,
            "plugin_artifact": str(self.plugin_artifact) if self.plugin_artifact else "",
        }


@dataclass(frozen=True)
class AwinoPaths:
    """Resolved locations inside an A.W.I.N.O. installation."""

    root: Path

    @classmethod
    def discover(cls, start: Path | None = None) -> AwinoPaths:
        """Find the A.W.I.N.O. home directory.

        Resolution order, most explicit first:

        1. ``AWINO_HOME`` if set, with deprecated ``SMITH_HOME`` fallback.
        2. Walking upward from ``start``, which succeeds when invoked inside a clone.
        3. The package's own parent, which succeeds when running from a source tree.
        4. The bundled data inside an installed wheel, which is the only option when
           A.W.I.N.O. was installed with pip or uv tool and no clone exists.

        The bundle fallback matters because a wheel install has no repository. Without
        it the CLI would import fine and then fail on the first command that needs the
        knowledge registry, which is a confusing failure for a correct installation.
        """
        override = os.environ.get("AWINO_HOME") or os.environ.get("SMITH_HOME")
        if override:
            candidate = Path(override).expanduser().resolve()
            if cls._is_home(candidate):
                return cls(root=candidate)

        here = (start or Path.cwd()).resolve()
        for candidate in (here, *here.parents):
            if cls._is_home(candidate):
                return cls(root=candidate)

        # src/awino/paths.py -> src/awino -> src -> home
        source_tree = Path(__file__).resolve().parents[2]
        if cls._is_home(source_tree):
            return cls(root=source_tree)

        bundle = Path(__file__).resolve().parent / "_bundle"
        if bundle.is_dir():
            return cls(root=bundle)

        return cls(root=source_tree)

    @property
    def is_bundled(self) -> bool:
        """Whether this is a read-only wheel bundle rather than a writable clone.

        It matters for anything that writes: a bundle lives in site-packages, so
        lessons written there are lost on the next upgrade. Writable state belongs
        under the user's config directory instead.
        """
        return self.root.name == "_bundle"

    @property
    def writable_home(self) -> Path:
        """Where A.W.I.N.O. may write when installed as a wheel.

        A clone writes in place. A bundle cannot, so durable memory is redirected to
        ``~/.awino`` rather than silently written into site-packages. A pre-rename
        ``~/.smith`` is migrated on first use (see ``migrate_legacy_dir``).
        """
        if not self.is_bundled:
            return self.root
        return user_config_dir()

    @property
    def is_home(self) -> bool:
        """Is ``root`` A.W.I.N.O. itself, rather than a project it works on?"""
        return self._is_home(self.root)

    @staticmethod
    def _is_home(candidate: Path) -> bool:
        return all((candidate / marker).exists() for marker in HOME_MARKERS)

    # ── knowledge ────────────────────────────────────────────────────────────
    @property
    def knowledge(self) -> Path:
        return self.root / "knowledge"

    @property
    def registry(self) -> Path:
        return self.knowledge / "REGISTRY.yaml"

    @property
    def sources(self) -> Path:
        return self.knowledge / "SOURCES.yaml"

    @property
    def constitution(self) -> Path:
        """Canonical constitution, with fallback for pre-A.W.I.N.O. installs."""
        canonical = self.root / "AWINO.md"
        if canonical.exists():
            return canonical
        return self.root / "AGENT_SMITH.md"

    @property
    def cache(self) -> Path:
        return self.knowledge / "cache"

    @property
    def templates(self) -> Path:
        return self.root / "templates"

    @property
    def task_contract_template(self) -> Path:
        return self.templates / "task-contract.yaml"

    @property
    def manifest(self) -> Path:
        return self.knowledge / "MANIFEST.json"

    @property
    def drift_report(self) -> Path:
        return self.knowledge / "DRIFT.md"

    # ── memory ───────────────────────────────────────────────────────────────
    @property
    def memory(self) -> Path:
        return self.root / "memory"

    @property
    def lessons(self) -> Path:
        return self.memory / "lessons.md"

    @property
    def expertise(self) -> Path:
        return self.memory / "expertise"

    @property
    def session_log(self) -> Path:
        return self.memory / "SESSION_LOG.md"

    # ── authored artifacts ───────────────────────────────────────────────────
    @property
    def skills(self) -> Path:
        return self.root / "skills"

    @property
    def agents(self) -> Path:
        return self.root / "agents"

    @property
    def emitted(self) -> Path:
        return self.root / "emitted"

    @property
    def specs(self) -> Path:
        return self.root / "specs"

    @property
    def archive(self) -> Path:
        return self.root / "archive"

    @property
    def docs(self) -> Path:
        return self.root / "docs"

    def ensure_scaffold(self) -> list[Path]:
        """Create every directory A.W.I.N.O. expects. Returns those newly created."""
        wanted = [
            self.knowledge,
            self.cache,
            self.memory,
            self.expertise,
            self.skills,
            self.agents,
            self.emitted,
            self.specs,
            self.archive,
            self.docs,
        ]
        created = [d for d in wanted if not d.exists()]
        for d in wanted:
            d.mkdir(parents=True, exist_ok=True)
        gitignore = self.cache / ".gitignore"
        if not gitignore.exists():
            gitignore.write_text("*\n!.gitignore\n", encoding="utf-8")
        return created


@dataclass(frozen=True)
class ProjectPaths:
    """The repository the work is actually about.

    Distinct from A.W.I.N.O. home. Runs, plans, and project-local memory live here so
    that a shared A.W.I.N.O. install never accumulates one project's state, and a
    project never needs a copy of A.W.I.N.O.
    """

    root: Path
    is_awino_home: bool = False

    @classmethod
    def discover(cls, start: Path | None = None, home: AwinoPaths | None = None) -> ProjectPaths:
        """Find the repository containing ``start``.

        ``AWINO_PROJECT`` overrides everything; deprecated ``SMITH_PROJECT`` is a fallback.
        with a working directory that is not the project it is editing.

        A.W.I.N.O. home is skipped as a candidate unless nothing else matches. A.W.I.N.O. has
        its own ``pyproject.toml`` and ``.git``, so a naive upward walk from inside
        it would always stop there and every project would look like A.W.I.N.O. itself.
        """
        override = os.environ.get("AWINO_PROJECT") or os.environ.get("SMITH_PROJECT")
        if override:
            resolved = Path(override).expanduser().resolve()
            return cls(root=resolved, is_awino_home=cls._same(resolved, home))

        here = (start or Path.cwd()).resolve()
        fallback: Path | None = None
        for candidate in (here, *here.parents):
            if not any((candidate / marker).exists() for marker in PROJECT_MARKERS):
                continue
            if cls._same(candidate, home):
                # Remember it, but keep looking outward for the real project.
                fallback = fallback or candidate
                continue
            return cls(root=candidate, is_awino_home=False)

        if fallback is not None:
            # Only A.W.I.N.O. home matched, so the work genuinely is on A.W.I.N.O.
            return cls(root=fallback, is_awino_home=True)

        # No repository markers anywhere: treat the current directory as the
        # project rather than silently falling back to A.W.I.N.O. home, which would
        # write another project's state into the shared install.
        return cls(root=here, is_awino_home=cls._same(here, home))

    @staticmethod
    def _same(candidate: Path, home: AwinoPaths | None) -> bool:
        if home is None:
            return False
        try:
            return candidate.resolve() == home.root.resolve()
        except OSError:
            return False

    @property
    def name(self) -> str:
        return self.root.name

    # ── project-local state ──────────────────────────────────────────────────
    @property
    def awino_dir(self) -> Path:
        """Where A.W.I.N.O. keeps this project's state. Gitignorable, disposable.

        A pre-rename ``.smith/`` is migrated to ``.awino/`` on first access,
        so existing projects keep working without any manual step.
        """
        return project_state_dir(self.root)

    @property
    def runs(self) -> Path:
        return self.awino_dir / "run"

    @property
    def memory(self) -> Path:
        """Project-local memory. Conventions here, doctrine in A.W.I.N.O. home."""
        return self.awino_dir / "memory"

    @property
    def project_lessons(self) -> Path:
        return self.memory / "lessons.md"

    @property
    def thoughts(self) -> Path:
        """RPI output. Committed, because it documents this codebase."""
        return self.root / "thoughts"

    @property
    def research(self) -> Path:
        return self.thoughts / "research"

    @property
    def plans(self) -> Path:
        return self.thoughts / "plans"

    @property
    def seeds(self) -> Path:
        return self.root / ".seeds"

    def ensure_state(self) -> list[Path]:
        """Create the project-local directories A.W.I.N.O. writes to."""
        wanted = [self.awino_dir, self.runs, self.memory]
        created = [d for d in wanted if not d.exists()]
        for d in wanted:
            d.mkdir(parents=True, exist_ok=True)
        gitignore = self.awino_dir / ".gitignore"
        if not gitignore.exists():
            # Runs are disposable evidence; project lessons are worth keeping.
            gitignore.write_text("run/\n", encoding="utf-8")
        return created


@dataclass(frozen=True)
class Workspace:
    """A.W.I.N.O. home plus the project under work. The pair every command needs."""

    home: AwinoPaths
    project: ProjectPaths

    @classmethod
    def discover(cls, start: Path | None = None) -> Workspace:
        home = AwinoPaths.discover(start)
        project = ProjectPaths.discover(start, home=home)
        return cls(home=home, project=project)

    @property
    def working_on_self(self) -> bool:
        """True when A.W.I.N.O. is the project, which is its own special case.

        Developing A.W.I.N.O. is legitimate. Silently treating an unrelated project as
        A.W.I.N.O. is not, so the distinction is explicit rather than incidental.
        """
        return self.project.is_awino_home

    @property
    def nested_install(self) -> bool:
        """True when A.W.I.N.O. home sits directly inside the project it is working on.

        This is the ordinary layout: a `.awino/` home beside the project's other
        directories. It matters because the project's state directory and A.W.I.N.O.
        home would otherwise be the same path.
        """
        try:
            return self.project.awino_dir.resolve() == self.home.root.resolve()
        except OSError:
            return False

    @property
    def state_root(self) -> Path:
        """Where this project's runs and local memory live.

        Normally the project's own `.awino/`. When A.W.I.N.O. home *is* that directory,
        state moves to `<home>/state/` instead. Writing a project's ledger into
        A.W.I.N.O.'s own knowledge or memory directories would mix shared doctrine with
        one repository's history, which is the failure this resolves.
        """
        if self.nested_install:
            return self.home.root / "state"
        return self.project.awino_dir

    @property
    def runs(self) -> Path:
        return self.state_root / "run"

    @property
    def project_memory(self) -> Path:
        return self.state_root / "memory"

    def ensure_state(self) -> list[Path]:
        wanted = [self.state_root, self.runs, self.project_memory]
        created = [d for d in wanted if not d.exists()]
        for d in wanted:
            d.mkdir(parents=True, exist_ok=True)
        gitignore = self.state_root / ".gitignore"
        if not gitignore.exists():
            # Runs are disposable evidence; project lessons are worth keeping.
            gitignore.write_text("run/\n", encoding="utf-8")
        return created

    def describe(self) -> str:
        if self.working_on_self:
            return f"home={self.home.root.name} project=itself"
        layout = "nested" if self.nested_install else "sibling"
        return f"home={self.home.root.name} project={self.project.name} ({layout})"
