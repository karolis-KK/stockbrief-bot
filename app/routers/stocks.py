from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from app.schemas.stock import StockActionResponse, StockCreate, StockResponse, StockListResponse
from app.schemas.market import MarketSymbol
from app.dependencies import (
    get_analyst_provider, get_existing_stock, get_news_provider, get_watchlist_symbol, get_watchlist_symbols,
)
from app.providers.base import AnalystProvider, AnalystProviderError, NewsProvider, NewsProviderError
from app.schemas.analyst import AnalystSummary
from app.services.analyst import get_analyst_summary
from app.schemas.news import StockNews
from app.services.news import get_weekly_news
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.services.market_data import get_watchlist_summary

from app.database import get_db
from app.models.stock import Stock
from app.enums import AssetType

from app.services.market_data import (
    get_stock_summary,
    InsufficientPriceHistoryError,
)
from app.schemas.market import StockSummary, WatchlistSummary

router = APIRouter(
    prefix="/stocks",
    tags=["Stocks"],
)

@router.delete("/{ticker}", response_model=StockActionResponse)
def delete_stock(
    stock: Stock = Depends(get_existing_stock),
    db: Session = Depends(get_db),
):
    ticker = stock.ticker
    asset_type = stock.asset_type

    db.delete(stock)
    db.commit()

    total = db.scalar(
        select(func.count()).select_from(Stock)
    )

    return {
        "message": f"{ticker} removed successfully",
        "ticker": ticker,
        "total": total,
        "asset_type": asset_type
    }

@router.post("", status_code=201, response_model=StockActionResponse)
def add_stock(
    stock: StockCreate,
    db: Session = Depends(get_db),
):
    new_stock = Stock(ticker=stock.ticker, provider_symbol=stock.provider_symbol, asset_type=stock.asset_type)

    try:
        db.add(new_stock)
        db.commit()

    except IntegrityError as error:
        db.rollback()

        if error.orig.diag.constraint_name == "stocks_ticker_key":
            raise HTTPException(
                status_code=409,
                detail=f"{new_stock.ticker} already exists"
            ) from error

        raise

    total = db.scalar(
        select(func.count()).select_from(Stock)
    )

    return {
        "message": f"{new_stock.ticker} added successfully",
        "ticker": new_stock.ticker,
        "asset_type": new_stock.asset_type,
        "total": total,
    }

@router.get("/quotes", response_model=WatchlistSummary)
async def get_watchlist_quotes(
    symbols: list[MarketSymbol] = Depends(get_watchlist_symbols),
):
    return await get_watchlist_summary(symbols)

@router.get("", response_model=StockListResponse)
def get_stocks(
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    asset_type: AssetType | None = None,
    db: Session = Depends(get_db),
):
    statement = select(Stock.ticker)
    count_statement = select(func.count()).select_from(Stock)

    if asset_type is not None:
        statement = statement.where(Stock.asset_type == asset_type)
        count_statement = count_statement.where(Stock.asset_type == asset_type)

    statement = statement.order_by(Stock.id).limit(limit).offset(offset)

    results = db.scalars(statement).all()
    total = db.scalar(count_statement)

    return {
        "stocks": results,
        "count": len(results),
        "total": total,
        "limit": limit,
        "offset": offset,
    }

@router.get("/{ticker}", response_model=StockResponse)
def get_stock(stock: Stock = Depends(get_existing_stock)):
    return {
        "ticker": stock.ticker,
        "provider_symbol": stock.provider_symbol,
        "asset_type": stock.asset_type,
        "in_watchlist": True,
    }

@router.get("/{ticker}/quote", response_model=StockSummary)
def get_stock_quote(stock: Stock = Depends(get_existing_stock)):
    try:
        symbol = MarketSymbol(
            ticker=stock.ticker,
            provider_symbol=stock.provider_symbol,
        )

        return get_stock_summary(symbol)
    except InsufficientPriceHistoryError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


@router.get("/{ticker}/news", response_model=StockNews)
def get_stock_news(
    symbol: MarketSymbol = Depends(get_watchlist_symbol),
    provider: NewsProvider = Depends(get_news_provider),
):
    """Up to three related stories published in the past seven days"""
    try:
        return get_weekly_news(symbol, provider, as_of=datetime.now(UTC))
    except NewsProviderError as error:
        raise HTTPException(status_code=503, detail="News temporarily unavailable") from error


@router.get("/{ticker}/analysts", response_model=AnalystSummary)
def get_stock_analysts(
    symbol: MarketSymbol = Depends(get_watchlist_symbol),
    provider: AnalystProvider = Depends(get_analyst_provider),
):
    """Return company price targets and current ratings with month-over-month changes where available."""
    try:
        return get_analyst_summary(symbol, provider)
    except AnalystProviderError as error:
        raise HTTPException(status_code=503, detail="Analyst data temporarily unavailable") from error
