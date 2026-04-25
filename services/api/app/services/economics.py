from __future__ import annotations

from dataclasses import dataclass
from math import ceil

from app.core.config import Settings
from app.models.call import Call, TranscriptTurn


@dataclass(frozen=True)
class EconomicsLineItem:
    key: str
    label: str
    units: float
    unit_price_usdc: float
    subtotal_usdc: float


@dataclass(frozen=True)
class CallEconomicsSnapshot:
    settlement_currency: str
    settlement_network: str
    settlement_mode: str
    total_turns: int
    user_turns: int
    assistant_turns: int
    transcript_characters: int
    billable_minutes: float
    estimated_settlements: int
    total_estimated_usdc: float
    breakdown: list[EconomicsLineItem]


def _round_usdc(value: float) -> float:
    return round(value, 6)


def build_call_economics(call: Call, turns: list[TranscriptTurn], settings: Settings) -> CallEconomicsSnapshot:
    assistant_turns = sum(1 for turn in turns if turn.speaker.strip().lower() == "assistant")
    user_turns = sum(1 for turn in turns if turn.speaker.strip().lower() != "assistant")
    transcript_characters = sum(len(turn.text or "") for turn in turns)

    duration_seconds = float(call.duration_sec or 0.0)
    if duration_seconds <= 0 and turns:
        max_end_ms = max(turn.end_ms for turn in turns)
        duration_seconds = max_end_ms / 1000.0
    billable_minutes = duration_seconds / 60.0 if duration_seconds > 0 else 0.0

    breakdown = [
        EconomicsLineItem(
            key="assistant_turns",
            label="Assistant response routing",
            units=float(assistant_turns),
            unit_price_usdc=settings.micropayment_per_assistant_turn_usdc,
            subtotal_usdc=_round_usdc(assistant_turns * settings.micropayment_per_assistant_turn_usdc),
        ),
        EconomicsLineItem(
            key="user_turns",
            label="Caller intent ingestion",
            units=float(user_turns),
            unit_price_usdc=settings.micropayment_per_user_turn_usdc,
            subtotal_usdc=_round_usdc(user_turns * settings.micropayment_per_user_turn_usdc),
        ),
        EconomicsLineItem(
            key="minutes",
            label="Live voice orchestration",
            units=round(billable_minutes, 3),
            unit_price_usdc=settings.micropayment_per_call_minute_usdc,
            subtotal_usdc=_round_usdc(billable_minutes * settings.micropayment_per_call_minute_usdc),
        ),
        EconomicsLineItem(
            key="transcript_chars",
            label="Transcript settlement volume",
            units=float(transcript_characters),
            unit_price_usdc=settings.micropayment_per_transcript_char_usdc,
            subtotal_usdc=_round_usdc(transcript_characters * settings.micropayment_per_transcript_char_usdc),
        ),
    ]

    total_estimated_usdc = _round_usdc(sum(item.subtotal_usdc for item in breakdown))
    estimated_settlements = max(1, ceil(len(turns) / 2)) if turns else 0

    return CallEconomicsSnapshot(
        settlement_currency="USDC",
        settlement_network="Arc",
        settlement_mode="estimated_nanopayments",
        total_turns=len(turns),
        user_turns=user_turns,
        assistant_turns=assistant_turns,
        transcript_characters=transcript_characters,
        billable_minutes=round(billable_minutes, 3),
        estimated_settlements=estimated_settlements,
        total_estimated_usdc=total_estimated_usdc,
        breakdown=breakdown,
    )
