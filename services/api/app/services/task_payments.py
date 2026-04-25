from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.call import Call, CallStatus
from app.schemas.calls import PaymentEventCreateRequest
from app.services.circle_payments import is_circle_payment_enabled, transfer_usdc_on_arc
from app.services.payments import create_payment_event, get_payment_event_by_product

logger = logging.getLogger(__name__)

CALL_TASK_PRODUCT_KEY = "completed_call_task"


def maybe_create_completed_call_payment(db: Session, call: Call, settings: Settings) -> None:
    if call.status != CallStatus.completed:
        return
    if not is_circle_payment_enabled(settings):
        return
    if get_payment_event_by_product(db, call.id, CALL_TASK_PRODUCT_KEY):
        return

    destination_address = settings.nanopayments_seller_address
    buyer_address = settings.circle_buyer_wallet_address
    if not destination_address:
        logger.warning("Circle task payment skipped for call_id=%s missing seller wallet config", call.id)
        return

    try:
        result = transfer_usdc_on_arc(
            settings=settings,
            destination_address=destination_address,
            amount_usdc=settings.circle_payment_amount_usdc,
        )
    except Exception:
        logger.exception("Circle task payment failed for call_id=%s", call.id)
        return

    create_payment_event(
        db,
        PaymentEventCreateRequest(
            call_id=call.id,
            product_key=CALL_TASK_PRODUCT_KEY,
            provider="circle",
            provider_payment_id=result.transaction_id,
            wallet_id=result.wallet_id,
            payer_address=result.source_address or buyer_address,
            seller_address=result.destination_address,
            network=result.blockchain,
            amount_usdc=result.amount_usdc,
            status=result.state.lower(),
            tx_hash=result.tx_hash,
            explorer_url=result.explorer_url,
            metadata=result.raw,
        ),
    )


def trigger_completed_call_payment(db: Session, call: Call, settings: Settings) -> bool:
    if call.status != CallStatus.completed:
        return False
    if not is_circle_payment_enabled(settings):
        return False
    if get_payment_event_by_product(db, call.id, CALL_TASK_PRODUCT_KEY):
        return True

    maybe_create_completed_call_payment(db, call, settings)
    return get_payment_event_by_product(db, call.id, CALL_TASK_PRODUCT_KEY) is not None
