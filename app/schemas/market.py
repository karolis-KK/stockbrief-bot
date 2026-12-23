from pydantic import BaseModel
from datetime import date

class StockSummary(BaseModel):
    ticker: str
    company_name: str | None = None
    currency: str | None = None
    exchange: str | None = None
    latest_close: float
    previous_close: float
    daily_change_percent: float
    monthly_high: float
    monthly_low: float
    average_volume: float
    latest_valid_price_date: date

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

    @property
    def resolved_symbol(self) -> str:
        return self.provider_symbol or self.ticker