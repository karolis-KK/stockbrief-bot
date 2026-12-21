from fastapi import APIRouter, Depends, HTTPException, Query
from app.data import stocks
from app.schemas.stock import StockActionResponse, StockCreate, StockResponse, StockListResponse
from app.dependencies import get_existing_ticker

router = APIRouter(
    prefix="/stocks",
    tags=["Stocks"],
)

@router.delete("{ticker}", response_model=StockActionResponse)
def delete_stock(ticker: str = Depends(get_existing_ticker)):
    stocks.remove(ticker)

    return {
        "message": f"{ticker} removed successfully",
        "ticker": ticker,
        "total": len(stocks),
    }

@router.post("", status_code=201, response_model=StockActionResponse)
def add_stock(stock: StockCreate):
    ticker = stock.ticker

    if ticker in stocks:
        raise HTTPException(
            status_code=409,
            detail=f"{ticker} already exists in watchlist",
        )
    
    stocks.append(ticker)

    return {
        "message": f"{ticker} added successfully",
        "ticker": ticker,
        "total": len(stocks),
    }

@router.get("", response_model=StockListResponse)
def get_stocks(
    limit: int = Query(default=10, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
):
    results = stocks[offset:offset + limit]

    return {
        "stocks": results,
        "count": len(results),
        "total": len(stocks),
        "limit": limit,
        "offset": offset,
    }

@router.get("{ticker}", response_model=StockResponse)
def get_stock(ticker: str = Depends(get_existing_ticker)):
    return {
        "ticker": ticker,
        "in_watchlist": True,
    }