from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.stock import Stock
from app.providers.base import AnalystProvider, NewsProvider
from app.providers.yahoo import YahooAnalystProvider, YahooNewsProvider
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
            Stock.asset_type,
        ).order_by(Stock.id)

        rows = db.execute(statement).all()

        return [
            MarketSymbol(
                ticker=row.ticker,
                provider_symbol=row.provider_symbol,
                asset_type=row.asset_type,
            )
            for row in rows
        ]

def get_news_provider() -> NewsProvider:
    return YahooNewsProvider()

def get_watchlist_symbol(ticker: str, db: Session = Depends(get_db)) -> MarketSymbol:
    # Finish the transaction before waiting on an external request.
    with db.begin():
        stock = get_existing_stock(ticker, db)
        return MarketSymbol(
            ticker=stock.ticker, provider_symbol=stock.provider_symbol, asset_type=stock.asset_type,
        )


def get_analyst_provider() -> AnalystProvider:
    return YahooAnalystProvider()
