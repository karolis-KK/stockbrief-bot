"""Collect weekly data independently of email rendering and FastAPI"""
import asyncio
import json
import logging
from datetime import UTC, datetime
from functools import partial

from pydantic import BaseModel

from app.config import settings
from app.providers.base import AnalystProvider, NewsProvider
from app.schemas.analyst import AnalystSummary
from app.schemas.market import MarketSymbol, StockSummary
from app.schemas.news import StockNews
from app.services.analyst import get_analyst_summary
from app.services.market_data import get_stock_summary
from app.services.news import get_weekly_news

logger = logging.getLogger(__name__)

# Result structure
class WeeklyItem(BaseModel):
    ticker: str
    quote: StockSummary | None = None
    news: StockNews | None = None
    analysts: AnalystSummary | None = None
    failures: dict[str, str] = {}


async def collect_weekly_data(
    symbols: list[MarketSymbol], news: NewsProvider, analysts: AnalystProvider,
    *, timeout: float | None = None,
) -> list[WeeklyItem]:
    """One deadline covers queued work as well as calls already running"""
    as_of = datetime.now(UTC)

    # Capture the current time once so every stock uses the same news reporting window
    budget = settings.report_timeout_seconds if timeout is None else timeout
    deadline = asyncio.get_running_loop().time() + budget

    # Allow three collection operations to run simultaneously
    slots = asyncio.Semaphore(3)
    items = [WeeklyItem(ticker=s.ticker) for s in symbols]

    async def collect(item, section, load):
        try:
            # Apply deadline
            async with asyncio.timeout_at(deadline):
                # Wait for an available sempahore slot
                async with slots:
                    # Execute load in a worker thread
                    value = await asyncio.to_thread(load)

            # item.news = value
            setattr(item, section, value)
        except Exception as error:
            # Task cancellation is a BaseException and still propagates
            reason = "timeout" if isinstance(error, TimeoutError) else "unavailable"
            item.failures[section] = reason
            logger.warning(json.dumps(dict(
                event="weekly_section_failed", ticker=item.ticker,
                section=section, reason=reason, error_type=type(error).__name__,
            )))

    # Prepare and execute tasks
    async with asyncio.TaskGroup() as group:
        # Zip both symbols and items to connect each symbol to its corresponding item (same order)
        for symbol, item in zip(symbols, items):
            # Technical info, news and analyst insights for every asset
            loaders = {
                "quote": partial(get_stock_summary, symbol),
                "news": partial(get_weekly_news, symbol, news, as_of=as_of),
                "analysts": partial(get_analyst_summary, symbol, analysts),
            }
            for section, load in loaders.items():
                group.create_task(collect(item, section, load))
    return items
