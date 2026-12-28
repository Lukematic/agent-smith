"""The ``awino.cli`` package keeps its shape.

Three properties that a split can silently lose: each command module declares
what it owns, library modules never reach back into the CLI, and the set of
registered commands is exactly the set that existed before the split. The
command names below were dumped from the pre-split monolithic ``cli.py``, so a
command that vanishes or gets renamed in a refactor fails here rather than in a
user's shell.
"""

from __future__ import annotations

import ast
from pathlib import Path

import typer

from awino import cli

SRC = Path(__file__).parents[1] / "src" / "awino"
CLI_PACKAGE = SRC / "cli"

# Every registered command, with sub-app prefixes. Seeded from the 4141-line
# cli.py before the package split (89 names), extended as commands were added
# afterwards: buddy (Phase 1), loop run ralph / loop run delegate / loop
# answer / loop default (Phase 2), loop close (outcome verdict), brief
# (stakeholder brief, Phase 2), proof export / proof verify (FAIR proof
# packs, Phase 2), buddy health (repo hygiene, Phase 2), think + loop think /
# loop explain / loop probe-answer / loop suggest / loop suggest-answer
# (critical thinking modes, Phase 2), loop confirm-problem (the lawyer move:
# applicability check, Phase 2), release verify / publish / push / tag
# (release gate, Phase 5), brain start / stage / record / confirm / me /
# list / use / export (Brain mode), deepplan start / stage / record / ask /
# answer / defer / learn / grill-done / confirm / compile / go / done / seeds / list / use
# (Deep Plan), reflect (routing reflection, 0.9.7), understand confirm /
# understand waive / explain record (mission first, 0.9.11), critique
# (writing critique, 0.9.12), nudge and checkback (taking the lead, 0.11.0), rules and forget
# (say a rule once, 0.14.0). 150 names.
PRE_SPLIT_COMMANDS = frozenset(
    {
        "ask",
        "auto",
        "best",
        "brief",
        "clean",
        "config-review",
        "context",
        "debug attempt",
        "debug authorize-fix",
        "debug begin",
        "debug evidence",
        "debug hypothesize",
        "debug verify",
        "delegate",
        "dispatch",
        "doctor",
        "drift",
        "exam",
        "env",
        "fetch",
        "fix",
        "floor close",
        "floor open",
        "gate block",
        "gate check",
        "gate checkpoint",
        "gate close",
        "gate contracts",
        "gate decide",
        "gate graph",
        "gate loop",
        "gate open",
        "gate pause",
        "gate plan approve",
        "gate plan hold",
        "gate plan reject",
        "gate plan status",
        "gate record",
        "gate record-completeness",
        "gate review",
        "gate score",
        "gate skill",
        "gate status",
        "header",
        "heal",
        "hook",
        "install",
        "install-mode",
        "install-refresh",
        "install-status",
        "knowledge-update",
        "ladder",
        "limits",
        "link",
        "brain confirm",
        "brain export",
        "brain list",
        "brain me",
        "brain record",
        "brain stage",
        "brain start",
        "brain use",
        "deepplan answer",
        "deepplan ask",
        "deepplan compile",
        "deepplan confirm",
        "deepplan defer",
        "deepplan done",
        "deepplan seeds",
        "deepplan go",
        "deepplan grill-done",
        "deepplan learn",
        "deepplan list",
        "deepplan record",
        "deepplan stage",
        "deepplan start",
        "deepplan use",
        "buddy check",
        "buddy health",
        "loop approve",
        "loop back",
        "loop close",
        "loop confirm-problem",
        "loop answer",
        "loop default",
        "loop explain",
        "loop next",
        "loop probe-answer",
        "loop run delegate",
        "loop run ralph",
        "loop run rpi",
        "loop status",
        "loop suggest",
        "loop suggest-answer",
        "loop think",
        "mission",
        "mode-status",
        "note",
        "onboard",
        "pit",
        "plan",
        "pointer",
        "project-bootstrap",
        "project-scaffold",
        "proof export",
        "proof verify",
        "push",
        "reflect",
        "checkback add",
        "checkback close",
        "checkback list",
        "critique",
        "nudge",
        "explain record",
        "understand confirm",
        "understand waive",
        "registry-json",
        "release publish",
        "release push",
        "release tag",
        "release verify",
        "remember",
        "rules",
        "forget",
        "resume",
        "review-doc",
        "rollback",
        "route",
        "scaffold",
        "session-log",
        "setup",
        "skills",
        "skills-status",
        "stance",
        "step",
        "start",
        "status",
        "think",
        "tidy",
        "update",
        "update-preflight",
        "validate",
        "watch",
        "watch-add",
        "watch-list",
        "watch-remove",
        "work",
        "work-close",
        "work-init",
        "workflow",
    }
)


def _registered(app: typer.Typer, prefix: str = "") -> set[str]:
    names: set[str] = set()
    for command in app.registered_commands:
        assert command.callback is not None
        name = command.name or command.callback.__name__.replace("_", "-")
        names.add(prefix + name)
    for group in app.registered_groups:
        assert group.name is not None
        names |= _registered(group.typer_instance, f"{prefix}{group.name} ")
    return names


def _command_modules() -> list[Path]:
    return sorted(
        path for path in CLI_PACKAGE.glob("*.py") if path.name not in {"__init__.py", "__main__.py"}
    )


def _imports_cli(module: Path) -> bool:
    tree = ast.parse(module.read_text(encoding="utf-8"), filename=str(module))
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(
                alias.name == "awino.cli" or alias.name.startswith("awino.cli.")
                for alias in node.names
            ):
                return True
        elif isinstance(node, ast.ImportFrom):
            if node.module is not None and (
                node.module == "awino.cli" or node.module.startswith("awino.cli.")
            ):
                return True
            if node.module == "awino" and any(alias.name == "cli" for alias in node.names):
                return True
    return False


class TestCommandModulesDeclareOwnership:
    def test_there_are_command_modules(self) -> None:
        assert _command_modules(), "cli/ has no command modules"

    def test_every_command_module_starts_with_an_owns_line(self) -> None:
        missing: list[str] = []
        for module in _command_modules():
            doc = ast.get_docstring(ast.parse(module.read_text(encoding="utf-8")))
            first = (doc or "").splitlines()[0] if doc else ""
            if not first.startswith("owns: "):
                missing.append(f"{module.name}: {first!r}")
        assert not missing, "modules without an 'owns:' first docstring line:\n" + "\n".join(
            missing
        )

    def test_every_owned_name_is_a_real_command(self) -> None:
        registered = _registered(cli.app)
        bogus: list[str] = []
        for module in _command_modules():
            doc = ast.get_docstring(ast.parse(module.read_text(encoding="utf-8"))) or ""
            owned = [n.strip() for n in doc.splitlines()[0].removeprefix("owns: ").split(",")]
            bogus.extend(
                f"{module.name} claims {name!r}" for name in owned if name not in registered
            )
        assert not bogus, "\n".join(bogus)


class TestLibraryNeverImportsTheCli:
    def test_no_module_outside_cli_imports_awino_cli(self) -> None:
        offenders = [
            module.relative_to(SRC).as_posix()
            for module in SRC.rglob("*.py")
            if CLI_PACKAGE not in module.parents
            and "__pycache__" not in module.parts
            and _imports_cli(module)
        ]
        assert not offenders, f"library modules importing awino.cli: {offenders}"


class TestCommandSurfaceIsUnchanged:
    def test_registered_commands_match_the_pre_split_dump(self) -> None:
        registered = _registered(cli.app)
        assert registered == PRE_SPLIT_COMMANDS, (
            f"missing={sorted(PRE_SPLIT_COMMANDS - registered)} "
            f"unexpected={sorted(registered - PRE_SPLIT_COMMANDS)}"
        )

    def test_command_count_is_exactly_the_registered_set(self) -> None:
        assert len(PRE_SPLIT_COMMANDS) == 150
        assert len(_registered(cli.app)) == 150

    def test_public_entry_points_survive(self) -> None:
        assert isinstance(cli.app, typer.Typer)
        assert callable(cli.deprecated_smith_entry)
        assert (CLI_PACKAGE / "__main__.py").is_file()
