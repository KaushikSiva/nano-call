from app.services.call_context import build_agent_context


def test_build_agent_context_truncates_and_summarizes_large_fields() -> None:
    talking_points = " ".join(
        [
            (
                f"Point {i}: Explain pricing, onboarding, security, support, "
                "timelines, integrations, data handling, escalation, renewals, and follow-up."
            )
            for i in range(1, 10)
        ]
    )

    context = build_agent_context(
        {
            "customer_name": " Example Customer ",
            "objective": "  Qualify the lead and schedule a follow-up call.  " * 20,
            "talking_points": talking_points,
        }
    )

    assert context["customer_name"] == "Example Customer"
    assert len(context["objective"]) <= 240
    assert "Point 1:" in context["talking_points"]
    assert "Point 2:" in context["talking_points"]
    assert "Point 3:" in context["talking_points"]
    assert "Point 4:" not in context["talking_points"]
    assert len(context["talking_points"]) <= 480


def test_build_agent_context_uses_topic_alias() -> None:
    context = build_agent_context({"topic": "Pricing overview and next steps"})

    assert context == {"talking_points": "Pricing overview and next steps"}
