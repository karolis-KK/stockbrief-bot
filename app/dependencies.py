from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.stock import Stock
from app.schemas.market import MarketSymbol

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

def get_watchlist_symbols(
    db: Session = Depends(get_db),
) -> list[MarketSymbol]:
    with db.begin():
        statement = select(
            Stock.ticker,
            Stock.provider_symbol,
        ).order_by(Stock.id)

        rows = db.execute(statement).all()

        return [
            MarketSymbol(
                ticker=row.ticker,
                provider_symbol=row.provider_symbol,
            )
            for row in rows
        ]