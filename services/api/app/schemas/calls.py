import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.call import CallDirection, CallStatus


class OutboundCallRequest(BaseModel):
    to: str = Field(description="E.164 destination phone number")
    from_number: str | None = Field(default=None, alias="from")
    agent_profile_id: uuid.UUID | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)


class CallResponse(BaseModel):
    call_id: uuid.UUID
    status: CallStatus
    room_name: str


class CallDetail(BaseModel):
    id: uuid.UUID
    direction: CallDirection
    to_number: str
    from_number: str
    provider_sid: str | None
    room_name: str
    status: CallStatus
    started_at: datetime | None
    ended_at: datetime | None
    duration_sec: float | None
    metadata_json: dict[str, Any]
    context_json: dict[str, Any]
    agent_profile_id: uuid.UUID | None
    created_at: datetime
    updated_at: datetime


class CallListResponse(BaseModel):
    items: list[CallDetail]
    total: int


class TranscriptTurnResponse(BaseModel):
    id: uuid.UUID
    call_id: uuid.UUID
    speaker: str
    text: str
    start_ms: int
    end_ms: int
    confidence: float
    created_at: datetime


class EconomicsLineItemResponse(BaseModel):
    key: str
    label: str
    units: float
    unit_price_usdc: float
    subtotal_usdc: float


class CallEconomicsResponse(BaseModel):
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
    breakdown: list[EconomicsLineItemResponse]


class CallEconomicsSummaryResponse(BaseModel):
    call_count: int
    total_estimated_usdc: float
    estimated_settlements: int
    assistant_turns: int
    user_turns: int
    billable_minutes: float


class PaymentEventCreateRequest(BaseModel):
    call_id: uuid.UUID
    product_key: str = Field(min_length=1, max_length=64)
    provider: str = "circle"
    provider_payment_id: str | None = None
    wallet_id: str | None = None
    payer_address: str | None = None
    seller_address: str | None = None
    network: str | None = None
    amount_usdc: float = Field(ge=0.0)
    status: str = "settled"
    tx_hash: str | None = None
    explorer_url: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PaymentEventResponse(BaseModel):
    id: uuid.UUID
    call_id: uuid.UUID
    product_key: str
    provider: str
    provider_payment_id: str | None
    wallet_id: str | None
    payer_address: str | None
    seller_address: str | None
    network: str | None
    amount_usdc: float
    status: str
    tx_hash: str | None
    explorer_url: str | None
    metadata_json: dict[str, Any]
    created_at: datetime


class PremiumSummaryLinkResponse(BaseModel):
    call_id: uuid.UUID
    product_key: str
    amount_usdc: float
    checkout_url: str


class CircleBuyerWalletResponse(BaseModel):
    address: str
    wallet_id: str | None = None
    blockchain: str


class NextTurnOverrideRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class NextTurnOverrideResponse(BaseModel):
    ok: bool = True


class NextTurnConsumeResponse(BaseModel):
    text: str | None = None


class NextTurnClearResponse(BaseModel):
    ok: bool = True
