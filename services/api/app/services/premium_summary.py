from app.models.call import Call, TranscriptTurn


def build_premium_summary(call: Call, turns: list[TranscriptTurn]) -> dict:
    user_turns = [turn for turn in turns if turn.speaker.strip().lower() != "assistant"]
    assistant_turns = [turn for turn in turns if turn.speaker.strip().lower() == "assistant"]

    return {
        "call_id": str(call.id),
        "status": call.status.value if hasattr(call.status, "value") else str(call.status),
        "headline": "Paid call intelligence summary",
        "overview": (
            f"Call between {call.from_number} and {call.to_number} "
            f"contains {len(turns)} transcript turns with {len(user_turns)} caller turns "
            f"and {len(assistant_turns)} assistant turns."
        ),
        "latest_caller_turn": user_turns[-1].text if user_turns else None,
        "latest_agent_turn": assistant_turns[-1].text if assistant_turns else None,
        "recommended_next_action": (
            "Escalate to a human specialist if the caller asks for pricing, cancellation, or legal confirmation."
        ),
        "transcript_preview": [turn.text for turn in turns[-3:]],
    }
