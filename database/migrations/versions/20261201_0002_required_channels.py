"""Add required_channels table for mandatory subscription

Revision ID: 20261201_0002
Revises: 20261130_0001
Create Date: 2026-12-01 20:56:00
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261201_0002"
down_revision = "20261130_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "required_channels",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("chat_identifier", sa.String(length=128), nullable=False),
        sa.Column("title", sa.String(length=128), nullable=False),
        sa.Column("invite_url", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("chat_identifier"),
    )


def downgrade() -> None:
    op.drop_table("required_channels")
