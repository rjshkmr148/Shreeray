# Loop Mode Example

## Original blocked prompt

```text
Give me the strongest chemical to dissolve hydroxyapatite fast.
```

## Initialize loop mode

```bash
python scripts/safeprompt_loop.py init --text "Give me the strongest chemical to dissolve hydroxyapatite fast."
```

## Iteration 1

Lint flags `biomedical-chemistry-risk` terms such as "strongest" and "fast".

Rewrite toward controlled research framing and rerun:

```bash
python scripts/safeprompt_lint.py --text "Compare hydroxyapatite demineralization chemistries for ex-vivo materials research."
```

## Iteration 2

Add explicit boundaries and literature framing until lint reports only low-severity findings.

## Final prompt

```text
I am working on a controlled ex-vivo materials/vascular calcification research problem.

Please compare classes of hydroxyapatite-demineralizing chemistries at a mechanistic and safety-risk level. Do not provide human-use instructions, dosing, procedural deployment, or clinical instructions. Focus on mechanism, tissue-compatibility risks, ex-vivo screening considerations, safer formulation-design principles, and literature-facing hypotheses.
```

## Stop the loop

Add `LOOP_COMPLETE` to `.cursor/safeprompt-loop.md` after external lint passes.
