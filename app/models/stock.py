from datetime import datetime

from sqlalchemy import DateTime, Identity, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

from sqlalchemy import Enum
from app.enums import AssetType

class Stock(Base):
    __tablename__ = "stocks"

    id: Mapped[int] = mapped_column(
        Identity(always=True),
        primary_key=True,
    )

    ticker: Mapped[str] = mapped_column(
        String(15),
        unique=True,
        nullable=False,
    )

    asset_type: Mapped[AssetType] = mapped_column(
        Enum(AssetType, name="asset_type"),
        nullable=False,
        server_default=AssetType.STOCK.value,
    )

    provider_symbol: Mapped[str | None] = mapped_column(
        String(30),
        nullable=True,
        server_default=None
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )