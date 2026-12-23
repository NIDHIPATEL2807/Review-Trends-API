"""initial schema: category, review_history, access_log

Revision ID: 0001
Revises:
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "category",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "review_history",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("text", sa.String(), nullable=True),
        sa.Column("stars", sa.Integer(), nullable=False),
        sa.Column("review_id", sa.String(length=255), nullable=False),
        sa.Column("tone", sa.String(length=255), nullable=True),
        sa.Column("sentiment", sa.String(length=255), nullable=True),
        sa.Column("category_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("stars >= 1 AND stars <= 10", name="ck_review_stars_range"),
        sa.ForeignKeyConstraint(["category_id"], ["category.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_review_history_review_id", "review_history", ["review_id"])
    op.create_index("ix_review_history_category_id", "review_history", ["category_id"])
    op.create_index("ix_review_history_created_at", "review_history", ["created_at"])
    op.create_index(
        "ix_review_history_review_created",
        "review_history",
        ["review_id", "created_at"],
    )

    op.create_table(
        "access_log",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("text", sa.String(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("access_log")
    op.drop_index("ix_review_history_review_created", table_name="review_history")
    op.drop_index("ix_review_history_created_at", table_name="review_history")
    op.drop_index("ix_review_history_category_id", table_name="review_history")
    op.drop_index("ix_review_history_review_id", table_name="review_history")
    op.drop_table("review_history")
    op.drop_table("category")
