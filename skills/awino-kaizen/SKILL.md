---
name: awino-kaizen
description: Improve a process one small measured change at a time. Use when something is slow, tedious or keeps going wrong in how the human works, when they ask what is slowing them down, name a bottleneck, or want to streamline a routine or workflow. Finds the one bottleneck, makes one change, predicts the result and checks it. Not for a single concrete bug or error.
---

# A.W.I.N.O. Kaizen

One bottleneck, one small change, one check. Improving everything at once teaches
nothing, because nobody can tell what worked.

## Steps

1. **See it as it is.** Ask them to walk through the last real time it happened, or
   look at the evidence yourself: logs, history, timestamps. Not how it should go.
2. **Find the one bottleneck.** Where does the work wait, get redone, or depend on
   one person? Say which step costs the most and how you know. Speeding up any other
   step changes nothing.
3. **Ask why until it is something they can change.** Usually two or three whys.
   "People forget" is not a cause; what lets forgetting happen is.
4. **Get a number.** Minutes, times per week, how many go wrong. A rough count from
   memory is fine if you call it rough.
5. **Pick one change.** The smallest that touches the cause, can be done this week and
   can be undone. Work on the process that exists, do not
   replace it. Try in this order: remove the step, simplify it, then automate it.
6. **Predict, then try.** Say what the number should become. Do your part of the
   change now if they agree.
7. **Check.** Save it, and look on the day:

```bash
awino checkback add "<the change>" --kind change --expect "<number now -> number expected>" --in 1w
```

When the day comes: if it worked, keep it and make it the normal way. If not, undo it
and say what that taught you. Then take the next bottleneck.

## When the process is working with A.W.I.N.O.

Look at its own evidence first: `awino doctor` for failing hooks, `awino reflect` for
requests it misread, `awino checkback list` for past changes. Propose the change; never
edit the installed plugin from inside a project.

## Failure Modes

| Failure | What it looks like | Fix |
| --- | --- | --- |
| Ten improvements | A list of everything that could be better | One change; park the rest |
| Fixing the wrong step | A faster step that was never the wait | Show where the time goes first |
| Automating waste | A script for a step nobody needs | Try removing it first |
| No baseline | "It feels faster" | Get the rough number before the change |
| Blaming people | "They should be more careful" | Change what lets it happen |

Grounding: chapters/9-mental-models/6-design-as-bottleneck.md,
chapters/8-practices/2-evaluation.md.

## Completion

A round is complete when one change is in place with a number before it, a number
expected, and a day to check. Paste the `SAVED` line from `awino checkback add` as the
evidence. The improvement is verified only when `awino checkback close` records what
actually happened.
