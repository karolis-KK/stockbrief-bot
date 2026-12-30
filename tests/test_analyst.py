from unittest.mock import Mock, patch

import pandas as pd
import pytest

from app.schemas.analyst import PriceTargets
from app.schemas.market import MarketSymbol
from app.services.analyst import get_analyst_summary


@pytest.fixture
def yahoo():
    with patch("app.providers.yahoo.yahoo_ticker") as ticker:
        stock = ticker.return_value
        stock.get_info.return_value = {
            "symbol": "BESI.AS", "currency": "EUR", "financialCurrency": "USD",
            "currentPrice": 80, "targetMeanPrice": 100, "targetLowPrice": 65,
        }
        stock.get_recommendations.return_value = pd.DataFrame([
            {"period": "0m", "strongBuy": 1, "buy": 2, "hold": 3, "sell": 4, "strongSell": 0}
        ])
        yield ticker


def test_endpoint_selects_current_period(client, yahoo):
    assert client.get("/stocks/BESI/analysts").status_code == 404
    yahoo.assert_not_called()
    data = {"ticker": "BESI", "provider_symbol": "BESI.AS"}
    assert client.post("/stocks", json=data).status_code == 201
    ratings = yahoo.return_value.get_recommendations
    ratings.return_value = pd.concat([
        ratings.return_value.assign(period="-1m", buy=99), ratings.return_value,
    ])
    response = client.get("/stocks/besi/analysts")
    assert response.status_code == 200
    assert all(call.args == ("BESI.AS",) for call in yahoo.call_args_list)
    body = response.json()
    ratings.assert_called_once_with()
    trend = body["recommendation_trend"]
    assert trend["previous_month"]["buy"] == 99
    assert trend["change"]["buy"] == -97
    assert trend["current_bullish_percent"] == 30
    assert trend["previous_bullish_percent"] == pytest.approx(10000 / 107)
    assert trend["bullish_change_percentage_points"] == pytest.approx(30 - 10000 / 107)
    assert body["ticker"] == "BESI"
    assert body["status"] == "available"
    assert body["targets"]["median"] is None
    assert body["targets"]["currency"] == "EUR"
    assert body["target_mean_difference_percent"] == 25
    assert body["recommendations"] == {
        "strong_buy": 1, "buy": 2, "hold": 3, "sell": 4, "strong_sell": 0,
    }


def test_etf_skips_provider(client, yahoo):
    client.post("/stocks", json={"ticker": "VOO", "asset_type": "ETF"})
    response = client.get("/stocks/VOO/analysts")
    assert response.status_code == 200
    assert response.json()["status"] == "not_applicable"
    yahoo.assert_not_called()


def test_no_coverage_and_no_current_ratings(client, yahoo):
    client.post("/stocks", json={"ticker": "AMD"})
    stock = yahoo.return_value
    stock.get_info.return_value = {"symbol": "AMD", "currentPrice": 100}
    stock.get_recommendations.return_value = pd.DataFrame([{"period": "-1m"}])
    response = client.get("/stocks/AMD/analysts")
    assert response.status_code == 200
    assert response.json()["status"] == "no_data"


def test_partial_then_outage(client, yahoo):
    client.post("/stocks", json={"ticker": "BESI.AS"})
    stock = yahoo.return_value
    stock.get_recommendations.side_effect = TimeoutError("private detail")
    response = client.get("/stocks/BESI.AS/analysts")
    assert response.status_code == 200
    assert response.json()["status"] == "partial"
    assert response.json()["failed_sections"] == ["recommendations"]
    assert response.json()["targets"]["mean"] == 100
    stock.get_info.side_effect = TimeoutError("private detail")
    response = client.get("/stocks/BESI.AS/analysts")
    assert response.status_code == 503
    assert "private detail" not in response.text


def test_wrong_listing_preserves_ratings(client, yahoo):
    client.post("/stocks", json={"ticker": "AMD"})
    data = client.get("/stocks/AMD/analysts").json()
    assert data["targets"] is None
    assert data["failed_sections"] == ["targets"]
    assert data["recommendations"]["buy"] == 2


@pytest.mark.parametrize("missing", ["current_price", "mean", "currency"])
def test_no_comparison_without_required_fields(missing):
    provider = Mock()
    values = {"current_price": 80, "mean": 100, "currency": "USD"}
    del values[missing]
    provider.get_targets.return_value = PriceTargets(**values)
    provider.get_recommendations.return_value = None
    result = get_analyst_summary(MarketSymbol(ticker="AMD"), provider)
    assert result.target_mean_difference_percent is None
    assert result.failed_sections == []


@pytest.mark.parametrize("period,buy", [("-2m", 1), ("-1m", None), ("-1m", -1)])
def test_missing_or_invalid_previous_month(client, yahoo, period, buy):
    client.post("/stocks", json={"ticker": "BESI.AS"})
    ratings = yahoo.return_value.get_recommendations
    ratings.return_value = pd.concat([
        ratings.return_value, ratings.return_value.assign(period=period, buy=buy),
    ])
    data = client.get("/stocks/BESI.AS/analysts").json()
    assert data["recommendations"]["buy"] == 2
    assert data["recommendation_trend"] is None


def test_empty_rating_baseline(client, yahoo):
    client.post("/stocks", json={"ticker": "BESI.AS"})
    ratings = yahoo.return_value.get_recommendations
    ratings.return_value = pd.concat([
        ratings.return_value,
        ratings.return_value.assign(period="-1m", strongBuy=0, buy=0, hold=0, sell=0),
    ])
    trend = client.get("/stocks/BESI.AS/analysts").json()["recommendation_trend"]
    assert trend["change"] == {"strong_buy": 1, "buy": 2, "hold": 3, "sell": 4, "strong_sell": 0}
    assert trend["previous_bullish_percent"] is None
    assert trend["bullish_change_percentage_points"] is None
