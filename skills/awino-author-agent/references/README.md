# Writing a prompt that holds up

## Contents

The eight parts of an agent prompt, the reasoning loops, the principles, and a spec for a
single function.

## Usage

Read this when writing an agent, a system prompt, or a prompt that code will call.

## Format

Tables to pick from. Take what the job needs, not all of it.

## Stability

On-demand reference; it does not override an approved spec.

## The eight parts

Keep every part to what this agent needs; leave out a part that would be filler.

| Part | Answers |
| --- | --- |
| Role and authority | Who is it, and what may it decide alone? |
| Goal and success criteria | What does finished look like, in a way someone can check? |
| Context and memory | Which facts and files does it get, and which source wins? |
| Tools and data | What can it call, when, and with what? |
| Process | Principles for the work, not a brittle if-else script |
| Guardrails | What is off limits, and when does it stop and ask? |
| Output format | The exact shape, as a schema when code reads it |
| Self-check | What does it verify against the goal before it finishes? |

## Reasoning loops

| Loop | Use it for | Where the check lives |
| --- | --- | --- |
| ReAct: think, act, read the result, repeat | tools, research, debugging | the tool result |
| Reflexion: critique the result, then revise | code, factual writing | a test or checker first, its own opinion second |
| Routing: classify, then hand over | several distinct jobs | code when the classes are clear, the model when not |

One revision pass is the default. More passes cost time and tend to talk a right answer wrong.

## Principles

1. **One job per prompt.** Chain prompts when the output of one is the input of the next.
2. **Context beats clever wording.** Give the exact files, schemas and rules; strip the rest.
3. **Structured output has a schema**, and the calling code validates it, then retries once with
   the error in the prompt.
4. **One to three examples**, including the awkward case, fix a format better than description.
5. **Say what to do**, set the limits, and allow "I don't know" as an answer.
6. **Work with one right answer goes to a tool**: sums, live data, syntax, dates.
7. **Low temperature** (0 to 0.2) for code, extraction and classification, where the model takes it.
8. **Prompts are code.** Version them, and run a fixed set of cases before and after each change.

## Spec for a function or method

Fill this in from the project before writing code. Ask only about a gap that changes the result.

```xml
<context>language and version, what the result is used for</context>
<task>the function name and what it returns</task>
<inputs>each input: type, valid range, meaning</inputs>
<logic>base rule, modifiers in order, rounding and limits</logic>
<edge_cases>missing or invalid input, zero, empty, boundaries, size limits</edge_cases>
<output>assumptions made, the code, tests for normal, boundary and invalid input</output>
```
