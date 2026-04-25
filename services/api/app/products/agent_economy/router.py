from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import require_api_token
from app.db.session import get_db
from app.models.call import CallStatus
from app.schemas.calls import (
    CallEconomicsResponse,
    CallEconomicsSummaryResponse,
    PaymentEventCreateRequest,
    PaymentEventResponse,
    PremiumSummaryLinkResponse,
    CircleBuyerWalletResponse,
)
from app.services import calls as call_service
from app.services.circle_payments import ensure_buyer_wallet, is_circle_payment_enabled
from app.services.economics import build_call_economics
from app.services.payments import create_payment_event, list_payment_events, list_recent_payment_events
from app.services.premium_summary import build_premium_summary
from app.services.task_payments import trigger_completed_call_payment

router = APIRouter(prefix="/v1/calls", tags=["agent-economy"], dependencies=[Depends(require_api_token)])


@router.get("/economics/summary", response_model=CallEconomicsSummaryResponse)
def get_call_economics_summary(
    status: CallStatus | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> CallEconomicsSummaryResponse:
    settings = get_settings()
    calls, _ = call_service.list_calls(db, status, limit, offset)

    total_estimated_usdc = 0.0
    estimated_settlements = 0
    assistant_turns = 0
    user_turns = 0
    billable_minutes = 0.0

    for call in calls:
        snapshot = build_call_economics(call, call_service.list_transcript(db, call.id), settings)
        total_estimated_usdc += snapshot.total_estimated_usdc
        estimated_settlements += snapshot.estimated_settlements
        assistant_turns += snapshot.assistant_turns
        user_turns += snapshot.user_turns
        billable_minutes += snapshot.billable_minutes

    return CallEconomicsSummaryResponse(
        call_count=len(calls),
        total_estimated_usdc=round(total_estimated_usdc, 6),
        estimated_settlements=estimated_settlements,
        assistant_turns=assistant_turns,
        user_turns=user_turns,
        billable_minutes=round(billable_minutes, 3),
    )


@router.get("/{call_id}/economics", response_model=CallEconomicsResponse)
def get_call_economics(call_id: UUID, db: Session = Depends(get_db)) -> CallEconomicsResponse:
    call = call_service.get_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    settings = get_settings()
    snapshot = build_call_economics(call, call_service.list_transcript(db, call_id), settings)
    return CallEconomicsResponse.model_validate(snapshot, from_attributes=True)


@router.get("/{call_id}/payments", response_model=list[PaymentEventResponse])
def get_call_payments(call_id: UUID, db: Session = Depends(get_db)) -> list[PaymentEventResponse]:
    if not call_service.get_call(db, call_id):
        raise HTTPException(status_code=404, detail="Call not found")
    events = list_payment_events(db, call_id)
    return [PaymentEventResponse.model_validate(event, from_attributes=True) for event in events]


@router.get("/payments/recent", response_model=list[PaymentEventResponse])
def get_recent_payments(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[PaymentEventResponse]:
    events = list_recent_payment_events(db, limit=limit)
    return [PaymentEventResponse.model_validate(event, from_attributes=True) for event in events]


@router.post("/payments", response_model=PaymentEventResponse)
def create_call_payment(payload: PaymentEventCreateRequest, db: Session = Depends(get_db)) -> PaymentEventResponse:
    if not call_service.get_call(db, payload.call_id):
        raise HTTPException(status_code=404, detail="Call not found")
    event = create_payment_event(db, payload)
    return PaymentEventResponse.model_validate(event, from_attributes=True)


@router.get("/{call_id}/premium-summary-link", response_model=PremiumSummaryLinkResponse)
def get_premium_summary_link(call_id: UUID, db: Session = Depends(get_db)) -> PremiumSummaryLinkResponse:
    if not call_service.get_call(db, call_id):
        raise HTTPException(status_code=404, detail="Call not found")

    settings = get_settings()
    return PremiumSummaryLinkResponse(
        call_id=call_id,
        product_key="premium_summary",
        amount_usdc=0.01,
        checkout_url=f"{settings.nanopayments_base_url}/premium/calls/{call_id}/summary",
    )


@router.get("/{call_id}/premium-summary")
def get_premium_summary(call_id: UUID, db: Session = Depends(get_db)) -> dict:
    call = call_service.get_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")
    turns = call_service.list_transcript(db, call_id)
    return build_premium_summary(call, turns)


@router.post("/{call_id}/payments/task")
def trigger_call_task_payment(call_id: UUID, db: Session = Depends(get_db)) -> dict:
    call = call_service.get_call(db, call_id)
    if not call:
        raise HTTPException(status_code=404, detail="Call not found")

    ok = trigger_completed_call_payment(db, call, get_settings())
    if not ok:
        raise HTTPException(status_code=409, detail="Task payment could not be created")
    return {"ok": True}


@router.get("/payments/buyer-wallet", response_model=CircleBuyerWalletResponse)
def get_buyer_wallet() -> CircleBuyerWalletResponse:
    settings = get_settings()
    if not is_circle_payment_enabled(settings):
        raise HTTPException(status_code=409, detail="Circle buyer wallet config is incomplete")
    address, wallet_id = ensure_buyer_wallet(settings)
    return CircleBuyerWalletResponse(
        address=address,
        wallet_id=wallet_id,
        blockchain=settings.circle_wallet_blockchain,
    )
