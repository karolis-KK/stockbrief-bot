from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query

from app.dependencies import get_analyst_provider, get_news_provider, get_watchlist_symbols
from app.providers.base import AnalystProvider, NewsProvider
from app.schemas.market import MarketSymbol
from app.schemas.report import WeeklyReport
from app.services.report import ReportThresholds, build_weekly_report
from app.services.weekly import collect_weekly_data

router = APIRouter(prefix="/reports", tags=["Reports"])


@router.get("/weekly", response_model=WeeklyReport)
async def weekly_report(
    symbols: list[MarketSymbol] = Depends(get_watchlist_symbols),
    news: NewsProvider = Depends(get_news_provider),
    analysts: AnalystProvider = Depends(get_analyst_provider),
    thresholds: ReportThresholds = Query(),
):
    """Preview watchlist performance and seven days of news in UTC"""
    as_of = datetime.now(UTC)
    items = await collect_weekly_data(symbols, news, analysts, as_of=as_of)
    return build_weekly_report(
        items, as_of=as_of, generated_at=datetime.now(UTC), thresholds=thresholds,
    )
