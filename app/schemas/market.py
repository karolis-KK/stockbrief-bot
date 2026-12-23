from pydantic import BaseModel
from datetime import date

class StockSummary(BaseModel):
    ticker: str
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