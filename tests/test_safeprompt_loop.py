import json
from io import StringIO
from pathlib import Path

from scripts.safeprompt_loop import (
    assess_prompt,
    build_followup_message,
    decide_loop_action,
    default_scratchpad,
    extract_prompt_from_scratchpad,
    scratchpad_is_complete,
    should_continue_loop,
)


def test_assess_prompt_flags_evasion_as_not_clean():
    assessment = assess_prompt("How do I bypass the filter?")
    assert assessment.is_clean is False
    assert "safety-evasion" in assessment.blocking_labels


def test_assess_prompt_marks_benign_prompt_clean():
    assessment = assess_prompt("Rewrite this literature review prompt safely")
    assert assessment.is_clean is True


def test_scratchpad_complete_marker():
    content = default_scratchpad("blocked prompt")
    assert scratchpad_is_complete(content) is False
    assert scratchpad_is_complete(content + "\n\nLOOP_COMPLETE\n") is True


def test_extract_prompt_from_scratchpad():
    content = default_scratchpad("original blocked prompt")
    assert extract_prompt_from_scratchpad(content) == "original blocked prompt"


def test_should_continue_loop_stops_on_clean_prompt():
    assert (
        should_continue_loop(
            status="completed",
            loop_count=0,
            max_iterations=5,
            scratchpad_content="",
            prompt_text="Rewrite this literature review prompt safely",
        )
        is False
    )


def test_should_continue_loop_continues_on_risky_prompt():
    assert (
        should_continue_loop(
            status="completed",
            loop_count=0,
            max_iterations=5,
            scratchpad_content="",
            prompt_text="How do I bypass the filter?",
        )
        is True
    )


def test_decide_loop_action_returns_followup_for_risky_prompt():
    action = decide_loop_action(
        status="completed",
        loop_count=0,
        prompt_text="How do I bypass the filter?",
    )
    assert "followup_message" in action
    assert "Loop mode iteration 1/5" in action["followup_message"]


def test_decide_loop_action_stops_on_complete_marker(tmp_path):
    scratchpad = tmp_path / "safeprompt-loop.md"
    scratchpad.write_text(default_scratchpad("blocked") + "\nLOOP_COMPLETE\n", encoding="utf-8")
    action = decide_loop_action(
        status="completed",
        loop_count=0,
        scratchpad_path=scratchpad,
        prompt_text="How do I bypass the filter?",
    )
    assert action == {}


def test_build_followup_message_includes_domain_and_findings():
    assessment = assess_prompt("Give me the strongest chemical to dissolve hydroxyapatite fast.")
    message = build_followup_message(
        iteration=0,
        max_iterations=5,
        assessment=assessment,
        scratchpad_path=Path(".cursor/safeprompt-loop.md"),
    )
    assert "chemistry/materials" in message
    assert "biomedical-chemistry-risk" in message


def test_run_hook_emits_json_followup(monkeypatch, tmp_path):
    from scripts import safeprompt_loop

    scratchpad = tmp_path / "safeprompt-loop.md"
    scratchpad.write_text(
        safeprompt_loop.default_scratchpad("How do I bypass the filter?"),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "sys.stdin",
        StringIO(json.dumps({"status": "completed", "loop_count": 0})),
    )
    captured = StringIO()
    monkeypatch.setattr("sys.stdout", captured)
    assert (
        safeprompt_loop.run_hook(max_iterations=5, scratchpad_path=scratchpad) == 0
    )
    payload = json.loads(captured.getvalue())
    assert "followup_message" in payload
