from datetime import datetime

from sqlalchemy import DateTime, Identity, String, func
from sqlalchemy.orm import Mapped, mapped_column
from app.database import Base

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

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )