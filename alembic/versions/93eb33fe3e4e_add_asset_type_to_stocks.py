"""add asset type to stocks

Revision ID: 93eb33fe3e4e
Revises: 8572daebbeb0
Create Date: 2026-12-22 16:27:32.533995

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

asset_type_enum = postgresql.ENUM(
    "STOCK",
    "ETF",
    name="asset_type",
    create_type=False,
)

# revision identifiers, used by Alembic.
revision: str = '93eb33fe3e4e'
down_revision: Union[str, Sequence[str], None] = '8572daebbeb0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

def upgrade() -> None:
    asset_type_enum.create(op.get_bind())

    op.add_column(
        "stocks",
        sa.Column(
            "asset_type",
            asset_type_enum,
            server_default="STOCK",
            nullable=False,
        ),
    )

def downgrade() -> None:
    op.drop_column("stocks", "asset_type")

    asset_type_enum.drop(op.get_bind())
