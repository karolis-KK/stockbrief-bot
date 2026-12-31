"""One delivery per reporting week."""

from alembic import op
import sqlalchemy as sa

revision = "d17a9b25ce04"
down_revision = "b6728904252e"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "weekly_deliveries",
        sa.Column("period_start", sa.Date(), primary_key=True),
        sa.Column("status", sa.Enum(
            "PENDING", "ACCEPTED", "FAILED", "UNKNOWN",
            native_enum=False, create_constraint=True, name="delivery_status",
        ), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="1", nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("weekly_deliveries")
