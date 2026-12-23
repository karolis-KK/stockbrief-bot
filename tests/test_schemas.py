from pydantic import ValidationError
from app.schemas.stock import StockCreate
from app.enums import AssetType
import pytest

@pytest.mark.parametrize(
    "ticker, asset_type, expected_ticker, expected_asset_type",
    [
        ("AMD", "STOCK", "AMD", "STOCK"),
        (" nvda ", "STOCK", "NVDA", "STOCK"),
        ("VOO", "ETF", "VOO", "ETF"),
        ("QQQ", "ETF", "QQQ", "ETF"),
        ("msft", "STOCK", "MSFT", "STOCK"),
    ]
)
def test_stock_create(ticker, asset_type, expected_ticker, expected_asset_type):
    asset = StockCreate(ticker=ticker, asset_type=asset_type)

    assert asset.ticker == expected_ticker
    assert asset.asset_type == expected_asset_type

def test_default_asset_type():
    stock = StockCreate(ticker="AMD")

    assert stock.asset_type == AssetType.STOCK

@pytest.mark.parametrize(
    "value",
    [
        "",
        " ",
        "   ",
        "DWAJODWJAOIDAWJOIDAJW"
    ]
)
def test_invalid_stock_create(value):
    with pytest.raises(ValidationError):
        StockCreate(ticker=value)

