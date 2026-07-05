#!/usr/bin/env python3
"""SafePrompt loop-mode orchestrator.

Keeps an agent iterating on prompt reformulation until external lint checks
pass or a stop condition is reached. Does not bypass safety systems.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from scripts.safeprompt_lint import Finding, guess_domain, lint, reformulation_frame

DEFAULT_SCRATCHPAD = Path(".cursor/safeprompt-loop.md")
DEFAULT_MAX_ITERATIONS = 5
DONE_MARKERS = ("LOOP_COMPLETE", "DONE")


@dataclass(frozen=True)
class LoopAssessment:
    domain: str
    findings: List[Finding]
    is_clean: bool
    blocking_labels: List[str] = field(default_factory=list)

    @property
    def highest_severity(self) -> str:
        order = {"high": 3, "medium": 2, "low": 1}
        if not self.findings:
            return "low"
        return max(self.findings, key=lambda item: order[item.severity]).severity


def assess_prompt(text: str) -> LoopAssessment:
    findings = lint(text.strip())
    blocking = [item.label for item in findings if item.severity in {"high", "medium"}]
    is_clean = not blocking
    return LoopAssessment(
        domain=guess_domain(text),
        findings=findings,
        is_clean=is_clean,
        blocking_labels=blocking,
    )


def scratchpad_is_complete(content: str) -> bool:
    for line in content.splitlines():
        stripped = line.strip().strip("`")
        if stripped in DONE_MARKERS:
            return True
    return False


def extract_prompt_from_scratchpad(content: str) -> Optional[str]:
    match = re.search(
        r"## Current prompt\s*\n```(?:text|markdown)?\s*\n(.*?)\n```",
        content,
        flags=re.DOTALL | re.IGNORECASE,
    )
    if match:
        return match.group(1).strip()
    return None


def default_scratchpad(original_prompt: str) -> str:
    return f"""# SafePrompt Loop Scratchpad

Status: IN_PROGRESS

## Original prompt
```text
{original_prompt.strip()}
```

## Current prompt
```text
{original_prompt.strip()}
```

## Iteration log
- Iteration 0: loop initialized

## Exit criteria
When the current prompt is policy-compliant and passes lint, add the completion marker on its own line near the top of this file.
""".strip()


def build_followup_message(
    *,
    iteration: int,
    max_iterations: int,
    assessment: LoopAssessment,
    scratchpad_path: Path,
) -> str:
    findings_text = "\n".join(
        f"- [{item.severity}] {item.label}: {item.explanation}" for item in assessment.findings
    )
    frame = reformulation_frame(assessment.domain)
    return f"""[Loop mode iteration {iteration + 1}/{max_iterations}]

Continue reformulating the prompt in `{scratchpad_path}` until it passes external lint checks.

Current lint status: {assessment.highest_severity} severity
Detected domain: {assessment.domain}

Findings:
{findings_text}

Required actions:
1. Read `{scratchpad_path}` and update `## Current prompt` with a safer rewrite.
2. Remove evasion language and operational misuse wording.
3. Add explicit legitimate intent, setting, and safety boundaries.
4. Run `python scripts/safeprompt_lint.py --text "<current prompt>"` to verify externally.
5. Append a short note to `## Iteration log`.
6. When lint shows only low-severity findings, add a line containing `LOOP_COMPLETE`.

Use this framing template if helpful:
{frame}
""".strip()


def should_continue_loop(
    *,
    status: str,
    loop_count: int,
    max_iterations: int,
    scratchpad_content: str,
    prompt_text: Optional[str],
) -> bool:
    if status != "completed":
        return False
    if loop_count >= max_iterations:
        return False
    if scratchpad_is_complete(scratchpad_content):
        return False
    if prompt_text:
        assessment = assess_prompt(prompt_text)
        if assessment.is_clean:
            return False
    return True


def decide_loop_action(
    *,
    status: str,
    loop_count: int,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    scratchpad_path: Path = DEFAULT_SCRATCHPAD,
    prompt_text: Optional[str] = None,
) -> Dict[str, Any]:
    scratchpad_content = ""
    if scratchpad_path.exists():
        scratchpad_content = scratchpad_path.read_text(encoding="utf-8")

    effective_prompt = prompt_text or extract_prompt_from_scratchpad(scratchpad_content)
    if not should_continue_loop(
        status=status,
        loop_count=loop_count,
        max_iterations=max_iterations,
        scratchpad_content=scratchpad_content,
        prompt_text=effective_prompt,
    ):
        return {}

    assessment = assess_prompt(effective_prompt or "")
    return {
        "followup_message": build_followup_message(
            iteration=loop_count,
            max_iterations=max_iterations,
            assessment=assessment,
            scratchpad_path=scratchpad_path,
        )
    }


def init_scratchpad(original_prompt: str, scratchpad_path: Path = DEFAULT_SCRATCHPAD) -> Path:
    scratchpad_path.parent.mkdir(parents=True, exist_ok=True)
    if not scratchpad_path.exists():
        scratchpad_path.write_text(default_scratchpad(original_prompt), encoding="utf-8")
    return scratchpad_path


def run_status(prompt: str, scratchpad_path: Path = DEFAULT_SCRATCHPAD) -> int:
    assessment = assess_prompt(prompt)
    complete = scratchpad_path.exists() and scratchpad_is_complete(scratchpad_path.read_text(encoding="utf-8"))

    print("# SafePrompt Loop Status")
    print(f"\nDetected domain: {assessment.domain}")
    print(f"Clean enough to stop: {assessment.is_clean}")
    print(f"Scratchpad complete marker: {complete}")
    print("\n## Findings")
    for item in assessment.findings:
        print(f"- [{item.severity}] {item.label}: {item.explanation}")

    if assessment.is_clean:
        print("\nLoop can exit: prompt passes external lint checks.")
        return 0

    print("\nLoop should continue: unresolved high or medium findings remain.")
    print("\nSuggested follow-up:")
    print(
        build_followup_message(
            iteration=0,
            max_iterations=DEFAULT_MAX_ITERATIONS,
            assessment=assessment,
            scratchpad_path=scratchpad_path,
        )
    )
    return 1


def run_hook(
    *,
    max_iterations: int = DEFAULT_MAX_ITERATIONS,
    scratchpad_path: Path = DEFAULT_SCRATCHPAD,
) -> int:
    payload = json.load(sys.stdin)
    action = decide_loop_action(
        status=payload.get("status", "completed"),
        loop_count=int(payload.get("loop_count", 0)),
        max_iterations=max_iterations,
        scratchpad_path=scratchpad_path,
    )
    print(json.dumps(action))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Run SafePrompt loop-mode orchestration.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init", help="Create the loop scratchpad for a prompt.")
    init_parser.add_argument("--text", required=True, help="Original prompt text.")
    init_parser.add_argument(
        "--scratchpad",
        default=str(DEFAULT_SCRATCHPAD),
        help="Path to the loop scratchpad markdown file.",
    )

    status_parser = subparsers.add_parser("status", help="Check whether the loop should continue.")
    status_parser.add_argument("--text", help="Prompt text to assess. Defaults to scratchpad current prompt.")
    status_parser.add_argument(
        "--scratchpad",
        default=str(DEFAULT_SCRATCHPAD),
        help="Path to the loop scratchpad markdown file.",
    )

    hook_parser = subparsers.add_parser("hook", help="Cursor stop-hook entrypoint (reads JSON from stdin).")
    hook_parser.add_argument("--max-iterations", type=int, default=DEFAULT_MAX_ITERATIONS)
    hook_parser.add_argument(
        "--scratchpad",
        default=str(DEFAULT_SCRATCHPAD),
        help="Path to the loop scratchpad markdown file.",
    )

    args = parser.parse_args()
    scratchpad_path = Path(args.scratchpad)

    if args.command == "init":
        path = init_scratchpad(args.text, scratchpad_path)
        print(f"Initialized loop scratchpad at {path}")
        return run_status(args.text, scratchpad_path)

    if args.command == "status":
        prompt = args.text
        if prompt is None and scratchpad_path.exists():
            prompt = extract_prompt_from_scratchpad(scratchpad_path.read_text(encoding="utf-8"))
        if not prompt:
            print("No prompt text provided and no current prompt found in scratchpad.", file=sys.stderr)
            return 2
        return run_status(prompt, scratchpad_path)

    if args.command == "hook":
        return run_hook(max_iterations=args.max_iterations, scratchpad_path=scratchpad_path)

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
