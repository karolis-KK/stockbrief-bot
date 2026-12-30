from datetime import date
from typing import Literal

from pydantic import AwareDatetime, BaseModel, Field

from app.schemas.analyst import AnalystSummary
from app.schemas.market import StockSummary
from app.schemas.news import StockNews

class WeeklyItem(BaseModel):
    ticker: str
    quote: StockSummary | None = None
    news: StockNews | None = None
    analysts: AnalystSummary | None = None
    failures: dict[str, str] = Field(default_factory=dict)

class Overview(BaseModel):
    total_assets: int
    gainers: int
    losers: int
    unchanged: int
    unranked: int

class PerformanceRow(BaseModel):
    ticker: str
    weekly_change_percent: float

class Performance(BaseModel):
    rankings: list[PerformanceRow]
    best_performer: PerformanceRow | None
    worst_performer: PerformanceRow | None

class Highlights(BaseModel):
    unusual_volume: dict[str, float] = Field(default_factory=dict)
    high_rsi: dict[str, float] = Field(default_factory=dict)
    low_rsi: dict[str, float] = Field(default_factory=dict)
    sentiment_change_pp: dict[str, float] = Field(default_factory=dict)

class DataQuality(BaseModel):
    stale_quotes: list[str] = Field(default_factory=list)
    unranked: dict[str, str] = Field(default_factory=dict)
    failed_sections: dict[str, dict[str, str]] = Field(default_factory=dict)

class WeeklyReport(BaseModel):
    status: Literal["empty", "unavailable", "partial", "complete"]
    generated_at: AwareDatetime
    period_start: date
    period_end: date
    news_since: AwareDatetime
    news_until: AwareDatetime
    overview: Overview
    performance: Performance
    highlights: Highlights
    data_quality: DataQuality
    items: list[WeeklyItem]
