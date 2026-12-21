from app.data import stocks
from fastapi import HTTPException

def get_existing_ticker(ticker: str) -> str:
    ticker = ticker.strip().upper()

    if ticker not in stocks:
        raise HTTPException(
            status_code=404,
            detail=f"{ticker} not found in watchlist",
        )

    return ticker