# 0.9.9 - quiet harness, measured

## Problem (measured, 2026-12-15)

A labelled eval of 44 real requests (sampled deterministically from 275 real
human prompts across all local Claude Code transcripts; labels drafted by the
agent, confirmed by the human) scored the 0.9.8 router at **10/44 (23%)
correct**, with **34/44 routes forcing a wrong skill** that the Stop hook then
enforced. Most real work (analysis, pipelines, reports, slides) needs no skill.
Separately, 9 of 12 routing ties in `awino reflect` were background task
notifications, not human requests. The eval lives in the operator's
`.awino/eval/` (gitignored: it contains work text) and is never committed.

## Changes (each removes a wrong signal; none adds a rule)

1. **Notifications are not requests.** A prompt that is a `<task-notification>`
   is not routed, not logged as a user turn, triggers no question, and clears
   any routed skill so the Stop hook enforces nothing for it.
2. **Quoted harness text does not route.** Status header lines, `awino-*`
   skill names, `<pasted_content>` and `<ide_*>` blocks are stripped before
   routing.
3. **Route only on intent.** A skill is routed only when an intent phrase (or
   the concrete-failure override) backs it. Word overlap with skill
   descriptions alone yields `direct`. The duplicate `MATCHED` / `ROUTING`
   lines in the prompt hook are removed; the header guidance is the one signal.
4. **Advisory skill check.** The Stop hook no longer blocks a turn for not
   loading the routed skill; it logs `skill_skipped` for `awino reflect`.
   The due-question check is unchanged. `stop_guard.decide(strict=True)`
   keeps the old behaviour for tests and opt-in use.
5. **Knowledge counter.** `awino fetch` and the header share one accounting
   key (the active run, else the active session), and the header reads the
   count correctly, so `knowledge: n/3` is real.
6. **Eval command.** `awino reflect --labels <file>` scores routing against a
   labelled JSONL file per split (tune / holdout).

## Acceptance

- Holdout split accuracy improves over 0.9.8 and wrong forced routes fall;
  numbers reported before release.
- Regression tests for each change, built from real entry shapes.
- Full suite, lint, tests_not_weakened, scope respected via the gate ledger.
- Release only with the human's OK.
