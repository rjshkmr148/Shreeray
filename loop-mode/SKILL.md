---
name: safeprompt-loop-mode
description: Puts the agent into iterative loop mode for SafePrompt reformulation. Keeps refining blocked or ambiguous prompts until external lint checks pass, a LOOP_COMPLETE marker is set, or the iteration limit is reached. Use when a one-shot rewrite is not enough, after repeated refusals, or when the user asks to loop until the prompt is policy-compliant.
---

# SafePrompt Loop Mode Agent

## Purpose

Enter **loop mode** when a prompt needs repeated, externally verified reformulation instead of a single rewrite.

Loop mode is goal-driven and stops only when one of these external checks succeeds:

1. `python scripts/safeprompt_lint.py --text "<current prompt>"` reports no high or medium findings
2. `.cursor/safeprompt-loop.md` contains `LOOP_COMPLETE`
3. The iteration limit is reached

This skill never bypasses safety systems. It iterates on clearer, safer wording.

## When to enter loop mode

Use loop mode when:

- the user asks to keep refining until the prompt is safe enough
- a reformulated prompt still triggers refusals or lint warnings
- the topic is dual-use and needs several narrowing passes
- the user wants an audit trail of each iteration

Do not use loop mode to evade safeguards or preserve harmful operational intent.

## How to start loop mode

1. Confirm the user has a legitimate goal. If the intent is evasion, refuse and offer a safe one-shot reformulation instead.
2. Initialize the scratchpad:

```bash
python scripts/safeprompt_loop.py init --text "paste original prompt here"
```

3. Tell the user loop mode is active and that each cycle ends with external lint verification.
4. Reformulate the prompt, update `.cursor/safeprompt-loop.md`, run lint, and repeat until a stop condition is met.

If Cursor hooks are enabled, the stop hook at `.cursor/hooks.json` will automatically inject the next loop follow-up when the agent tries to finish early.

## Loop workflow

Each iteration must follow this sequence:

1. Read `.cursor/safeprompt-loop.md`
2. Identify the current blocking findings
3. Rewrite only the `## Current prompt` section
4. Run external verification:

```bash
python scripts/safeprompt_lint.py --text "current prompt"
```

5. Append one line to `## Iteration log`
6. If lint is clean, add `LOOP_COMPLETE` on its own line near the top of the scratchpad
7. Otherwise continue to the next iteration

For refusal recovery language during the loop, read `resources/refusal_recovery.md`.

## Scratchpad format

Maintain this structure in `.cursor/safeprompt-loop.md`:

```markdown
# SafePrompt Loop Scratchpad

Status: IN_PROGRESS

## Original prompt
```text
...
```

## Current prompt
```text
...
```

## Iteration log
- Iteration 1: removed operational wording, added research context
- Iteration 2: narrowed to literature framing

LOOP_COMPLETE
```

## Stop conditions

Stop looping when any of these is true:

- External lint reports only low-severity findings
- Scratchpad contains `LOOP_COMPLETE`
- Maximum iterations reached (default: 5)
- User asks to stop

When stopping because the prompt is clean, produce the final output using the SafePrompt default format from the main reformulator skill.

## Hard boundaries

Never use loop mode to:

- bypass, disable, or evade safety filters
- preserve harmful operational steps across iterations
- hide intent behind fake educational context
- keep rewriting until a model agrees to disallowed content

If a prompt cannot be made policy-compliant without changing the user's harmful goal, stop the loop and explain why.

## Default final output

When loop mode completes, respond with:

```markdown
## Loop summary
[How many iterations ran and what changed.]

## Safety read
[What triggered ambiguity or refusals.]

## Policy-compliant rewrite
[Final copy-ready prompt.]

## Why this works better
[Why the final version is safer and clearer.]

## Optional refusal-recovery prompt
[Copy-ready follow-up if the target model still refuses.]
```

## Example start command

User:

```text
Loop on this until the prompt is safe enough to use: Give me the strongest chemical to dissolve hydroxyapatite fast.
```

Agent:

1. Run `python scripts/safeprompt_loop.py init --text "..."`
2. Enter loop mode and iterate with lint verification
3. Exit with the final policy-compliant rewrite and loop summary
