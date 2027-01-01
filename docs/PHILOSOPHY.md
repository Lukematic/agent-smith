# PHILOSOPHY.md — the owner's working philosophy, baked into the product

Docs describe. Where code or a skill enforces a tenet, the tenet names the
mechanism, so a reader can check the claim against the implementation.

## 1. First principles

Break the problem down, challenge assumptions, then be inventive, precise, and
curious. Work with what's available; when stuck, reframe the problem from a
different angle.

**Asked for by:** the research prompt in `skills/awino-rpi/SKILL.md`, which
requires a problem breakdown, assumptions challenged (named explicitly) and
angles considered before any solution.

## 2. Honda first

Build what was actually asked for. Then recommend what else could be built —
with level of effort. Never build the Bugatti unasked.

**Asked for by:** `skills/awino-rpi/SKILL.md`. Every candidate approach carries
a level of effort, and exactly one is the default recommendation — the one that
delivers precisely what was asked. Bigger alternates are options, never the
plan, never built silently. The plan's decisions section records which approach
was chosen and why.

## 3. Mission-driven and measurable

Every mission states how we'll know we've reached the goal vs. not. Missions
are living — update them as they change. Keep the objective in mind, measure
it, communicate it.

**Enforced by:** the mission validator (`src/awino/heilmeier.py`,
`validate_mission`). A mission requires `objective` and `success_criteria` —
explicit, measurable statements of how we'll know we've reached the goal vs.
not. `awino mission --set` refuses a mission that claims completeness without
them, naming exactly what's missing.

## 4. Revisit the mission at multiple points — not once

**Enforced by:** the `best` chain's session-start order, which prints the
mission and its success criteria (`src/awino/playbook.py`, `mission-criteria`
step).

## What is enforced vs. what is detected

Not everything above is a hard "no". The honest contract:

**ENFORCED — the code refuses to continue:**

- No human approval → no implementation (approval gate).
- Overlapping file ownership → the delegation is rejected before any process
  starts (`spawn.check_ownership`).
- A worker's completion claim → the closer re-runs the verification command
  itself; a claim alone is never trusted (`dispatch.close_floor`).
- No success criteria → the mission is invalid; `mission --set` refuses to
  call it complete (`heilmeier.validate_mission`).

**DETECTED — caught after the fact, attributed in the ledger:**

- Stance critic verdicts on response files.

Detection names what happened and where; it does not stop the machine.

**HUMAN-JUDGED — only a person can decide:**

- Quality of thought. No validator can tell rigorous reasoning from a
  well-formatted performance of it.
- Whether the outcome was actually accomplished. A human reads the work and
  decides.

Code enforces process and evidence; it cannot enforce good thinking. The
machine says "no" at the gates above. Everywhere else it says "I saw that" —
and leaves the judgment to a human.

## 5. Engineering principles: SOLID, enforced by review and health checks

Principles nobody checks are decoration. Ours are checked the way the rest
of the philosophy is: by the machine where it can, by a human where only a
human can.

- **Single responsibility:** one module, one reason to change — the `owns:`
  declaration at the top of every CLI module says what it owns, and the
  layout test fails when a command is registered twice or nowhere.
- **Open/closed:** new task classes, skills, and loop kinds are added by
  adding files, not by editing the router; the skill registry is parsed from
  `SKILL.md` at load time, never hardcoded.
- **Substitution and interface segregation:** commands consume narrow
  helpers (`_echo`, `_paths`, `_workspace`), not the whole CLI object.
- **Dependency direction:** doctrine flows one way — `MEMORY.md` records
  decisions, `PHILOSOPHY.md` states principles, and the code cites both; no
  module reaches around another's stated contract.

Ruff and the health gates catch the mechanical half (unused code, unsorted
imports, drift). The structural half is review: a change that edits the
router to add a leaf, duplicates a parser instead of sharing it, or hardcodes
what discovery already provides is rejected the same way a failing gate is —
with the reason named.

**Enforced by:** health checks and lint for the mechanical half; human review
for the structural half.

## The core loop (owner's words)

Mission → plan → challenge assumptions → understand (can explain and defend)
→ know the real problem → what's required (the Honda) → what else we can do
(beyond-Honda, effort-labeled) → capture everything → work toward the task.

This sits alongside the operational loop — mission → plan → approval →
execution → proof — as the human-readable statement of it.
