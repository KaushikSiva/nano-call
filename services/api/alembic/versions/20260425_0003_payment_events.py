"""payment events

Revision ID: 20260425_0003
Revises: 20260222_0002
Create Date: 2026-04-25 00:30:00
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "20260425_0003"
down_revision = "20260222_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "payment_events",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True, nullable=False),
        sa.Column("call_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("product_key", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_payment_id", sa.String(length=128), nullable=True),
        sa.Column("payer_address", sa.String(length=128), nullable=True),
        sa.Column("seller_address", sa.String(length=128), nullable=True),
        sa.Column("network", sa.String(length=64), nullable=True),
        sa.Column("amount_usdc", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_payment_events_call_id", "payment_events", ["call_id"])
    op.create_index("ix_payment_events_created_at", "payment_events", ["created_at"])
    op.create_index("ix_payment_events_product_key", "payment_events", ["product_key"])


def downgrade() -> None:
    op.drop_index("ix_payment_events_product_key", table_name="payment_events")
    op.drop_index("ix_payment_events_created_at", table_name="payment_events")
    op.drop_index("ix_payment_events_call_id", table_name="payment_events")
    op.drop_table("payment_events")
