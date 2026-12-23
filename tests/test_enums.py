from app.enums import AssetType
import pytest

@pytest.mark.parametrize(
    "value, expected",
    [
        ("etf", AssetType.ETF),
        ("STOCK", AssetType.STOCK),
        (" ETF ", AssetType.ETF),
        ("sToCk", AssetType.STOCK),
    ]
)
def test_valid_asset_type(value, expected):
    result = AssetType(value)

    assert result == expected

@pytest.mark.parametrize(
    "value",
    [
        "CRYPTO",
        "",
        " ",
    ]
)
def test_invalid_asset_type(value):
    with pytest.raises(ValueError):
        AssetType(value)