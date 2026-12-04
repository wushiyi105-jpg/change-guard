"""local profile and general preferences

Revision ID: 0002_preferences
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_preferences"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "preferences",
        sa.Column("key", sa.Text(), primary_key=True),
        sa.Column("value", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("preferences")
