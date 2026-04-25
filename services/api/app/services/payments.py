from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.call import PaymentEvent
from app.schemas.calls import PaymentEventCreateRequest


def create_payment_event(db: Session, payload: PaymentEventCreateRequest) -> PaymentEvent:
    event = PaymentEvent(
        call_id=payload.call_id,
        product_key=payload.product_key,
        provider=payload.provider,
        provider_payment_id=payload.provider_payment_id,
        wallet_id=payload.wallet_id,
        payer_address=payload.payer_address,
        seller_address=payload.seller_address,
        network=payload.network,
        amount_usdc=payload.amount_usdc,
        status=payload.status,
        tx_hash=payload.tx_hash,
        explorer_url=payload.explorer_url,
        metadata_json=payload.metadata,
    )
    db.add(event)
    db.commit()
    db.refresh(event)
    return event


def list_payment_events(db: Session, call_id: UUID) -> list[PaymentEvent]:
    stmt = (
        select(PaymentEvent)
        .where(PaymentEvent.call_id == call_id)
        .order_by(PaymentEvent.created_at.desc())
    )
    return list(db.scalars(stmt).all())


def get_payment_event_by_product(db: Session, call_id: UUID, product_key: str) -> PaymentEvent | None:
    stmt = (
        select(PaymentEvent)
        .where(PaymentEvent.call_id == call_id, PaymentEvent.product_key == product_key)
        .limit(1)
    )
    return db.scalar(stmt)


def list_recent_payment_events(db: Session, limit: int = 20) -> list[PaymentEvent]:
    stmt = select(PaymentEvent).order_by(PaymentEvent.created_at.desc()).limit(limit)
    return list(db.scalars(stmt).all())
