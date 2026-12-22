from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.stock import Stock

def get_existing_ticker(
    ticker: str,
    db: Session = Depends(get_db),
) -> str:
    ticker = ticker.strip().upper()

    statement = (
        select(Stock.ticker)
        .where(Stock.ticker == ticker)
    )

    result = db.scalars(statement)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail=f"{ticker} not found in watchlist",
        )

    return ticker