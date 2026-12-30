import asyncio
import json
import logging
from datetime import UTC, datetime

from app.providers.transport import yahoo_ticker

from app.config import settings
from app.services.indicators import calculate_indicators
from app.services.quote_cache import QuoteCache
from app.schemas.market import StockSummary, FailedStockSummary, WatchlistSummary, MarketSymbol

# Create instance of QuoteCache class, enter params (defaults = 300, 256)
_quote_cache = QuoteCache(settings.quote_cache_ttl_seconds, settings.quote_cache_max_size)


logger = logging.getLogger(__name__)


class QuoteUnavailable(Exception):
    pass


class InsufficientPriceHistoryError(QuoteUnavailable):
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
    # Recheck on cache hits, since the latest trading date may already be old
    age = (datetime.now(UTC).date() - quote.latest_valid_price_date).days
    return quote.model_copy(update={
        "ticker": symbol.ticker,
        "is_stale": age > settings.quote_max_age_days or age < 0,
    })


def _load_quote(provider_symbol: str) -> StockSummary:
    try:
        stock = yahoo_ticker(provider_symbol)
        history = stock.history(period="2y", interval="1d", auto_adjust=True)
        metadata = (stock.history_metadata or {}) if not history.empty else {}
    except Exception as error:
        logger.warning(json.dumps(dict(event="quote_failed", symbol=provider_symbol, reason=type(error).__name__)))
        raise QuoteUnavailable("Quote temporarily unavailable") from error
    if not history.empty:
        history = history.sort_index().replace([float("inf"), -float("inf")], float("nan"))
        history = history.dropna(subset=["Close"])

    if len(history) < 2:
        raise InsufficientPriceHistoryError(
            f"Insufficient price history for {provider_symbol}"
        )

    latest = history["Close"].iloc[-1]
    previous = history["Close"].iloc[-2]

    return StockSummary(
        ticker=provider_symbol,
        company_name=metadata.get("longName"),
        currency=metadata.get("currency"),
        exchange=metadata.get("exchangeName"),
        latest_close=latest,
        previous_close=previous,
        latest_valid_price_date=history.index[-1].date(),
        **calculate_indicators(history),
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
                    error=str(result) if isinstance(result, QuoteUnavailable) else "Quote unavailable",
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
