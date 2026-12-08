# 0.9.7 — modes that actually fire

Status: approved by the human on 2026-11-20 ("make a plan, stress test it, then make the updates").

## Problem (evidence, not opinion)

`agents/awino.md` says every request is routed to a mode/skill. In practice the
modes rarely fire. Measured on 0.9.6 (installed plugin == GitHub `main` 096d7fe):

| Evidence | Source |
| --- | --- |
| 7 of 22 realistic requests came back `ambiguous`; 0 routed to a wrong skill | probe of `dispatch.decide` |
| 4 of 5 real prompts in the triggering session produced `mode: direct` | UserPromptSubmit hook output |
| An ambiguous tie with no intent phrase is rewritten to `mode: direct` and the question is dropped | `header.py` `facts()` |
| A high-confidence match only *suggests* "load skill X"; nothing checks it was loaded | `cli/maintain.py` `_run_hook("prompt")` |
| Global non-awino skills (`agent-rag`, `rag-patterns`, `tdd-workflow`) enter the tie set | `SkillCatalog` global root |
| Daily update check returns "not a Git checkout" for Claude plugin installs, so it never runs | `updater.check_remote` |
| No command measures routing quality over real usage, so nothing can learn from misses | absence |

Failure modes (book: chapters/11-agent-readiness/2-failure-modes.md): the
surface is **tools/harness**, not the prompt. Patching `awino.md` wording again
would be `PROMPT_PATCH_REFLEX`.

## Steps (smallest verifiable sequence)

| # | Pri | Change | Check that proves it |
| --- | --- | --- | --- |
| 1 | P0 | Intent phrases for how people actually ask: "make a plan", "plan and execute", "stress test the plan"; "compare/which framework should we use/look into"; "upgrade the plugin/newest version/check for updates"; "modes/skills not firing" | new `tests/test_routing_realistic.py` cases pass; `test_routing_heldout.py` floor still holds (no overfit) |
| 2 | P0 | Ambiguity never silently becomes `direct` for an actionable request. A tie keeps canonical `awino-*` candidates first (max 3) and the header says "pick the best fit, name it, load it". Only a short pure question ("what can you do?") may still go direct. | `tests/test_header.py` new cases; replay of this session's prompts shows 0 silent-direct on actionable requests |
| 3 | P1 | `Stop` hook: when the prompt hook routed a skill with high confidence and the turn's transcript shows no `Skill` tool call for it, block the stop **once** with a reason. Honors `stop_hook_active` so it can never loop; fails open on any read error. | `tests/test_stop_guard.py`: blocks once, allows second time, allows when skill loaded, allows on unreadable transcript |
| 4 | P1 | Update check for plugin installs: compare local `.claude-plugin/plugin.json` version with the repository's `main` manifest over HTTPS (time-boxed, cached daily via existing `auto_check`). | `tests/test_updater_plugin.py` with a fake fetcher: newer -> UPDATE AVAILABLE, same -> none, offline -> skipped |
| 5 | P1 | `awino reflect`: replay every logged user turn through the router, report direct/ask/high rates, list misses as candidate phrase additions, include gate outcome counts; write `.awino/reflections/<date>.md`. Read-only except the report. | `tests/test_reflect.py` on a fixture session log |
| 6 | P2 | Version 0.9.7 in all six manifests; CHANGELOG entry. | `just check` green |

Deferred (not this release, named so it is not forgotten): wiring onboarding ->
deepplan -> Seeds -> `awino auto` into one command. Autonomy cannot run in a
project with no confirmed mission and no Seeds; that is a product decision
about how much to ask before acting, not a bug fix.

## Stress test (red team)

| Attack | Risk | Mitigation in this plan |
| --- | --- | --- |
| New phrases overfit to today's prompts | held-out accuracy drops, misroutes appear | held-out test is the guard; realistic cases are added to a *separate* file; misroute (high-confidence wrong skill) count must stay 0 |
| "deepplan" phrase "make a plan" steals from rpi/ralph | refactor requests start routing to planning | regex requires "plan" as the object ("make a plan", "plan and execute"), not any "plan" token; rpi/ralph tables re-run |
| Removing the direct fallback makes every chatty message "ask" | annoyance, CEREMONY_OVERKILL | short questions (<= 8 words, ends in "?" or starts with what/how/why/can) keep `direct`; only actionable requests escalate |
| Stop hook infinite loop | session hangs | block only when `stop_hook_active` is false -> at most one block per turn |
| Stop hook blocks legit direct answers | friction | only fires for **high-confidence** routes; one block, and the reason allows "say in one line why it does not apply" |
| Transcript format changes upstream | false blocks | parse defensively; any exception -> allow (fail open), never fail closed |
| Kilo/Roo have no Stop hook | enforcement absent there | documented; header guidance still applies; no regression |
| Network in startup | slow or failing session start | existing `auto_check` already gates to once a day and only when opted in; fetch time-boxed (existing `FETCH_TIMEOUT_SECONDS`) |
| Remote manifest spoofed | wrong "update available" | announce-only for plugin installs; installation still goes through `claude plugin update`, never auto-applied |
| `reflect` reads user text | privacy | stays local in `.awino/`, already gitignored |
| Plugin cache will not see changes until release | user thinks fix "didn't work" | stated explicitly: changes land on a branch; a release + `awino update` is needed to reach the installed plugin |

## Verification

```
uv run pytest -q
uv run ruff check src tests
just check
uv run awino reflect --prompts specs/modes-fire-prompts.txt   # simulation replay
```
