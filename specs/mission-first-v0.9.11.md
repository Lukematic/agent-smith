# Mission-first pivot (plan DRAFT, not approved)

## Mission (you, approved 2026-12-17)

A.W.I.N.O. makes me better at my work, not just faster. For every task it
helps me:

1. Understand the problem: what it is, why it matters to the sponsor or task
   lead, and what solving it changes.
2. Choose the simplest approach that works, planned before we build.
3. Explain the result: what we did, why, and what we noticed that could come
   next, in words my audience understands.

It critiques my writing and reasoning so I improve each time.

## Problem (drafted)

A.W.I.N.O. enforces how work is done (gates, tests, scope), not why. A task
starts at the plan; the mission is asked once per project and then vanishes;
nothing reviews the work against its purpose. Measured: 0 of 10 understanding
requests reach the flow built for them (awino-brain); 3 go to consult.
What exists and is unused: awino-brain (problem, options, plan, report,
speaker notes), heilmeier.py (the catechism), `awino brief` (stakeholder
brief incl. "beyond the Honda": what else we noticed).

## The loop

UNDERSTAND -> PLAN -> DO (small) -> EXPLAIN -> NOTICE

Proof stays, proportional: one real check per task, because explaining on top
of unverified facts is the failure a career helper cannot afford.

## Plan

Each phase ships on its own and is judged before the next starts.

### P0 - understand what we have (no code)

1. **Audit** every command (140), skill (18), hook (5) and instruction section
   (~1000 lines in AWINO.md + agents/awino.md). Tag each: understand / plan /
   do / explain / notice / critique / safety / none.
   Output `docs/mission-audit.md`.
   Check: every item listed with a tag and one-line reason; you review it.
2. **Eval first.** Add understanding and critique requests (the 10 measured
   ones plus real ones from your logs) to `.awino/eval/routing-labels.jsonl`.
   Check: `awino reflect --labels` baseline recorded.

### P1 - 0.9.11: mission first, smallest version that changes every task

1. **Rule 0** at the top of AWINO.md and the persona: the mission and the
   loop. Cut instruction text the audit tags "none", so rule 0 is not one line
   among a thousand. Check: instruction line count drops; `awino validate`
   passes.
2. **Task brief before the plan.** `gate open` for code-change, refactor,
   research and authoring needs a brief: the problem, why it matters to the
   sponsor or task lead, what solving it changes, the approach, and why it is
   the smallest change that works. Asked one question per turn with a
   proposed answer to correct. Questions and direct 1-2 file edits are exempt.
   "no mission: <why>" waives it, logged. Check: tests for refuse, waive,
   exempt.
3. **WHY and IMPACT in FOCUS** every turn for the active task. Check: hook
   output test.
4. **Explain at close.** `gate close` needs an explanation: what we did, why,
   what we noticed that could come next, and a 30-second version. Built on
   `awino brief`. Check: tests; one real closed run reads well to you.
5. **Routing** for understanding requests. Check: holdout accuracy up, wrong
   skills pushed not up.

#### P1 design (from the code, 2026-12-17)

- Two new gates, `understood` and `explained`, added by `gate open` (CLI
  policy, like the session guard) to code-change, refactor, research and
  authoring runs. The core ledger contracts and `auto`/`stepper` (tagged
  "none") are unchanged. Bugfix keeps its debug lifecycle.
- Like `planned`, neither can be self-attested: `gate record --attest`
  refuses them.
- `awino understand`: shows the brief for the active run
  (`<run dir>/brief.md`) and the next missing section with its question,
  to ask one per turn with a proposed answer. Sections: Problem, Why it
  matters (to the sponsor or task lead), What solving it changes, Approach,
  Why this is the smallest change, How we will know.
- `awino understand confirm --by <who> --quote "<their words>"` validates the
  brief and satisfies `understood`. `gate plan approve` refuses until then
  (understand before plan). `deepplan go` satisfies it from the deep plan's
  human-confirmed frame stage instead of asking again.
- `gate open --no-mission "<why>"` skips both gates, recorded on the run;
  `awino understand waive --by --reason` waives the brief after opening.
- `awino explain` prints the explanation scaffold with the brief's problem
  and why; `awino explain record --by <who>` validates `<run dir>/
  explanation.md` (What we did, Why, What we noticed that could come next,
  30-second version), prints it, and satisfies `explained`. `gate close`
  needs it like any gate.
- Prompt hook: while `understood` is open, QUESTION DUE (understand) names
  the next section; once confirmed, FOCUS shows the task's why and what it
  changes every turn.
- Workflow policy `mission_first` (default on) lets a confirmed project turn
  it off.

### P2 - 0.9.12: critique and audiences

Writing and reasoning critique as a first-class mode (issues, rewrite, why it
is better); explanation variants for manager, technical peer and sponsor;
teach-back (you explain, it names the gap). Check: eval rows route; you rate
three real critiques useful.

### P3 - 0.9.13: quiet the machinery

Hide what the audit tags "none" from the default path (help, startup,
instructions). Nothing deleted. Check: startup output and help shorter; full
suite green.

## Final exam

One real task of yours runs the whole loop, and you give the 30-second and
manager explanations from its brief without help.

## Risks

- The brief feels like a form and gets waived every time: proposed answers,
  one question per turn, waiver rate reported by `awino reflect`.
- A drafted answer stands in for yours: the plan stays locked until problem
  and why are confirmed in your words.
- Scope creep: each phase ships alone; P0 changes no code.

## Decision taken by recommendation unless you object

A missing brief blocks `gate open`, waivable with "no mission: <why>".
