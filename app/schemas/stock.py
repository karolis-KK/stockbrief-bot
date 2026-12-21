from pydantic import BaseModel, Field, ConfigDict

class StockCreate(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True,
        str_to_upper=True,
    )

    ticker: str = Field(min_length=1, max_length=15)

class StockResponse(BaseModel):
    ticker: str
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