# A.W.I.N.O. User Guide

## Purpose and audience

This guide is for people who want to pair with an AI agent without becoming experts
in agent frameworks. It explains what A.W.I.N.O. shows, when it waits for approval,
how it proves work, and how to recover safely.

For the detailed explanation of every status field, the knowledge budget, mode
versus loop selection, task-class gates, and copy-ready interaction prompts, read
the [operating guide](operating-guide.md).

## What A.W.I.N.O. is

A.W.I.N.O. stands for **Agentic Workflow Intelligence & Navigation Orchestrator**.
It is the default, primary human-facing controller. It does not merely ask an agent
to be careful. It stores the objective and scope of a run, executes verification
commands, records exit codes, and computes whether the work may be called complete.

The primary controller can consult, discover requirements, research, plan, implement,
or delegate by loading a focused skill or using an isolated subagent. You do not need
to change modes for these capabilities.

### Optional specialist modes

Kilo and Roo can expose manual least-privilege modes. They are useful when you want
the editor itself to enforce a narrower boundary:

| Mode | Permission boundary |
| --- | --- |
| A.W.I.N.O. | Read, edit, command, and MCP access |
| A.W.I.N.O. Consult | Read and MCP only |
| A.W.I.N.O. Plan | Read, MCP, and Markdown-only edits; no commands |
| A.W.I.N.O. Discover | Read and MCP only |
| A.W.I.N.O. Research | Read and MCP only |
| A.W.I.N.O. Brain | Read, MCP, `awino brain` commands, and Markdown-only edits |
| A.W.I.N.O. Deep Plan | Read, MCP, `awino deepplan` commands, and Markdown-only edits |

A.W.I.N.O. cannot silently change the mode selected in your editor. The primary
controller can recommend a specialist mode, but it can continue by routing to the
matching skill unless you choose to switch.

### Brain mode

Brain mode is a thinking partner for a messy problem: a sponsor's ask in a
domain you don't know yet, or a new project space. Give it everything you have
and it walks seven stages, each a Markdown file with a structural check:

| Stage | What you get |
| --- | --- |
| problem | The problem in one plain sentence, facts vs assumptions, in and out of scope. **Pauses for your yes.** |
| you | What you bring, what's new to you, your blindspots, where your interests fit |
| options | What others have done, glaring holes, two or three options, a recommendation. **Pauses for your pick.** |
| plan | A chain of three to six steps ("if we do A, we can do B"), each with a check someone else can verify |
| report | `report.md`: two to four pages for a non-technical reader, with analogies and a clear ask |
| notes | `speaker-notes.md`: your 30-second version, slides with what to say, where they'll get lost |
| grow | What you learned and one blindspot to work on, added to your profile |

Call it with the 🧠 A.W.I.N.O. Brain mode in Kilo, the `/awino-brain` skill in
Claude Code, or directly:

```bash
awino brain start "Acme intake triage" --brief notes.md
awino brain              # where the session stands and the next stage's prompt
awino brain record problem
awino brain confirm problem --note "yes, but add the vendor question"
awino brain export ~/Documents/acme
```

The first time, Brain interviews you for a short profile (background,
strengths, interests, what you want to get better at). It lives only at
`~/.awino/brain/me.md` on your machine. Sessions live in `.awino/brain/`, which
ignores itself in git.

### Deep Plan mode

Deep Plan is for thinking a change through before anything is built, and it is a
challenge for both of you: what is the problem, how will we know it is done, what
are its parts, how do we get there, and what is needed. Then it executes a plan
the harness holds the work to, with the steps tracked in Seeds. Brain is for a
problem space and a report for other people; Deep Plan is for work you are about
to do in this codebase.

| Stage | What happens |
| --- | --- |
| frame | **Define the problem**: what is wrong today, with `Evidence:` (a problem, not a fix in disguise); the goal; `Done when` criteria `C1:`, `C2:`...; the problem broken into parts; what's needed (people, access, decisions, data); constraints; out of scope |
| grill | One question at a time, each with the agent's recommended answer and why it matters, and at least one **challenge** (a vague answer, a solution posing as the problem, scope creep, the riskiest assumption). It reads the code instead of asking when it can (`learn` needs a real `file:line`). At least three of your answers, or a stated reason why fewer is enough |
| directions | At least five variations through named lenses, two or three real directions, a recommendation. **Pauses for your pick.** |
| recon | At least three real `file:line` references, what to reuse, the test command that runs today, the risks |
| slices | **Steps by priority**: two to twelve thin steps, P0 (done needs it), P1 (next), P2 (later), listed P0 first, each with its files (five at most), the earlier steps it depends on, a `Verify:` command that runs here, and the criteria it covers. Every criterion needs a P0 step |
| redteam | Three ways it fails (warning sign and mitigation each), the strongest objections with answers, and the rollback |
| plan | `plan.md` in the format the harness checks, problem and priorities first. **Pauses for your approval.** |
| seeds | `awino deepplan seeds`: an epic, one seed per step with its priority and dependencies, linked as a Seeds plan, so `sd ready` shows what can start; each verified step closes its seed, and the epic closes when every step is verified (`--init` creates a tracker if you want one) |

```bash
awino deepplan start "per-user notes" --brief notes.md
awino deepplan                 # where it stands, the next stage, or the open question
awino deepplan ask "Should notes be private by default?" \
  --recommend "Yes, private; sharing is a later slice" --why "decides the data model"
awino deepplan answer "private, and admins can't read them either"
awino deepplan ask "You said 'fast'. Under what number, for whom?" --challenge \
  --recommend "under 200 ms for the list page" --why "decides whether we need a cache"
awino deepplan answer "200 ms is fine"
awino deepplan grill-done
awino deepplan record directions
awino deepplan confirm directions --note "go with B, skip the export"
awino deepplan compile
awino deepplan seeds           # the steps in Seeds, with priorities and dependencies
awino deepplan go --by "Luke" --note "approved, start with slice 1"
awino deepplan done 1          # after building phase 1: runs its check, ticks it and closes its seed
```

`go` opens a gated run bound to the exact bytes of `plan.md` and to the files the
slices name. `done <n>` runs a phase's own success command as gate evidence,
ticks it off in `progress.md` and closes its seed only when it passes; a phase
waits for what it depends on, and P0 phases come before P1 and P2. Done is every
P0 phase verified: `awino gate close` refuses before that and lists open P1/P2
phases as follow-ups. Anything outside the scope goes to a follow-up list in
`progress.md`, never into the run.

When reality breaks the plan mid-run, the agent stops and asks instead of
loosening a check. Re-recording a stage withdraws the approval; after you approve
the changed plan, `go` pauses the old run, and steps that were already verified
and did not change are checked again on the new run before they count.

Sessions live in `thoughts/plans/` so the reasoning can be committed with the work.

## Install and verify

### Native Claude Code plugin

Run the installation action yourself in Claude Code:

```text
/plugin marketplace add Lukematic/agent-smith
/plugin install awino@awino
/reload-plugins
```

Or use the native terminal commands:

```bash
claude plugin marketplace add Lukematic/agent-smith
claude plugin install awino@awino
```

This installs and enables the `awino` agent and exactly 14 canonical `awino-*`
skills. A URL pasted into chat is not installation authorization: Claude Code's
plugin trust boundary requires the user to perform one explicit install action.
The agent must not replace that action with a global Bash mutation.

Plugin installation does not create `.seeds`, `.awino`, or any project-local state.
In a new project, A.W.I.N.O. asks for approval before using `awino work-init`.

The agent and skills need no Python dependency. The deterministic ledger CLI needs
`uv`. The cross-platform launcher runs `uv run --frozen --no-dev`, which creates or
refreshes a version-specific locked `.venv` automatically after plugin installs and
updates. If `uv` is absent or preparation fails, it prints `DEGRADED`; agent and
skill guidance remains available, but command-backed ledger claims do not.

The launcher isolates that backend environment from the current project's activated
environment; it does not deactivate or alter the parent shell. Target commands still
run from the target root. For a target with committed `pyproject.toml` and `uv.lock`,
`uv run` selects the target's `.venv` from that working directory, so `--active` and
manual activation are unnecessary. `awino env` reports the detected manager and
optional activation commands. `awino setup --dry-run` reports required setup without
creating anything; only an explicit real `awino setup` may create `.venv`.

`Python` is the interpreter, `venv` is an isolated directory for one project's
packages, `pip` installs packages into an interpreter environment, and `uv` manages
locked dependencies and runs commands in the environment selected by the project
directory. A.W.I.N.O. does not create a target environment during onboarding.

Update or uninstall through the same trusted plugin interface:

```text
/plugin
```

Or run `claude plugin update awino@awino` and
`claude plugin uninstall awino@awino`. Run `/reload-plugins` after an update.

Claude Code 2.1.186 or later is required for the plugin `settings.json` default
agent used by this release. Older clients may still discover components but must
select the `awino` agent manually.

### Prerequisite

The standalone CLI path requires Git. Its installer can provision `uv` and the isolated Python
environment. Optional tools do not block installation.

### From a clone

```bash
git clone https://github.com/Lukematic/agent-smith.git awino
cd awino
./install.sh
```

On Windows, run `./install.ps1` in PowerShell. To skip optional tooling, use
`./install.sh --no-tools` or `./install.ps1 -NoTools`.

The installer also writes `~/.local/bin/awino.ps1` (POSIX: `~/.local/bin/awino`
or your existing shell `PATH` entry from `bin/awino`), a small wrapper that
forwards to this clone's own launcher. After this, run `awino start`, `awino
best`, and `awino update` from **any** project directory - the wrapper always
uses this clone's locked `.venv` and treats your current directory as the
target project. It never creates a Python environment in that project.

Verify the persona, skills, modes, and project health:

```bash
awino install-status
awino mode-status
awino doctor
```

Install or refresh selectable modes when needed:

```bash
awino install-mode
awino install-mode --editor kilo
```

Reload the editor window after installing modes.

## Safe updates and rollback

`awino start` reports cached freshness against the upstream branch
(`ahead=N behind=M`) using only local Git metadata; it never pulls on its own,
so starting a session cannot change the code underneath an active run.

### Staying current automatically

`awino update` is the one command. It updates everything this machine has:
the Claude Code plugin (if installed), the clone that Kilo, Roo and the terminal
run from, the skill copies in every harness, this project's Kilo agent, and
A.W.I.N.O.'s own Kilo/Roo modes. After pulling, it hands the rest of the update to
the code it just pulled, so a release that changes how updating works takes
effect in that same run.

The first `awino update` also turns on **automatic updates**: each new session
checks GitHub at most once a day and, when a new version is waiting, installs it
(the same as running `awino update`) and says `AUTO_UPDATED`. It never updates
while a run is open in the project, and local changes in the clone are set aside
and put back. Choose how much you want:

```bash
awino update --auto on       # check daily and install (the default after the first update)
awino update --auto notify   # check daily and only say UPDATE AVAILABLE
awino update --auto off      # never contact GitHub on startup
awino update --check         # look right now, change nothing
```

A Claude Code plugin install is a plain copy, not a Git clone. Since 0.9.7 the
daily check compares its version with the published `.claude-plugin/plugin.json`
on the repository's `main` branch and prints `UPDATE AVAILABLE  plugin 0.9.6 ->
0.9.7`. Before 0.9.7 the check silently skipped plugin installs. For a plugin
it only announces; installing still goes through `awino update`.

Each new chat also refreshes its project's `.kilo/agent/awino.md` when it is out
of date and still exactly as A.W.I.N.O. wrote it, so every project catches up as
you use it. A.W.I.N.O.'s own modes are rewritten to the new version (the modes
file is backed up first); your own modes are never touched.

**Claude Code plugin:** Claude Code can also update the plugin on its own: run
`/plugin`, open **Marketplaces**, select **awino**, and choose **Enable
auto-update**. Claude Code loads the new version in your next session (or after
`/reload-plugins`).

If your clone has local changes, `awino update` refuses and names the files.
They are safe. `awino update --keep-local` backs up, sets them aside, updates,
and puts them back; if one conflicts with the new version, the clone stays on
the new version and your change stays in `git stash list`, never lost. When both
the Claude Code plugin and a clone are installed, `awino update` updates both.


To update A.W.I.N.O. itself, say "update A.W.I.N.O." or run:

```bash
awino update
```

It detects whether you are using the Claude Code plugin or a standalone
clone, and runs the correct procedure for either automatically - the Claude
plugin's own update commands, or a backup-first fast-forward git pull. It
always prints the resulting version at the end, so you never need a separate
version check.

For a standalone clone specifically, the preflight command is available on
its own instead of pulling directly:

```bash
awino update-preflight
```

It first prints a `BACKUP` path. It then refuses to pull if the source clone is
dirty, has local commits ahead of upstream, lacks an upstream branch, cannot be
compared with upstream, or cannot fast-forward. It never performs a merge update.
The backup includes recognized project run, plan, mission, memory, specification,
and Seeds state plus detected harness files.

Create a backup without fetching or pulling:

```bash
awino update-preflight --no-pull
```

After an update, verify health and refresh the knowledge cache:

```bash
awino doctor
awino knowledge-update
```

Restore project-owned state from the exact printed path:

```bash
awino rollback <BACKUP>
```

Project state is the safe default. Restore detected editor persona and mode files
only when that is intentional:

```bash
awino rollback <BACKUP> --include-harness
```

Rollback restores files contained in the snapshot; it is not a Git source-code
rollback.

## Your first session

In a new project, first approve tracker initialization if wanted:

```bash
awino work-init
awino onboard
```

The primary controller should display this orientation before substantive work:

```text
Project: <path or unknown>
Mission confidence: <confirmed, derived, or unknown>
Toolchain: <detected tools or unknown>
Tracker: <tracker and state or none>
Active run: <id or none>
Pending human decision: <decision or none>
Next recommended action: <one action>
Route skill: <canonical awino-* skill or direct>
```

`awino onboard` combines project context, mission, toolchain, tracker state, and
skill selection. If intent is incomplete, it asks one frontier question and gives
the exact `awino onboard --set key=value` form to answer it. Partial answers persist.
When every required field is present, confirm them:

```bash
awino onboard --confirm
```

A derived mission is evidence-based but not human-confirmed. Expect A.W.I.N.O. to
seek confirmation before treating it as authoritative.

## The pair workflow

Start every session with one command:

```bash
awino start
```

`start` composes `context`, `mission`, `doctor --fast`, `resume`, and skill
routing into a single report: project, mission confidence, toolchain, tracker,
active run, pending human decision, next recommended action, and route skill.
It is read-only unless `--fix` is passed, and even then only mechanical
repairs run. Use `context`, `mission`, `doctor`, and `resume` individually
when you need one of those reads in isolation.

Use this sequence for non-trivial work:

1. **Orient.** Run `awino start`; use `awino context`, `awino mission`, or
   `awino doctor` when you need to inspect one of those reads in isolation.
2. **Select work.** Run `awino work` if the project uses Seeds, or state the task
   directly if it does not.
3. **Assess the approach.** Run `awino plan "<request>"`. This is an analysis of
   leverage, constraints, verifier strength, autonomy, and fan-out readiness; it
   does not create the approval-bound plan file used by a gated run.
4. **Review a written plan.** For task classes that require planning, create the
   plan document before opening the run.
5. **Open the run.** Declare the objective, write scope, plan path, and optional
   Seeds issue.
6. **Approve the exact plan.** A human approval records the plan hash and scope.
7. **Work in phases.** Record skills honestly and checkpoint durable progress.
8. **Verify.** Execute each required gate command and run independent diff checks.
9. **Close.** Let the gate ledger decide whether the run and linked issue may close.

Example:

```bash
awino gate open code-change "add retry behavior" --scope src/client.py --scope tests/test_client.py --plan thoughts/plans/retry.md --issue seed-123
awino gate plan approve --by "project owner"
awino gate skill awino-rpi --state loaded --reason "multi-file planned change"
awino gate skill awino-rpi --state used --reason "executed approved phases"
awino gate record tested --cmd "uv run pytest"
awino gate record linted --cmd "uv run ruff check src tests"
awino gate check --diff-base HEAD
awino gate close
awino work-close
```

Use commands appropriate to your project; `uv run pytest` and Ruff are examples,
not universal requirements.

### One task per session (0.9.8)

In a project whose intent is confirmed, `workflow.one_task_per_session` (on by
default) keeps each chat session on one task. A long chat that drifts across
unrelated work carries stale context and bindings into the next task. The
boundary is per **task**, not per gated run:

- a second run with the same `--issue` (the same Seed) or the same `--plan`
  continues the task and opens normally;
- `--continue-session "<why>"` opens a run that continues the task under a new
  issue or plan, and records the reason on the run;
- anything else is refused with `NEW_SESSION_REQUIRED` **before** the run is
  created, so a refusal never leaves an orphan run as the current one.

`awino workflow --allow-multiple-tasks` turns the rule off for the project.

## Plans and hash-bound approval

`code-change`, `refactor`, and `authoring` contracts require the `planned` gate.
Such runs must open with `--plan`. Approve, hold, reject, or inspect the current
plan decision with:

```bash
awino gate plan approve --by "name" --reason "scope and checks accepted"
awino gate plan hold --by "name" --reason "add rollback steps"
awino gate plan reject --by "name" --reason "wrong approach"
awino gate plan status
```

Approval binds three things: the exact plan bytes by SHA-256, the plan path, and
the declared write scope. Editing the plan, changing its path, or changing scope
invalidates approval. A.W.I.N.O. then refuses later evidence until the plan is
reviewed again.

## Seeds glossary

Seeds is an optional Git-native issue tracker accessed through the `sd` command.
A.W.I.N.O. works without it and will not initialize it without permission.

| Term | Meaning |
| --- | --- |
| **seed** | One tracked issue: a task, bug, feature, or verification request. |
| **ready** | An open seed with no unresolved blockers; `awino work` lists these. |
| **blocked** | A seed whose unresolved dependencies prevent it from being ready. |
| **in-progress** | A linked seed after the run executes its first command-backed gate. |
| **close** | Finish a seed with an auditable reason derived from gate evidence. |
| **dependencies** | Relationships that must be resolved before a seed appears as ready. Seeds owns this graph; A.W.I.N.O. reads its ready result. |

Initialize Seeds only after reviewing the stated repository changes:

```bash
awino work-init
awino work-init --confirm
```

`awino work-close` refuses closure when gates are unmet or all evidence is merely
attested. `--force` exists, but records the shortfall in the close reason.

## Gates and evidence

The task class chooses the required gates. Inspect the contracts:

```bash
awino gate contracts
```

Record command-backed evidence whenever a command can test the claim:

```bash
awino gate record tested --cmd "<project test command>"
```

A.W.I.N.O. stores the real exit code, duration, attempt number, command, and output
excerpt. `--attest` is available for claims with no executable check, but the status
and close output identify attestations as weaker evidence.

```bash
awino gate record researched --attest "sources and findings recorded in report.md"
```

Use `awino gate check --diff-base <git-ref>` to detect test weakening and files
outside declared scope. If Git cannot produce the diff, the check fails rather than
treating an empty result as proof.

`awino gate close` refuses if evidence is missing or failing. Do not treat a draft,
agent claim, or successful-looking output as completion.

## Skills: recommended, loaded, and used

These states are deliberately different:

- **Recommended:** `awino skills --route "<request>"` selected a likely skill. If a
  run is active, the recommendation is recorded automatically.
- **Loaded:** the agent actually loaded the canonical skill instructions.
- **Used:** the agent followed that skill in the work.

List or route canonical skills:

```bash
awino skills
awino skills --route "design a multi-agent handoff"
```

Record only truthful state transitions:

```bash
awino gate skill awino-delegate --state loaded --reason "parallel disjoint work"
awino gate skill awino-delegate --state used --reason "assignments dispatched"
```

A recommendation is not proof that a skill was loaded or used.

## Proof packs and continuous hygiene

Two mechanisms keep claims honest after the work is done.

**Proof packs.** `awino proof export` bundles the mission, the hash-bound
approved plan, the ledger trail, the test evidence, the outcome verdicts, and
the stakeholder brief into one directory with a SHA-256 index of every file.
`awino proof verify <pack-dir>` re-checks the whole bundle from the pack alone —
no project access needed. It fails and names the file when a hash does not
match, when the trail is out of order, when a verdict names a loop the trail
never ran, or when the brief claims something the pack does not contain.

```bash
awino proof export --out ./proof-pack
awino proof verify ./proof-pack   # PROOF OK, or PROOF INVALID naming the file
```

**Continuous hygiene.** `awino buddy` reports state health; it now also reports
repo health on three lenses: dead code, docs coverage (every command and every
skill documented), and docs drift (the generated command reference still
matches live `--help`). Two tiers for dead code:

- **Fast (default):** static. Ruff F401 over the project — unused imports are
  the cheapest reliable dead-code signal. Seconds, no test run.
- **Deep (`awino buddy health --deep`):** runs the full suite under coverage and
  flags modules and functions the suite never executed. Minutes, and a
  candidate is not a conviction: entry points, plugin hooks, and human
  vocabulary can be intentionally unreferenced.

`awino buddy --fix` regenerates `docs/commands.md` from live `--help` when the
reference drifts — the content comes from the code, never invented; commands
with no help text are marked `[DRAFT]` for a human to describe. It never
deletes code and never invents prose: dead-code findings stay prompts for a
human. Honest limit: the drift check compares the generated reference against
live help, so it catches wording changes and missing rows, not behavioral
changes the help text does not describe.

## Checkpoint and resume

Persist a phase boundary before stopping or compacting a session:

```bash
awino gate checkpoint --phase implementation --summary "parser complete; tests pending" --next "run parser tests"
```

If a human decision blocks progress, declare the question and allowed choices:

```bash
awino gate checkpoint --phase design --summary "two storage choices remain" --next "implement selected choice" --pending "Choose storage" --option sqlite --option postgres
awino gate decide sqlite --by "project owner"
```

Only one unresolved checkpoint decision may exist. Resume from durable state with:

```bash
awino resume
```

It reports the active run, objective, linked issue, plan validity, latest checkpoint,
pending decision, and next action. A closed run may appear as stale rather than active.

## Expected communication

### The status header

Every reply opens with one line, for example:

```text
[A.W.I.N.O. | mode: research | loop: direct | run: none | knowledge: 0/3 | stance: research-intake]
[A.W.I.N.O. | mode: debug | loop: direct | run: none | knowledge: 0/3 | stance: advisor | skill: awino-debug]
```

The harness computes this line; the model only copies it. In Claude Code, the
`UserPromptSubmit` hook routes each message and hands the model the exact line,
and the session-start hook prints it once. Where no hook runs (Kilo, or a hook
that failed), the agent runs `awino header --prompt "<your message>"` and copies
that output.

- `mode` is what this message is: `research`, `debug`, `deep-plan`, `build`,
  `consult`, `author` and so on, `ask` when two workflows tie, or `direct` for
  a plain answer.
- `stance` is how the agent is engaging: `advisor` by default, `research-intake`
  when you ask it to research, `steel-man` when you ask for its opinion.
- `loop` and `run` name the active gated run, if any; `knowledge` counts the
  book chapters `awino fetch` opened for the current task (the active run, else
  the session), out of the three-file budget. Before 0.9.9 it always read 0.

To see what a message will route to, without a model, run
`awino header --prompt "research how other agents handle approvals"`.

If the header stays on the same mode for every message, the prompt hook is not
running. Check that the plugin is enabled (`/plugin`) and the hooks load
(`/hooks`), and update to the latest plugin: before 0.9.6 the hook only hinted
at the fields and the model filled them in itself.

Since 0.9.7 a mode is enforced, not just suggested:

- A long request that ties between workflows stays `mode: ask` with at most
  three canonical skills, and the agent must pick one, name it and load it.
  Before 0.9.7 such a tie silently became `direct`, which is why modes seemed
  never to fire. Short messages (eight words or fewer) still answer directly.
- A `Stop` hook checks that the routed skill (or one of the tied ones) was
  actually loaded with the Skill tool. If not, it sends the agent back once
  to load it or say in one line why it does not apply. It never blocks twice
  in one turn, and any error lets the turn end.
- `awino reflect` replays your logged requests through the router, reports how
  often a mode fired, lists long requests that got none and ties, and suggests
  fixes. It writes `.awino/reflections/<date>.md`. (0.9.9 changed both the
  Stop hook check above and this report; see the next section.)
- Every prompt carries a **FOCUS** block: the mission (and whether you
  confirmed it), the open run's objective, the task in progress and the next
  ones by priority (P0 first) from Seeds, and the tracker state. The agent is
  told to say how each reply moves the current task, to flag off-mission
  requests and offer to park them as tasks, and to close a task once it is
  verified (`awino work-close <id>`).
- **Questions on triggers.** At most one per turn, highest first: you corrected
  it (it restates and asks you to confirm); a planning turn with no confirmed
  mission (it asks the next onboarding question, once per session); a planning
  turn with no tracker (it offers Seeds, once per session); any planning turn
  (it says back the goal and asks what it missed); and every 5 turns without a
  question (it checks the current task is still the priority). The `Stop` hook
  sends a reply back once if the due question was not asked.
- Corrections you type and questions the agent asks are recorded in the
  session log by the hooks themselves, so `awino reflect` and resume see them.

Since 0.9.9 the harness is quiet unless intent backs a route, and measured:

- **Routing needs intent.** A skill is routed only when one of its intent
  phrases matches, or the request shows a concrete failure (a traceback, an
  error name). Word overlap with skill descriptions alone answers directly.
  On a labelled eval of real requests this took routing from 23% to 78%
  correct on held-out requests, and wrong skills pushed from 18 of 23 to 5.
- **Quoted text does not route.** Status headers, `awino-*` skill names,
  `<pasted_content>` and IDE blocks are ignored by the router, so quoting the
  agent back no longer sends you to the skill you quoted. To ask for a skill
  by name, use its slash command (`/awino:awino-debug`).
- **Background notifications are not your messages.** A task finishing is not
  routed, logged as a turn, or answered with a due question.
- **The routed-skill check is advisory.** The `Stop` hook no longer sends a
  reply back for not loading the routed skill; it records `skill_skipped` in
  the session log. The due-question check still applies.
- **Measure before changing routing.** Keep a labelled JSONL file of your own
  requests (`{"id", "split", "expected": ["direct" or skill, ...], "text"}`)
  under `.awino/eval/` (gitignored: it holds your work text) and run
  `awino reflect --labels .awino/eval/routing-labels.jsonl`. It reports
  accuracy and wrong skills pushed per split. Tune phrases against the `tune`
  split and judge on `holdout`.

These happen on their own in Claude Code (since 0.12.0) and Kilo (since 0.13.0), with
no command to remember:

- **Code changed but its tests never ran?** The turn goes back once with your
  project's own test command, so a broken test is fixed or reported, not missed.
- **"What's next" or "I'm back"** gets a look at the project and one recommendation,
  not a setup question. Open items in `TODO.md`, `BACKLOG.md`, `TASKS.md` or
  `PLAN.md` are in front of the agent on every message.
- For a long job, Claude Code's own `/goal` keeps it working until a condition is met.

**Kilo setup:** run `awino update` inside the project, or `awino install --harness kilo`
for every project, then reload Kilo and start a new chat. This adds a small plugin
(`.kilo/plugin/awino.js`) that runs the same hooks, and since 0.14.0 real copies of the
skills, because Kilo refuses to load skills that are links to another folder. It also converts agents saved in
Claude Code's format, which Kilo rejects with "tools: Expected object", and keeps a backup.
The plugin holds this computer's A.W.I.N.O. path, so do not commit it to a shared repository.

Roo, Cline and Codex have no hooks here; there it is an instruction the agent has to follow.

**It looks before it answers (0.14.2).** Ask "how should we...", or say which way you are
leaning, and the agent is given the names of the README, docs and data that bear on it. A long
answer given without opening anything is sent back once.

**It cleans up as it codes (0.15.0).** A coding request brings the one principle that fits it:
simplest version, replace instead of add, or same behaviour with less code. When the agent
finishes, the code it touched is checked once: TODOs, hidden errors, functions nested more than
two levels deep, and files that only grow. If something is wrong it goes back once to be fixed.
So a small change in a messy function also tidies that function. Say "only change that line" if
you want nothing else touched. The nesting check reads Python; the others read any language.

**Replies start with `budget: 0/3`?** Kilo is loading a persona from before 0.5. Run
`awino update` in the project, reload Kilo and start a new chat. The old copy is moved to
`.awino-backups`.

**Kilo says `Agent not found: ".awino-backups/..."`?** That chat was started with an old backup
copy as its agent, and the copy has been moved away. Pick `awino` in the agent list, or start a
new chat.

**Say a rule once (0.14.0).** "From now on...", "always...", "never..." or "I told you not
to..." is saved as a standing rule and shown to the agent on every message of every new chat.
Rules worded another way are the agent's job to save.

- `awino rules` lists them, `awino forget 2` drops one, `awino remember "..."` adds one.
  Say "in all my projects", or add `--everywhere`, for a rule that follows you.
- A plain ban on a file or folder is enforced: after "never touch settings.cfg" or "never
  edit legacy/", Claude Code and Kilo refuse the edit. A ban with a condition ("unless I say
  so"), and any other rule, is shown to the agent but it is up to the agent to follow it.
- The guard reads edit tools and common shell writes. A script the agent writes and runs can
  still change a file, so it prevents slips, not determined misuse.
- Cursor, Copilot and Roo run no hook, so where A.W.I.N.O. is installed for them the project's
  rules are also kept in a rules file they load. That is not yet tested in those tools.
- Project rules live in `.awino/project.yaml`; if you commit it, your team shares them.

Since 0.11.0 A.W.I.N.O. can take the lead instead of waiting to be asked:

- **Hints.** The prompt hook watches what you type over time and gives the model
  at most one hint per turn: a problem you keep hitting (three times in two
  weeks, or in one session even if you moved on in between), a choice going round
  in circles, reaching for something new before looking at what exists, a step
  that is hard to undo, a meeting coming up, or a past decision due for review. It answers your request
  first, then adds a sentence or two.
- **Limits.** Each kind shows once per session, at least five turns apart, and
  never while another question is open. A kind you ignore three times goes quiet for
  two weeks. Say "stop the hints" or run `awino nudge off`; `awino nudge on`
  brings them back.
- **Understand before building.** Fix, then extend, then integrate, then build new.
  Changes stay small, in scope and clean; an overhaul needs evidence.
- **Not only Claude Code.** Roo, Cline, Codex, Cursor and Copilot have no
  A.W.I.N.O. message hook, so their agent instructions run `awino header --prompt`
  on each message: it remembers the message and returns the same hint. That
  depends on the agent following its instructions and being allowed to run
  commands; in Claude Code the hook does it every time. Run `awino update` to
  refresh the installed copies.
- **`awino-decide`** works through a choice with first principles, inversion and
  second-order thinking, then gives one recommendation and the smallest test.
- **`awino-kaizen`** finds the one bottleneck, makes one small change and checks it.
- **`awino checkback`** saves a decision or change with what you expect and a day
  to look. The hook brings it up then, and `awino checkback list` shows how
  often your calls came out right.
- Hints read your messages in this project's `.awino/` folder, on your machine only.

Since 0.9.13 the default surface is about your work, not the machinery:

- **Quieter help.** 23 commands the mission audit (`docs/mission-audit.md`)
  found serve none of understand, plan, explain, notice or critique - book
  upkeep (`fetch`, `route`, `drift`, `knowledge-update`), repo watching,
  orchestration floors, advanced gate tools - no longer appear in `--help`.
  Nothing was deleted: each still runs, and `docs/commands.md` lists all of
  them.
- **Leaner persona.** The subagent-spawning detail moved to
  `docs/agent-engineering-reference.md`.
- **Fix:** the Stop hook no longer asks you to confirm a task brief you
  already confirmed earlier in the same turn.
- `awino tidy` archives stay on disk under `archive/` and out of git.

Since 0.9.12 A.W.I.N.O. critiques your writing and reasoning so you improve
each time:

- **`awino critique <file> --for manager|sponsor|peer|general`** (or `--text`,
  or piped in) counts what can be counted - long sentences, acronyms you never
  defined, hedges, passive voice - and quotes each one. It keeps the counts, so
  the next critique shows `SINCE LAST`: what got better or worse per 100 words.
- **The `awino-critique` skill** does the judging: it says your point back in
  one line, names at most three problems in your own words, rewrites for the
  reader, gives the principle behind each change, then asks you to rewrite one
  sentence yourself. "Critique my writing", "review my draft before I send
  it", "is my reasoning sound" route there.
- **`awino explain --for manager|sponsor|peer|general`** reorders a recorded
  explanation for that reader: what to lead with, what to cut, how long.
- **Teach-back:** `awino explain record` ends by asking you to give the
  30-second version in your own words, and critiques it.
- **Fix:** `awino update` no longer adds `.kilo/` files to a project that does
  not use Kilo.

Since 0.9.11 every real task starts with understanding and ends with an
explanation (mission first):

- **Brief before plan.** Code-change, refactor, research and authoring runs
  carry an `understood` gate. The agent asks one question per turn, each with
  a proposed answer for you to correct: the problem, why it matters to the
  sponsor or task lead, what solving it changes, the approach, why it is the
  smallest change, and how we will know. `awino understand` shows the next
  question; `awino understand confirm --by human --quote "<your words>"`
  records your confirmation. `awino gate plan approve` refuses until then.
- **The why stays in front.** Once the brief is confirmed, FOCUS shows the
  task's why and what it changes before every reply.
- **Explain before close.** The `explained` gate needs what we did, why, what
  we noticed that could come next, and a 30-second version:
  `awino explain`, then `awino explain record --by <who>`.
- **Neither can be faked.** `gate record --attest` refuses both gates.
- **Skip it when it is ceremony.** Questions and bug fixes do not carry it.
  Say "no mission": `awino gate open ... --no-mission "<why>"` or
  `awino understand waive --by human --reason "<why>"`. A confirmed project
  can turn it off with workflow policy `mission_first: false`.
- **Deep plans count.** `awino deepplan go` uses the deep plan's confirmed
  frame as the brief, so you are not asked twice.
- **Understanding requests route to Brain** ("help me understand my task",
  "explain this to my manager", "tell the story of these results").

Since 0.10.0 A.W.I.N.O. reads the situation first and always fires:

- **Say it any way you like.** Messy problem, idea or confusion: it says the problem
  back simply, breaks it down, and asks the one question that matters, with no plan or
  setup. Clear task: it does it. Quick question: it answers. It no longer tells you
  about skills it is not using.
- **Brainstorming is a conversation.** The report and speaker notes come only when you
  ask for something to take away.
- **Hooks need no download.** They used to wait on `uv` fetching packages and died
  silently on a locked-down network. Now they run on any Python 3.11 or newer, and a
  failure shows `AWINO DEGRADED` instead of nothing.
- **Check it is firing:** `awino doctor --fast` shows when each hook last ran.

Since 0.9.10 hooks are fast, measured on Windows against 0.9.9 (best of 5):

- **Hooks skip the CLI.** They run from source instead of importing every
  command. The
  prompt hook went from 1.11 s to 0.57 s, Stop from 1.22 s to 0.61 s, and
  session start from 1.11 s to 0.56 s. `awino hook <event>` runs the same
  code, and a test checks both print the same bytes.
- **Idle PreToolUse costs almost nothing.** In a project with no
  `.awino/project.yaml` and no open run the tool-call hook has nothing to check, so the
  launcher exits before Python starts: 1.19 s to 0.19 s per Bash, Edit or
  Write call. With a confirmed project it runs and takes about 0.48 s.
- **Docs coverage checks only A.W.I.N.O.'s own docs.** `awino buddy` used to
  list every A.W.I.N.O. command as undocumented in any project with a
  `docs/` folder. Outside the A.W.I.N.O. repo it now prints one skipped line.
- **Hook output is UTF-8.** Session start echoes your recent messages; an
  arrow or emoji in one used to crash it on Windows.

Session start prints `REFLECT DUE` once 20
  requests are logged and the last reflection is a week old, and it runs the
  daily update check itself, so neither depends on the agent remembering to.

Expect the controller to:

- lead with the status header above;
- show the first-session orientation fields;
- state the route or loop and why it fits;
- distinguish confirmed facts, sourced claims, and inference;
- name a blocker and its remedy instead of hiding it;
- expose pending decisions with bounded options;
- report commands and actual evidence, not confidence language; and
- refuse to say work is complete until `awino gate close` succeeds.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Wrong project or toolchain | Run `awino context`; start inside the intended project before opening a run. |
| Mission is unknown or derived | Run `awino onboard`, answer the next field with `--set`, then `--confirm`. |
| Persona or skills missing | Run `awino install-status`, then `awino install --force` if a refresh is intended. |
| Modes missing | Run `awino mode-status`, `awino install-mode`, then reload the editor. |
| Header shows the same mode every time | Update the plugin, then check `/plugin` and `/hooks`; compare with `awino header --prompt "<message>"`. |
| A request routes to the wrong skill, or to none when it needs one | Add it to your labelled eval, run `awino reflect --labels`, and change intent phrases only if the holdout score improves. |
| `UNDERSTAND_FIRST` on plan approve | Run `awino understand`, answer the brief with the agent, then `awino understand confirm --by human --quote "<your words>"`. Or skip it with `awino understand waive`. |
| Hooks feel slow | Time one: `Measure-Command { '{}' \| awino hook prompt }`. Over a second usually means the plugin has no `.venv` and is searching for a Python: run any `awino` command once to build it. |
| `AWINO DEGRADED` appears | That hook failed and its checks did not run. The reason is in the message and in `.awino/hook-errors.log`. |
| `awino buddy` lists many `DOCS_COVERAGE` lines | Update to 0.9.10; earlier versions checked your project's `docs/` for A.W.I.N.O.'s own commands. |
| Health refuses | Run `awino doctor` without `--fast`, follow each printed remedy, and rerun it. |
| Seeds unavailable | Continue without tracking, or install `sd` and run `awino work-init` with approval. |
| Plan suddenly invalid | Run `awino gate plan status`; review and approve the changed bytes/path/scope again. |
| Gate fails | Fix the cause and record it again. Stop and escalate after the third failure on that gate. |
| Session lost context | Run `awino resume`; if no checkpoint exists, inspect `awino gate status`. |
| `NEW_SESSION_REQUIRED` on `gate open` | The session already served a different task. If this run continues it, reopen with the same `--issue` or `--plan`, or add `--continue-session "<why>"` (recorded on the run). Otherwise start a new session, or turn the rule off with `awino workflow --allow-multiple-tasks`. |
| Update refused | Preserve the printed backup. Clean or reconcile the source clone; do not bypass fast-forward-only safety. |
| Need to undo restored project state | Use project version control; `awino rollback` only copies snapshot contents back. |

## Concise command reference

| Command | Purpose |
| --- | --- |
| `awino --help` | List every supported command. |
| `awino start` | Single startup command: project, mission, toolchain, tracker, active run, next action, route skill. |
| `awino onboard` | Run the mission-first project handshake. |
| `awino context` | Show resolved home, project, and toolchain. |
| `awino doctor` | Check health and refuse on blocking failures. |
| `awino install-status` | Show persona and skill installation status. |
| `awino mode-status` | Show selectable mode installation status. |
| `awino plan "<request>"` | Analyze approach, verifier strength, autonomy, and fan-out readiness. |
| `awino skills [--route "<request>"]` | List or recommend canonical skills, each with purpose and one-line when-to-use. |
| `awino work` | List ready Seeds work when available. |
| `awino gate open ...` | Open a run with class, objective, scope, plan, and optional issue. |
| `awino gate plan ...` | Approve, hold, reject, or inspect an exact plan. |
| `awino gate record ...` | Execute and record evidence, or add an attestation. |
| `awino gate check --diff-base <ref>` | Check test weakening and declared scope. |
| `awino gate checkpoint ...` | Persist phase, summary, next action, and optional decision. |
| `awino resume` | Display durable continuation state. |
| `awino gate status` | Show gate progress and blockers. |
| `awino gate close` | Compute whether the run can close. |
| `awino proof export [--out <dir>]` | Export a FAIR proof pack: mission, approved-plan hash, ledger trail, test evidence, verdicts, brief, SHA-256 index. |
| `awino proof verify <pack-dir>` | Re-verify a proof pack from the pack alone; names the file on failure. |
| `awino buddy health [--deep]` | Repo hygiene: dead code, docs coverage, docs drift. `--deep` runs the suite under coverage. |
| `awino work-close` | Close a linked seed using gate evidence. |
| `awino update-preflight` | Snapshot state and attempt a safe fast-forward update. |
| `awino rollback <BACKUP>` | Restore project state from a preflight snapshot. |

## References

- [Operating guide](operating-guide.md)
- [Agent and harness guide](agent-guide.md)
- [Detailed installation](install.md)
- [Gate enforcement](enforcement.md)
- [Canonical skill catalog](skills.md)
