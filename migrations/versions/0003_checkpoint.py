"""bounded tool-loop checkpoint

Revision ID: 0003_checkpoint
Revises: 0002_preferences
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_checkpoint"
down_revision = "0002_preferences"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("ai_tasks", sa.Column("checkpoint_json", sa.Text()))


def downgrade() -> None:
    op.drop_column("ai_tasks", "checkpoint_json")
