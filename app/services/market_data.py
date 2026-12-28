import asyncio

import yfinance as yf

from app.config import settings
from app.services.quote_cache import QuoteCache
from app.schemas.market import StockSummary, FailedStockSummary, WatchlistSummary, MarketSymbol

# Create instance of QuoteCache class, enter params (defaults = 300, 256)
_quote_cache = QuoteCache(settings.quote_cache_ttl_seconds, settings.quote_cache_max_size)


class InsufficientPriceHistoryError(Exception):
    pass

async def fetch_stock(
    symbol: MarketSymbol,
    semaphore: asyncio.Semaphore,
) -> StockSummary:
    async with semaphore:
        return await asyncio.to_thread(
            get_stock_summary,
            symbol,
        )

def get_stock_summary(symbol: MarketSymbol) -> StockSummary:
    try:
        # Decide whether to reuse, wait for or retrieve data
        quote = _quote_cache.get_or_load(symbol.resolved_symbol, _load_quote)
    except InsufficientPriceHistoryError as error:
        raise InsufficientPriceHistoryError(
            f"Insufficient price history for {symbol.ticker}"
        ) from error

    # Different watchlist tickers can refer to the same provider symbol
    return quote.model_copy(update={"ticker": symbol.ticker})


def _load_quote(provider_symbol: str) -> StockSummary:
    stock = yf.Ticker(provider_symbol)

    history = stock.history(period="1mo")
    history = history.dropna(subset=["Close"])
    metadata = stock.history_metadata

    if len(history) < 2:
        raise InsufficientPriceHistoryError(
            f"Insufficient price history for {provider_symbol}"
        )

    latest = history["Close"].iloc[-1]
    previous = history["Close"].iloc[-2]

    daily_change_percent = ((latest - previous) / previous) * 100

    return StockSummary(
        ticker=provider_symbol,
        company_name=metadata.get("longName"),
        currency=metadata.get("currency"),
        exchange=metadata.get("exchangeName"),
        latest_close=latest,
        previous_close=previous,
        daily_change_percent=daily_change_percent,
        monthly_high=history["High"].max(),
        monthly_low=history["Low"].min(),
        average_volume=history["Volume"].mean(),
        latest_valid_price_date=history.index[-1].date()
    )

async def get_watchlist_summary(
    symbols: list[MarketSymbol]
) -> WatchlistSummary:
    semaphore = asyncio.Semaphore(3)

    tasks = [fetch_stock(symbol, semaphore) for symbol in symbols]

    results = await asyncio.gather(*tasks, return_exceptions=True)

    successful: list[StockSummary] = []
    failed: list[FailedStockSummary] = []

    for symbol, result in zip(symbols, results):
        if isinstance(result, Exception):
            failed.append(
                FailedStockSummary(
                    ticker=symbol.ticker,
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
