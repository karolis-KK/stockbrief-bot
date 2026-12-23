from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.stock import Stock

def get_existing_stock(
    ticker: str,
    db: Session = Depends(get_db),
) -> Stock:
    ticker = ticker.strip().upper()

    statement = select(Stock).where(Stock.ticker == ticker)

    stock = db.scalar(statement)

    if stock is None:
        raise HTTPException(
            status_code=404,
            detail=f"{ticker} not found in watchlist",
        )

    return stock

def get_watchlist_tickers(
    db: Session = Depends(get_db),
) -> list[str]:
    with db.begin():
        statement = select(Stock.ticker).order_by(Stock.id)

        return list(db.scalars(statement).all())