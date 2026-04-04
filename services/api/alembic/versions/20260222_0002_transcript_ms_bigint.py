"""make transcript timestamps bigint

Revision ID: 20260222_0002
Revises: 20260219_0001
Create Date: 2026-02-22 00:02:00
"""

from alembic import op
import sqlalchemy as sa


revision = "20260222_0002"
down_revision = "20260219_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "transcript_turns",
        "start_ms",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
        postgresql_using="start_ms::bigint",
    )
    op.alter_column(
        "transcript_turns",
        "end_ms",
        existing_type=sa.Integer(),
        type_=sa.BigInteger(),
        existing_nullable=False,
        postgresql_using="end_ms::bigint",
    )


def downgrade() -> None:
    op.alter_column(
        "transcript_turns",
        "end_ms",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=False,
        postgresql_using="end_ms::integer",
    )
    op.alter_column(
        "transcript_turns",
        "start_ms",
        existing_type=sa.BigInteger(),
        type_=sa.Integer(),
        existing_nullable=False,
        postgresql_using="start_ms::integer",
    )
