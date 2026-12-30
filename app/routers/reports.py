from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query

from fastapi.responses import HTMLResponse, PlainTextResponse

from app.services.render import render_html, render_text
from app.dependencies import get_analyst_provider, get_news_provider, get_watchlist_symbols
from app.providers.base import AnalystProvider, NewsProvider
from app.schemas.market import MarketSymbol
from app.schemas.report import WeeklyReport
from app.services.report import ReportThresholds, build_weekly_report
from app.services.weekly import collect_weekly_data

router = APIRouter(prefix="/reports", tags=["Reports"])


async def prepare_report(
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


@router.get("/weekly", response_model=WeeklyReport)
async def weekly_report(report: WeeklyReport = Depends(prepare_report)):
    return report


@router.get("/weekly/preview", response_class=HTMLResponse)
def preview_html(report: WeeklyReport = Depends(prepare_report)):
    return HTMLResponse(render_html(report), headers={
        "Cache-Control": "no-store",
        "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'",
        "Referrer-Policy": "no-referrer",
    })


@router.get("/weekly/preview/text", response_class=PlainTextResponse)
def preview_text(report: WeeklyReport = Depends(prepare_report)):
    return PlainTextResponse(render_text(report), headers={"Cache-Control": "no-store"})
