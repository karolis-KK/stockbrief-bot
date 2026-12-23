from pydantic import BaseModel, Field, ConfigDict
from app.enums import AssetType

class StockCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        str_to_upper=True,
    )

    ticker: str = Field(min_length=1, max_length=15)
    provider_symbol: str | None = Field(
        default=None,
        min_length=1,
        max_length=30,
    )
    asset_type: AssetType = AssetType.STOCK

class StockResponse(BaseModel):
    ticker: str
    provider_symbol: str | None = None
    asset_type: AssetType
    in_watchlist: bool

class StockListResponse(BaseModel):
    stocks: list[str]
    count: int
    total: int
    limit: int
    offset: int

class StockActionResponse(BaseModel):
    message: str
    ticker: str
    total: int
    asset_type: AssetType