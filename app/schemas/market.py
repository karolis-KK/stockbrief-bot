from pydantic import BaseModel
from datetime import date

from app.enums import AssetType

class StockSummary(BaseModel):
    ticker: str
    company_name: str | None = None
    currency: str | None = None
    exchange: str | None = None
    latest_close: float
    previous_close: float
    daily_change_percent: float | None = None
    weekly_change_percent: float | None = None
    monthly_change_percent: float | None = None
    monthly_high: float | None = None
    monthly_low: float | None = None
    average_volume: float | None = None
    sma_50: float | None = None
    sma_200: float | None = None
    rsi_14: float | None = None
    high_52_week: float | None = None
    low_52_week: float | None = None
    relative_volume: float | None = None
    latest_valid_price_date: date
    is_stale: bool = False

class FailedStockSummary(BaseModel):
    ticker: str
    error: str

class WatchlistSummary(BaseModel):
    successful: list[StockSummary]
    failed: list[FailedStockSummary]
    success_count: int
    failure_count: int
    total: int

class MarketSymbol(BaseModel):
    ticker: str
    provider_symbol: str | None = None
    asset_type: AssetType = AssetType.STOCK

    @property
    def resolved_symbol(self) -> str:
        return self.provider_symbol or self.ticker
