import yfinance as yf
from app.schemas.market import StockSummary, FailedStockSummary, WatchlistSummary
import asyncio

class InsufficientPriceHistoryError(Exception):
    pass

async def fetch_stock(
    ticker: str,
    semaphore: asyncio.Semaphore,
):
    async with semaphore:
        return await asyncio.to_thread(
            get_stock_summary,
            ticker,
        )

def get_stock_summary(ticker: str) -> StockSummary:
    stock = yf.Ticker(ticker)

    history = stock.history(period="1mo")
    history = history.dropna(subset=["Close"])

    if len(history) < 2:
        raise InsufficientPriceHistoryError(
            f"Insufficient price history for {ticker}"
        )

    latest = history["Close"].iloc[-1]
    previous = history["Close"].iloc[-2]

    daily_change_percent = ((latest - previous) / previous) * 100

    return StockSummary(
        ticker=ticker,
        latest_close=latest,
        previous_close=previous,
        daily_change_percent=daily_change_percent,
        monthly_high=history["High"].max(),
        monthly_low=history["Low"].min(),
        average_volume=history["Volume"].mean(),
        latest_valid_price_date=history.index[-1].date()
    )

async def get_watchlist_summary(
    tickers: list[str]
) -> WatchlistSummary:
    semaphore = asyncio.Semaphore(3)

    tasks = [fetch_stock(ticker, semaphore) for ticker in tickers]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    successful: list[StockSummary] = []
    failed: list[FailedStockSummary] = []

    for result, ticker in zip(results, tickers):
        if isinstance(result, Exception):
            failed.append(
                FailedStockSummary(
                    ticker=ticker,
                    error=str(result),
                )
            )
        else:
            successful.append(result)

    return WatchlistSummary(
        successful=successful,
        failed=failed,
        success_count=len(successful),
        failure_count=len(failed),
        total=len(failed) + len(successful)
    )
