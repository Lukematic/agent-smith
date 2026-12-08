# 0.9.7 (part 2) — keep the agent and the human on mission

Status: decisions given by the human on 2026-12-08:
"1. keep it and the user on task: what's the goal, plan, and what are we doing
toward it, each task prioritized in service of the mission; 2. follow and address
this and keep track as completed; 3. focus on tasks/missions, quiz often and on
triggers; 4. help the user solve the problem, then make changes and push 0.9.7."

## Problem (evidence)

| Evidence | Source |
| --- | --- |
| 64 real requests over 7 sessions logged only `user_turn`: 0 corrections, 0 agent questions, 0 decisions | `harness-awino/.awino/session/*.jsonl`, replayed with `awino reflect` |
| Session start tells the model not to ask setup questions first; "before planned work" is left to judgment, so the mission is never set | `src/awino/cli/maintain.py` session-start branch |
| The mission objective, current run and next Seed are printed only by `awino best`/`start`, which the model may never run | `src/awino/playbook.py` `_step_mission_brief`, `_step_next_seed` |
| Stances switch only on the human's own words; the "Grill me" questions print at gate close, after the work | `src/awino/stance.py`, `src/awino/playbook.py` |

Book: with no sensors, humans become the sensors (chapters/6-harnesses/5-harness-engineering.md);
the plan is the approval checkpoint (chapters/7-patterns/6-human-in-the-loop.md).

## Done when

- C1: every prompt carries a FOCUS block: mission (confirmed or not), the open run's objective, the in-progress and next tasks by priority, and the tracker state.
- C2: a turn that needs a question (trigger) cannot end without one: the Stop hook blocks it once.
- C3: corrections the human types and questions the agent asks are recorded without the model's help.
- C4: full suite, lint, scope and weakening gates pass; 0.9.7 is committed, pushed, merged to `main` and tagged.

## Steps

| # | Pri | Change | Verify |
| --- | --- | --- | --- |
| 1 | P0 | `src/awino/focus.py` (new): `gather()` mission + run + Seeds; `block()` the FOCUS lines; prompt and session-start hooks print it | `uv run --frozen pytest tests/test_focus.py -q` |
| 2 | P0 | Quiz triggers in `focus.py`, highest first, one per turn: correction -> mission unset on a planning turn (asks the next onboarding question) -> no tracker on a planning turn (asks once per session) -> planning turn (teach-back question) -> cadence (every 5 turns without a question) | same |
| 3 | P0 | `stop_guard`: after the skill check, block once when a quiz was due and the reply asked nothing (text ending in a question, AskUserQuestion, or a wrap-up question all count) | `uv run --frozen pytest tests/test_stop_guard.py tests/test_focus.py -q` |
| 4 | P0 | Sensors: prompt hook logs a `correction` when the human corrects; Stop hook logs the `agent_question` and resets the quiz cadence | e2e hook simulation in `tests/test_focus.py` |
| 5 | P0 | Docs, manifest, full gates, commit, push, merge to `main`, tag `v0.9.7` | `uv run --frozen pytest -q -p no:cacheprovider` under `awino gate record tested` |

Will not change: routing scores, Seeds creation (never initialised unasked), Deep Plan engine.

## Stress test

| Attack | Risk | Mitigation |
| --- | --- | --- |
| Quiz fatigue | every turn ends in a question; the human tunes out | one trigger per turn; teach-back only on planning modes; cadence 5; mission and tracker asks once per session |
| Seeds call in every prompt hook is slow | laggy prompts | only when `.seeds` exists; time-boxed by the existing Seeds wrapper; any error -> FOCUS says tracker unavailable |
| False "correction" detection | noise in the log | anchored at the start of the message only ("no,", "that's not", "I meant", ...); it only adds a log line and a confirm question |
| Stop hook double-blocks (skill + quiz) | loop or nagging | still at most one block per turn: `stop_hook_active` allows the second stop |
| Mission question nags forever | annoyance | once per session, and only on planning turns; the answer is recorded with the printed `awino onboard --set` command |
| Header noise | long context injections | FOCUS is at most 6 short lines |
| Release breaks installed users | broken plugin | full suite on Windows; manifest verified; rollback = `claude plugin update` to the previous tag; nothing auto-applies |
