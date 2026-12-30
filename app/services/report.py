"""Build a report from collected data without reading the clock or calling providers"""
from datetime import datetime, timedelta

from pydantic import BaseModel, Field, model_validator

from app.schemas.report import (
    DataQuality, Highlights, Overview, Performance, PerformanceRow, WeeklyItem, WeeklyReport,
)

class ReportThresholds(BaseModel, frozen=True):
    relative_volume: float = Field(default=2, gt=0)
    high_rsi: float = Field(default=70, ge=0, le=100)
    low_rsi: float = Field(default=30, ge=0, le=100)
    sentiment_pp: float = Field(default=5, gt=0, le=100)

    # Validate relationship between low and high rsi
    @model_validator(mode="after")
    def check_range(self):
        if self.low_rsi >= self.high_rsi:
            raise ValueError("Low RSI must be below high RSI")
        return self


def build_weekly_report(
    items: list[WeeklyItem], *, as_of: datetime, generated_at: datetime,
    thresholds: ReportThresholds = ReportThresholds(),
) -> WeeklyReport:
    end = as_of.date()
    start = end - timedelta(days=end.weekday())
    quality = DataQuality()
    highlights = Highlights()
    rankings = []
    has_data = False

    for item in items:
        ticker, quote, analysts = item.ticker, item.quote, item.analysts
        failures = item.failures.copy()
        if analysts:
            for section in analysts.failed_sections:
                failures[f"analysts.{section}"] = "unavailable"
            trend = analysts.recommendation_trend
            change = trend.bullish_change_percentage_points if trend else None
            if change is not None and abs(change) >= thresholds.sentiment_pp:
                highlights.sentiment_change_pp[ticker] = change
        if failures:
            quality.failed_sections[ticker] = failures

        # A successful empty news feed is different from a provider outage
        if quote or item.news is not None or (analysts and analysts.status != "not_applicable"):
            has_data = True

        # Filter invalid data
        if quote is None:
            quality.unranked[ticker] = "missing_quote"
            continue
        if quote.is_stale:
            quality.stale_quotes.append(ticker)
            quality.unranked[ticker] = "stale_quote"
            continue
        if not start <= quote.latest_valid_price_date <= end:
            quality.unranked[ticker] = "outside_period"
            continue

        volume, rsi = quote.relative_volume, quote.rsi_14
        if volume is not None and volume >= thresholds.relative_volume:
            highlights.unusual_volume[ticker] = volume
        if rsi is not None and rsi >= thresholds.high_rsi:
            highlights.high_rsi[ticker] = rsi
        if rsi is not None and rsi <= thresholds.low_rsi:
            highlights.low_rsi[ticker] = rsi

        change = quote.weekly_change_percent
        if change is None:
            quality.unranked[ticker] = "missing_weekly_change"
        else:
            rankings.append(PerformanceRow(ticker=ticker, weekly_change_percent=change))

    rankings.sort(key=lambda row: (-row.weekly_change_percent, row.ticker))
    # No meaningful best/worst distinction for one asset or a complete tie
    distinct = bool(rankings) and rankings[0].weekly_change_percent != rankings[-1].weekly_change_percent
    changes = [r.weekly_change_percent for r in rankings]
    if not items:
        status = "empty"
    elif not has_data:
        status = "unavailable"
    elif quality.failed_sections or quality.unranked:
        status = "partial"
    else:
        status = "complete"

    return WeeklyReport(
        status=status, generated_at=generated_at, period_start=start, period_end=end,
        news_since=as_of - timedelta(days=7), news_until=as_of,
        overview=Overview(
            total_assets=len(items), gainers=sum(x > 0 for x in changes),
            losers=sum(x < 0 for x in changes), unchanged=changes.count(0),
            unranked=len(items) - len(rankings),
        ),
        performance=Performance(
            rankings=rankings, best_performer=rankings[0] if distinct else None,
            worst_performer=rankings[-1] if distinct else None,
        ),
        highlights=highlights, data_quality=quality, items=items,
    )
