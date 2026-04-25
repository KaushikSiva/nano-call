"""payment event tx fields

Revision ID: 20260425_0004
Revises: 20260425_0003
Create Date: 2026-04-25 01:10:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260425_0004"
down_revision = "20260425_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payment_events", sa.Column("wallet_id", sa.String(length=128), nullable=True))
    op.add_column("payment_events", sa.Column("tx_hash", sa.String(length=128), nullable=True))
    op.add_column("payment_events", sa.Column("explorer_url", sa.String(length=256), nullable=True))


def downgrade() -> None:
    op.drop_column("payment_events", "explorer_url")
    op.drop_column("payment_events", "tx_hash")
    op.drop_column("payment_events", "wallet_id")
