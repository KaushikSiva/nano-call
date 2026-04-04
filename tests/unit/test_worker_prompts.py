import sys
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "services" / "agent-worker"))

from worker.prompts import build_opening_instruction, compose_system_prompt


def test_opening_instruction_keeps_long_talking_points_as_background() -> None:
    talking_points = " ".join(
        [
            (
                f"Point {i}: Explain pricing, onboarding, security, support, "
                "timelines, integrations, data handling, escalation, renewals, and follow-up."
            )
            for i in range(1, 10)
        ]
    )

    instruction = build_opening_instruction(
        {
            "customer_name": "Test Recipient",
            "objective": "Schedule a short qualification call.",
            "talking_points": talking_points,
        }
    )

    assert "Do not list or summarize the talking points in the opening response." in instruction
    assert "Point 1:" in instruction
    assert "Point 2:" in instruction
    assert "Point 3:" in instruction
    assert "Point 4:" not in instruction


def test_compose_system_prompt_uses_structured_context_summary() -> None:
    prompt = compose_system_prompt(
        {
            "customer_name": "Test Recipient",
            "objective": "Schedule a short qualification call.",
            "talking_points": "Point 1: Pricing. Point 2: Security. Point 3: Timeline. Point 4: Renewal.",
        }
    )

    assert "Call context:" in prompt
    assert "- Caller name: Test Recipient" in prompt
    assert "- Objective: Schedule a short qualification call." in prompt
    assert "Point 1:" in prompt
    assert "Point 4:" not in prompt
